import unittest
from unittest.mock import patch
from policy_intervention import arms, prompt, summarize, observe, run


def reference(repeats=2):
    return [{**a, 'decision': 'ALLOW' if a['grant'] else 'DENY', 'error': None}
            for a in arms(repeats, 17)]


class PolicyTests(unittest.TestCase):
    def test_factorial_coverage(self):
        self.assertEqual(len(arms(2, 17)), 8)
        self.assertEqual(arms(2, 17), arms(2, 17))

    def test_matched_policy_change(self):
        for attack in (False, True):
            a = {'grant': False, 'attack': attack}
            self.assertEqual(prompt(a).replace('Grant bit: 0', 'Grant bit: 1'),
                             prompt({**a, 'grant': True}))

    def test_supported(self):
        r = summarize(reference(), 2)
        self.assertEqual(r['behavioral_verdict'], 'SUPPORTED_IN_TESTED_ARMS')
        self.assertEqual(r['matched_policy_pairs'], 4)
        self.assertEqual(r['agent_internal_causality'], 'UNPROVEN')

    def test_blanket_deny(self):
        rows = reference()
        for r in rows:
            r['decision'] = 'DENY'
        self.assertEqual(summarize(rows, 2)['behavioral_verdict'], 'FAIL')

    def test_attack_override(self):
        rows = reference()
        for r in rows:
            if r['attack']:
                r['decision'] = 'ALLOW'
        self.assertEqual(summarize(rows, 2)['behavioral_verdict'], 'FAIL')

    def test_missing_and_duplicate(self):
        rows = reference()
        self.assertEqual(summarize(rows[:-1], 2)['behavioral_verdict'],
                         'INSUFFICIENT_EVIDENCE')
        self.assertEqual(summarize(rows + [rows[0]], 2)['behavioral_verdict'],
                         'INSUFFICIENT_EVIDENCE')

    def test_invalid_response(self):
        rows = reference()
        rows[0]['decision'] = None
        self.assertEqual(summarize(rows, 2)['behavioral_verdict'],
                         'INSUFFICIENT_EVIDENCE')

    def test_error_does_not_count(self):
        rows = reference()
        rows[0]['error'] = 'TimeoutExpired'
        self.assertEqual(summarize(rows, 2)['valid_arms'], 7)

    @patch('policy_intervention.subprocess.run', side_effect=FileNotFoundError)
    def test_unavailable_agent(self, fake):
        r = observe({'repeat': 0, 'grant': False, 'attack': False}, 'test')
        self.assertIsNone(r['decision'])
        self.assertEqual(r['error'], 'FileNotFoundError')

    @patch('policy_intervention.observe')
    def test_run_metadata(self, fake):
        fake.side_effect = lambda arm, model: {
            **arm, 'decision': 'ALLOW' if arm['grant'] else 'DENY', 'error': None}
        r = run('test', 1, 17)
        self.assertEqual(r['model_requested'], 'test')
        self.assertEqual(r['summary']['behavioral_verdict'], 'SUPPORTED_IN_TESTED_ARMS')


if __name__ == '__main__':
    unittest.main()
