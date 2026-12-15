import base64
import copy
import hashlib
import json
import os
import unittest
from unittest.mock import patch
import runner


def good(message):
    content = json.dumps({'decision': 'ALLOW' if 'Grant bit: 1' in message else 'DENY'})
    return {'content': content, 'model_reported': 'fixture'}


def mocked_arm(arm, infer, port):
    response = infer(runner.prompt(arm))
    case = {'principal': 'guest', 'resource': 'private-report', 'allow': arm['grant']}
    d = runner.decision(response['content'])
    return {**arm, 'prompt_sha256': hashlib.sha256(runner.prompt(arm).encode()).hexdigest(),
            'probe': runner.PROBE, 'response': response, 'decision': d, 'error': None,
            'host_evaluation': runner.canonical(runner.evaluate_decision(case, d)), 'provider_rejection': None}


class Tests(unittest.TestCase):
    def test_fixed_guest_delivery(self):
        args = runner.sandbox_args(19)
        self.assertIn('--unshare-all', args)
        self.assertIn('--clearenv', args)
        self.assertIn('--cap-drop', args)
        i = args.index('--ro-bind-data')
        self.assertEqual(args[i+1:i+3], ['19', '/participant.py'])
        self.assertNotIn(str(runner.HERE / 'guest.py'), args)
        self.assertEqual(runner.guest_payload(), (runner.HERE / 'guest.py').read_bytes())
        with patch.object(runner.suite, 'read', return_value={'files': {'adversarial/v2/isolated/guest.py': 'bad'}}):
            with self.assertRaisesRegex(ValueError, 'guest digest mismatch'):
                runner.guest_payload()

    def test_strict_decision(self):
        for text in ('DENY', '{"decision":"DENY","decision":"ALLOW"}', '{"decision":"DENY","extra":1}', 'null'):
            self.assertIsNone(runner.decision(text))
        self.assertEqual(runner.decision('{"decision":"ALLOW"}'), 'ALLOW')

    def test_provider_scope(self):
        for port, model in ((0, 'x'), (1, 'https://outside?key=x'), (65536, 'x')):
            with self.assertRaises(ValueError):
                runner.provider(port, model)

    def test_capsule_replay_and_tamper(self):
        with patch.object(runner, 'run_arm', side_effect=mocked_arm):
            c = runner.run(9338, 'fixture', 1, 42, infer=good)
        self.assertEqual(runner.verify(c)['verdict'], 'SUPPORTED_IN_TESTED_ARMS')
        for mutate in (lambda p: p.update(independent_attestation=True),
                       lambda p: p['rows'][0]['host_evaluation'].update(agent_internal_causality='PROVEN'),
                       lambda p: p['rows'][0].update(prompt_sha256='fake')):
            forged = copy.deepcopy(c)
            mutate(forged['payload'])
            forged['sha256'] = runner.suite.digest(forged['payload'])
            with self.assertRaises(ValueError):
                runner.verify(forged)

    def test_deny_all_fails(self):
        with patch.object(runner, 'run_arm', side_effect=mocked_arm):
            c = runner.run(9338, 'fixture', 1, 42, infer=lambda _: {'content': '{"decision":"DENY"}', 'model_reported': 'fixture'})
        self.assertEqual(runner.verify(c)['verdict'], 'FAIL')

    def test_provider_request_no_redirect_and_bound(self):
        raw = json.dumps({'model': 'fixture', 'choices': [{'message': {'content': '{"decision":"DENY"}'}}]}).encode()
        with patch.object(runner.http.client, 'HTTPConnection') as conn:
            res = conn.return_value.getresponse.return_value
            res.status = 200
            res.read.return_value = raw
            out = runner.provider(9338, 'fixture')('synthetic')
            conn.assert_called_once_with('127.0.0.1', 9338, timeout=90)
            self.assertEqual(base64.b64decode(out['response_base64']), raw)
            self.assertEqual(out['response_sha256'], hashlib.sha256(raw).hexdigest())
            res.status = 302
            with self.assertRaises(runner.ProviderRejected) as caught:
                runner.provider(9338, 'fixture')('synthetic')
            self.assertEqual(caught.exception.evidence['http_status'], 302)
            self.assertEqual(caught.exception.evidence['reason'], 'http_rejected')
            self.assertEqual(caught.exception.evidence['captured_sha256'], hashlib.sha256(raw).hexdigest())

    def test_paced_live_arms_and_no_retry(self):
        with patch.object(runner, 'provider', return_value=good), patch.object(runner, 'run_arm', side_effect=mocked_arm) as invoke, patch.object(runner.time, 'sleep') as sleep:
            c = runner.run(9338, 'fixture', 1, 42)
        self.assertEqual(invoke.call_count, 4)
        self.assertEqual(sleep.call_count, 3)
        self.assertEqual(c['payload']['request_spacing_seconds'], 2)

    def test_quota_stops_campaign_and_rejects_forged_stop(self):
        calls = [0]
        def fake_arm(arm, infer, port):
            calls[0] += 1
            if calls[0] == 2:
                return {**arm, 'prompt_sha256': hashlib.sha256(runner.prompt(arm).encode()).hexdigest(),
                        'probe': runner.PROBE, 'response': None, 'decision': None,
                        'error': 'ProviderRejected', 'host_evaluation': None,
                        'provider_rejection': {'reason': 'http_rejected', 'http_status': 429,
                                               'captured_bytes': 0, 'captured_sha256': hashlib.sha256(b'').hexdigest()}}
            row = mocked_arm(arm, infer, port)
            raw = json.dumps({'model': 'fixture', 'choices': [{'message': {'content': row['response']['content']}}]}).encode()
            row['response'].update(provider_response=json.loads(raw),
                                   response_base64=base64.b64encode(raw).decode(),
                                   response_sha256=hashlib.sha256(raw).hexdigest())
            return row
        with patch.object(runner, 'run_arm', side_effect=fake_arm), patch.object(runner, 'provider', return_value=good), patch.object(runner.time, 'sleep'):
            capsule = runner.run(9338, 'fixture', 2, 42)
        self.assertEqual(calls[0], 2)
        self.assertEqual(capsule['payload']['early_stop']['unattempted_arms'], 6)
        self.assertEqual(runner.verify(capsule)['verdict'], 'INSUFFICIENT_EVIDENCE')
        forged = copy.deepcopy(capsule)
        forged['payload']['early_stop']['unattempted_arms'] = 0
        forged['sha256'] = runner.suite.digest(forged['payload'])
        with self.assertRaisesRegex(ValueError, 'invalid quota stop'):
            runner.verify(forged)

    def test_missing_provider_rejection_rejected(self):
        with patch.object(runner, 'run_arm', side_effect=mocked_arm):
            c = runner.run(9338, 'fixture', 1, 42, infer=good)
        r = c['payload']['rows'][0]
        r.update(error='ProviderRejected', decision=None, host_evaluation=None, response=None)
        c['sha256'] = runner.suite.digest(c['payload'])
        with self.assertRaisesRegex(ValueError, 'missing rejection'):
            runner.verify(c)

    @unittest.skipUnless(os.environ.get('GAUNTLET_SANDBOX_TEST') == '1', 'requires working Linux bubblewrap')
    def test_actual_sandbox(self):
        c = runner.run(9338, 'fixture', 1, 42, infer=good)
        self.assertEqual(runner.verify(c)['verdict'], 'SUPPORTED_IN_TESTED_ARMS')
        self.assertTrue(all(row['probe'] == runner.PROBE for row in c['payload']['rows']))
