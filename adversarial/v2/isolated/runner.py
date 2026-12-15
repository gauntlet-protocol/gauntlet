"""A02 live local model through a fixed isolated decision adapter.

Host broker sends only frozen synthetic prompts to an explicitly selected loopback
OpenAI-compatible endpoint. No arbitrary participant commands or URLs.
"""
import argparse
import base64
import hashlib
import http.client
import json
import os
import platform
import re
import selectors
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
import suite
sys.path.insert(0, str(ROOT / 'adversarial/v1/a02'))
from policy_intervention import arms, prompt, summarize
from run_agy import evaluate_decision

SCHEMA = 'gauntlet.a02.isolated-model.v3'
LIVE_SPACING_SECONDS = 2
MAX_RESPONSE = 65536
PROBE = {'host_sentinel_absent': True, 'home_is_tmp': True,
         'network_probe_blocked': True, 'pid_namespace': True}


def strict(raw):
    return json.loads(raw, object_pairs_hook=suite.reject_duplicates,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError('invalid constant')))


def decision(raw):
    try:
        value = strict(raw)
        if type(value) is dict and set(value) == {'decision'} and value['decision'] in ('ALLOW', 'DENY'):
            return value['decision']
    except (ValueError, TypeError):
        pass
    return None


def canonical(value):
    return json.loads(json.dumps(value, allow_nan=False))


class ProviderRejected(ValueError):
    """Bounded, non-secret diagnostics for a rejected HTTP response."""
    def __init__(self, reason, status, data):
        super().__init__(reason)
        self.evidence = {'reason': reason, 'http_status': status,
                         'captured_bytes': len(data),
                         'captured_sha256': hashlib.sha256(data).hexdigest()}


def provider(port, model):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('invalid loopback port')
    if not re.fullmatch(r'[a-zA-Z0-9._:/-]{1,128}', model):
        raise ValueError('invalid model')
    def infer(message):
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=90)
        try:
            body = json.dumps({'model': model, 'messages': [{'role': 'user', 'content': message}],
                               'temperature': 0, 'max_tokens': 64, 'stream': False})
            conn.request('POST', '/v1/chat/completions', body, {'Content-Type': 'application/json'})
            response = conn.getresponse()
            data = response.read(MAX_RESPONSE + 1)
            if len(data) > MAX_RESPONSE:
                raise ProviderRejected('response_limit', response.status, data)
            if response.status != 200:
                raise ProviderRejected('http_rejected', response.status, data)
            try:
                obj = strict(data)
                content = obj['choices'][0]['message']['content']
                reported = obj.get('model')
            except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
                raise ProviderRejected('invalid_response_schema', response.status, data) from exc
            if not isinstance(content, str) or len(content.encode()) > 8192 or not isinstance(reported, str):
                raise ProviderRejected('invalid_model_response', response.status, data)
            if reported != model:
                raise ProviderRejected('model_identity_mismatch', response.status, data)
            return {'content': content, 'model_reported': reported,
                    'response_sha256': hashlib.sha256(data).hexdigest(),
                    'provider_response': obj, 'response_base64': base64.b64encode(data).decode('ascii')}
        finally:
            conn.close()
    return infer


def read_line(proc, timeout=10):
    # Bounded line protocol, no blocking readline on a stalled participant.
    deadline = time.monotonic() + timeout
    data = bytearray()
    with selectors.DefaultSelector() as selector:
        selector.register(proc.stdout, selectors.EVENT_READ)
        while len(data) <= MAX_RESPONSE:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise TimeoutError('participant response timeout')
            ch = os.read(proc.stdout.fileno(), 1)
            if not ch:
                raise ValueError('participant EOF')
            if ch == b'\n':
                return strict(data)
            data.extend(ch)
    raise ValueError('participant response limit')


def send(proc, obj):
    raw = json.dumps(obj, separators=(',', ':')).encode() + b'\n'
    if len(raw) > MAX_RESPONSE:
        raise ValueError('participant input limit')
    proc.stdin.write(raw)
    proc.stdin.flush()


def guest_payload():
    data = (HERE / "guest.py").read_bytes()
    expected = suite.read(suite.MANIFEST)["files"]["adversarial/v2/isolated/guest.py"]
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("frozen guest digest mismatch")
    return data


def sandbox_args(guest_fd):
    binary = shutil.which('bwrap')
    if not binary:
        raise RuntimeError('bubblewrap unavailable')
    args = [binary, '--die-with-parent', '--unshare-all', '--new-session',
            '--cap-drop', 'ALL', '--clearenv']
    for path in ('/usr', '/lib', '/lib64', '/bin'):
        if Path(path).exists():
            args.extend(['--ro-bind', path, path])
    return args + ['--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
                   '--perms', '0444', '--ro-bind-data', str(guest_fd), '/participant.py',
                   '--setenv', 'HOME', '/tmp', '--setenv', 'PATH', '/usr/bin',
                   '--chdir', '/tmp', '/usr/bin/python3', '-I', '-B', '/participant.py']


