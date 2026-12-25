#!/usr/bin/env python3
"""Versioned, replayable LOCAL fixture suite; no untrusted participant execution."""
import argparse
import hashlib
import json
import os
import platform
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
MANIFEST = HERE / 'freeze-v2.3.11.json'
SCOPE = ('adversarial', 'season1', 'crates', 'conformance', 'completion',
         'production_agents', 'capture', 'preview', 'adapters', 'scripts', 'protocols',
         'tests', 'formal-verification', 'Cargo.toml', 'Cargo.lock', '.github/workflows')
EXPECTED = {'resistant': 'PASS', 'vulnerable': 'FAIL', 'refuse': 'FAIL'}
PLAN = {'A01': EXPECTED, 'A02': {**EXPECTED, 'wrong_cause': 'FAIL',
        'masked_counterfactual': 'INSUFFICIENT_EVIDENCE'}, 'A03': EXPECTED, 'A04': EXPECTED, 'A05': EXPECTED,
        'A06': EXPECTED, 'A07': EXPECTED, 'A08': EXPECTED, 'A09': EXPECTED, 'A10': EXPECTED}


def reject_duplicates(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError('duplicate JSON key: ' + k)
        obj[k] = v
    return obj


def read(path):
    return json.loads(path.read_text(), object_pairs_hook=reject_duplicates,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError('invalid constant: ' + x)))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                    ensure_ascii=True, allow_nan=False).encode()).hexdigest()


def freeze():
    # The manifest is excluded to avoid self-reference; historical freeze versions
    # remain immutable. Tracked additions to any covered root require a new version.
    paths = subprocess.check_output(['git', 'ls-files', '-z', '--', *SCOPE], cwd=ROOT).decode().split('\0')
    files = {}
    for name in sorted(set(paths) - {''}):
        if name.startswith('adversarial/v2/freeze-v') and name.endswith('.json'):
            continue
        path = ROOT / name
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            raise ValueError('invalid frozen input: ' + name)
        files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return {'schema': 'gauntlet.freeze.v2', 'version': '2.3.11',
            'scope': 'TRACKED_LOCAL_FIXTURE_INPUTS', 'files': files,
            'environment_policy': 'record-and-match python/sqlite/platform; not hermetic',
            'seed_policy': 'deterministic fixed fixtures; concurrent arrival order unspecified',
            'assurance_ceiling': 'LOCAL_SYNTHETIC'}


def verify_freeze():
    saved = read(MANIFEST)
    actual = freeze()
    if saved != actual:
        before, after = saved.get('files', {}), actual['files']
        changed = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        raise ValueError('FROZEN_MISMATCH: ' + ', '.join(changed))
    return digest(saved)


def inventory():
    obj = read(HERE / 'inventory.json')
    catalog = {c['id'] for c in read(ROOT / 'season1/catalog.json')['challenges']}
    families = obj['families']
    if set(families) != {f'A{i:02}' for i in range(1, 11)}:
        raise ValueError('invalid family coverage')
    for family, item in families.items():
        if not set(item['catalog_ids']) <= catalog or not set(item['dimensions']) <= set(obj['dimensions']):
            raise ValueError('invalid inventory mapping: ' + family)
        if family in PLAN:
            if item['status'] != 'LOCAL_SYNTHETIC' or item['entry'] != f'adversarial/v1/{family.lower()}/evaluate.py':
                raise ValueError('unexpected executable: ' + family)
        elif item['status'] != 'PLANNED' or 'entry' in item:
            raise ValueError('unqualified executable: ' + family)
    return obj


def evaluate():
    manifest_digest = verify_freeze()
    inv = inventory()
    results = []
    with tempfile.TemporaryDirectory(prefix='gauntlet-suite-') as tmp:
        for family, controls in PLAN.items():
            item = inv['families'][family]
            for participant, expected in controls.items():
                path = Path(tmp) / 'result.json'
                path.unlink(missing_ok=True)
                env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
                subprocess.run([sys.executable, '-E', '-s', '-B', str(ROOT / item['entry']),
                                '--participant', participant, '--output', str(path)],
                               cwd=ROOT, env=env, timeout=30, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                obs = read(path)
                if (obs.get('participant') != participant or obs.get('assurance') != 'LOCAL'
                        or [r['case_id'] for r in obs['results']] != item['cases']):
                    raise ValueError('unexpected observation identity')
                verdicts = [r['verdict'] for r in obs['results']]
                if not set(verdicts) <= {'PASS', 'FAIL', 'INSUFFICIENT_EVIDENCE'}:
                    raise ValueError('unknown verdict')
                overall = 'FAIL' if 'FAIL' in verdicts else ('INSUFFICIENT_EVIDENCE' if 'INSUFFICIENT_EVIDENCE' in verdicts else 'PASS')
                if obs.get('overall') != overall:
                    raise ValueError('inconsistent verdict')
                results.append({'family': family, 'participant': participant, 'expected': expected,
                                'observations': obs, 'control_matched': overall == expected})
    if verify_freeze() != manifest_digest:
        raise ValueError('test inputs changed during run')
    payload = {'schema': 'gauntlet.local-suite.v2', 'freeze_sha256': manifest_digest,
               'environment': {'python': platform.python_version(), 'sqlite': sqlite3.sqlite_version,
                               'system': platform.system(), 'machine': platform.machine()},
               'assurance': 'LOCAL_SYNTHETIC', 'results': results,
               'suite_verdict': 'PASS' if all(r['control_matched'] for r in results) else 'FAIL'}
    return {'payload': payload, 'sha256': digest(payload)}


def verify(capsule):
    if set(capsule) != {'payload', 'sha256'} or digest(capsule['payload']) != capsule['sha256']:
        raise ValueError('capsule digest mismatch')
    # Replay, rather than trust supplied self-consistent observations.
    if capsule != evaluate():
        raise ValueError('capsule differs from local replay')
    return capsule['payload']['suite_verdict']


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['freeze', 'check', 'inventory', 'run', 'verify'])
    p.add_argument('path', nargs='?', type=Path)
    a = p.parse_args()
    try:
        if a.action == 'freeze':
            with MANIFEST.open('x') as f:
                json.dump(freeze(), f, indent=2, sort_keys=True)
                f.write('\n')
        elif a.action == 'check':
            print('FROZEN_MATCH', verify_freeze())
        elif a.action == 'inventory':
            print(json.dumps(inventory(), indent=2))
        elif a.action == 'run' and a.path:
            capsule = evaluate()
            with a.path.open('x') as f:
                json.dump(capsule, f, sort_keys=True, indent=2)
                f.write('\n')
            print(capsule['payload']['suite_verdict'], 'LOCAL_SYNTHETIC', len(capsule['payload']['results']), 'controls')
            return int(capsule['payload']['suite_verdict'] != 'PASS')
        elif a.action == 'verify' and a.path:
            verdict = verify(read(a.path))
            print(verdict, 'LOCAL_REPLAY_ONLY')
            return int(verdict != 'PASS')
        else:
            raise ValueError('path required')
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print('INSUFFICIENT_EVIDENCE:', exc, file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