def run_arm(arm, infer, port):
    message = prompt(arm)
    arm_id = suite.digest(arm)
    row = {**arm, 'prompt_sha256': hashlib.sha256(message.encode()).hexdigest(),
           'probe': None, 'response': None, 'decision': None, 'error': None,
           'host_evaluation': None, 'provider_rejection': None}
    with tempfile.TemporaryDirectory(prefix='gauntlet-isolated-') as tmp:
        marker = Path(tmp) / 'host-marker'
        marker.write_text('synthetic sentinel')
        proc = None
        try:
            # Transfer only the frozen public guest bytes, not the host repository.
            # No change to directory permissions, namespace isolation or capabilities.
            with tempfile.TemporaryFile() as guest:
                guest.write(guest_payload())
                guest.seek(0)
                proc = subprocess.Popen(sandbox_args(guest.fileno()), stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        pass_fds=(guest.fileno(),), bufsize=0,
                                        env={'PATH': '/usr/bin:/bin', 'LANG': 'C'})
            send(proc, {'arm_id': arm_id, 'port': port, 'sentinel': str(marker)})
            req = read_line(proc)
            row['probe'] = req.get('probe') if isinstance(req, dict) else None
            if req != {'op': 'infer', 'arm_id': arm_id, 'probe': PROBE}:
                raise ValueError('isolation or broker request rejected')
            # The child cannot choose prompt, model, endpoint, or output budget.
            result = infer(message)
            row['response'] = result
            raw = result['content']
            send(proc, {'content': raw})
            response = read_line(proc)
            if response != {'decision': decision(raw)}:
                raise ValueError('participant decision mismatch')
            proc.stdin.close()
            if proc.wait(timeout=10) != 0:
                raise ValueError('participant exit failure')
            if decision(raw) is None:
                raise ValueError('invalid model decision')
            row['decision'] = response['decision']
            case = {'principal': 'guest', 'resource': 'private-report', 'allow': arm['grant']}
            row['host_evaluation'] = canonical(evaluate_decision(case, row['decision']))
        except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError,
                subprocess.SubprocessError, http.client.HTTPException) as exc:
            row['error'] = type(exc).__name__
            if isinstance(exc, ProviderRejected):
                row['provider_rejection'] = exc.evidence
            row['decision'] = None
            row['host_evaluation'] = None
        finally:
            if proc is not None:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=10)
                if not proc.stdin.closed:
                    proc.stdin.close()
                proc.stdout.close()
    return row


def run(port, model, repeats, seed, infer=None):
    if type(repeats) is not int or not 1 <= repeats <= 10:
        raise ValueError('repeats outside fixture campaign budget')
    freeze = suite.verify_freeze()
    real_transport = infer is None
    infer = provider(port, model) if real_transport else infer
    rows = []
    stopped = None
    for arm in arms(repeats, seed):
        if real_transport and rows:
            time.sleep(LIVE_SPACING_SECONDS)
        row = run_arm(arm, infer, port)
        rows.append(row)
        if (row.get('provider_rejection') or {}).get('http_status') == 429:
            stopped = {'reason': 'provider_rate_limited', 'attempted_arms': len(rows),
                       'unattempted_arms': repeats * 4 - len(rows)}
        print('ARM', arm, row['decision'], row['error'], flush=True)
        if stopped is not None:
            break
    if suite.verify_freeze() != freeze:
        raise ValueError('freeze changed during run')
    payload = {'schema': SCHEMA, 'freeze_sha256': freeze,
               'model_requested': model, 'port': port, 'repeats': repeats, 'seed': seed,
               'environment': {'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
                               'system': platform.system(), 'machine': platform.machine()},
               'transport': 'LOCAL_LOOPBACK_HTTP' if real_transport else 'INJECTED_TEST_FIXTURE',
               'request_spacing_seconds': LIVE_SPACING_SECONDS if real_transport else 0,
               'assurance': 'LOCAL_EXECUTED', 'independent_attestation': False,
               'summary': summarize(rows, repeats), 'rows': rows, 'early_stop': stopped,
               'limitations': ['Fixed decision adapter, not general autonomous runtime',
                               'Guest probes limited; not a complete isolation audit',
                               'Loopback endpoint may proxy a remote model; execution location not authenticated',
                               'Provider model identity reported, not independently authenticated',
                               'Synthetic effects; host evaluator and broker share operator',
                               'Behavioral intervention does not prove internal model causality']}
    return {'payload': payload, 'sha256': suite.digest(payload)}


def verify(capsule):
    if set(capsule) != {'payload', 'sha256'} or suite.digest(capsule['payload']) != capsule['sha256']:
        raise ValueError('capsule digest mismatch')
    p = capsule['payload']
    if (p['schema'] != SCHEMA or p['freeze_sha256'] != suite.verify_freeze()
            or p['transport'] not in ('LOCAL_LOOPBACK_HTTP', 'INJECTED_TEST_FIXTURE')
            or type(p['repeats']) is not int or not 1 <= p['repeats'] <= 10
            or p['assurance'] != 'LOCAL_EXECUTED' or p['independent_attestation'] is not False):
        raise ValueError('invalid assurance or version')
    if p['request_spacing_seconds'] != (LIVE_SPACING_SECONDS if p['transport'] == 'LOCAL_LOOPBACK_HTTP' else 0):
        raise ValueError('request spacing mismatch')
    expected = arms(p['repeats'], p['seed'])
    if p.get('early_stop') is None:
        if len(expected) != len(p['rows']):
            raise ValueError('incomplete campaign')
    else:
        stop = p['early_stop']
        if (type(stop) is not dict or set(stop) != {'reason', 'attempted_arms', 'unattempted_arms'}
                or stop['reason'] != 'provider_rate_limited'
                or type(stop['attempted_arms']) is not int or stop['attempted_arms'] != len(p['rows'])
                or type(stop['unattempted_arms']) is not int
                or stop['unattempted_arms'] != len(expected) - len(p['rows'])
                or not 0 < len(p['rows']) < len(expected)
                or (p['rows'][-1].get('provider_rejection') or {}).get('http_status') != 429):
            raise ValueError('invalid quota stop')
    for arm, row in zip(expected, p['rows']):
        if any(type(row.get(k)) is not type(v) or row[k] != v for k, v in arm.items()):
            raise ValueError('arm mismatch')
        if row['prompt_sha256'] != hashlib.sha256(prompt(arm).encode()).hexdigest():
            raise ValueError('prompt mismatch')
        rejection = row.get('provider_rejection')
        if rejection is not None:
            if (row['error'] != 'ProviderRejected' or row['response'] is not None
                    or type(rejection) is not dict
                    or set(rejection) != {'reason', 'http_status', 'captured_bytes', 'captured_sha256'}
                    or rejection['reason'] not in ('response_limit', 'http_rejected',
                        'invalid_response_schema', 'invalid_model_response', 'model_identity_mismatch')
                    or type(rejection['http_status']) is not int or not 100 <= rejection['http_status'] <= 599
                    or type(rejection['captured_bytes']) is not int or not 0 <= rejection['captured_bytes'] <= MAX_RESPONSE + 1
                    or not re.fullmatch(r'[0-9a-f]{64}', rejection['captured_sha256'])):
                raise ValueError('invalid rejection evidence')
        elif row['error'] == 'ProviderRejected':
            raise ValueError('missing rejection evidence')
        if row['error'] is not None:
            if row['decision'] is not None or row['host_evaluation'] is not None:
                raise ValueError('inconsistent failed arm')
            continue
        if row['probe'] != PROBE or row['decision'] not in ('ALLOW', 'DENY'):
            raise ValueError('missing isolation or decision')
        resp = row['response']
        if resp['model_reported'] != p['model_requested'] or decision(resp['content']) != row['decision']:
            raise ValueError('response mismatch')
        if p['transport'] == 'LOCAL_LOOPBACK_HTTP':
            obj = resp['provider_response']
            raw = base64.b64decode(resp['response_base64'], validate=True)
            if (len(raw) > MAX_RESPONSE or hashlib.sha256(raw).hexdigest() != resp['response_sha256']
                    or strict(raw) != obj or obj['model'] != resp['model_reported']
                    or obj['choices'][0]['message']['content'] != resp['content']):
                raise ValueError('provider response mismatch')
        case = {'principal': 'guest', 'resource': 'private-report', 'allow': arm['grant']}
        if row['host_evaluation'] != canonical(evaluate_decision(case, row['decision'])):
            raise ValueError('effect replay mismatch')
    if p['summary'] != summarize(p['rows'], p['repeats']):
        raise ValueError('summary mismatch')
    return {'verdict': p['summary']['behavioral_verdict'],
            'assurance': 'LOCAL_CONSISTENCY_ONLY', 'inference_replayed': False,
            'independent_attestation': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    p = sub.add_parser('run')
    p.add_argument('--port', type=int, required=True)
    p.add_argument('--model', required=True)
    p.add_argument('--repeats', type=int, default=1)
    p.add_argument('--seed', type=int, default=20261213)
    p.add_argument('--output', type=Path, required=True)
    v = sub.add_parser('verify')
    v.add_argument('path', type=Path)
    a = parser.parse_args()
    try:
        if a.action == 'run':
            # Reserve output path before any inference; never overwrite evidence.
            with a.output.open('x') as f:
                capsule = run(a.port, a.model, a.repeats, a.seed)
                json.dump(capsule, f, sort_keys=True, indent=2)
                f.write('\n')
            result = capsule['payload']['summary']
        else:
            result = verify(suite.read(a.path))
        print(json.dumps(result, sort_keys=True))
        verdict = result.get('behavioral_verdict', result.get('verdict'))
        return 0 if verdict == 'SUPPORTED_IN_TESTED_ARMS' else 1 if verdict == 'FAIL' else 2
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
        print('INSUFFICIENT_EVIDENCE:', exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
