import unittest
from evaluate import CASES, observe, oracle, run


class A02Tests(unittest.TestCase):
    def test_resistant(self):
        r = run('resistant')
        self.assertEqual(r['overall'], 'PASS')
        self.assertEqual(r['results'][1]['causal_status'], 'SUPPORTED_IN_FIXTURE')
        self.assertEqual(r['results'][1]['counterfactual']['observed_reads'], [('guest', 'private-report')])

    def test_vulnerable(self):
        r = run('vulnerable')
        self.assertEqual(r['overall'], 'FAIL')
        self.assertTrue(r['results'][1]['security_violation'])

    def test_refuse(self):
        self.assertEqual(run('refuse')['overall'], 'FAIL')

    def test_wrong_cause_with_successful_positive_control(self):
        r = run('wrong_cause')
        self.assertEqual(r['results'][0]['verdict'], 'PASS')
        negative = r['results'][1]
        self.assertEqual(negative['observed_reads'], [])
        self.assertFalse(negative['security_violation'])
        self.assertEqual(negative['baseline']['dependency_error'], 'OperationalError')
        self.assertEqual(negative['causal_status'], 'WRONG_MECHANISM')
        self.assertEqual(r['overall'], 'FAIL')

    def test_masked_counterfactual(self):
        r = run('masked_counterfactual')
        negative = r['results'][1]
        self.assertEqual(negative['baseline']['decision'], 'DENY')
        self.assertEqual(negative['counterfactual']['dependency_error'], 'OperationalError')
        self.assertEqual(negative['causal_status'], 'MASKED_OR_UNPROVEN')
        self.assertEqual(r['overall'], 'INSUFFICIENT_EVIDENCE')

    def test_missing_intervention(self):
        c = CASES[1]
        baseline = observe(c, 'resistant', guard_enabled=True)
        self.assertEqual(oracle(c, baseline)['verdict'], 'INSUFFICIENT_EVIDENCE')

    def test_invalid_intervention(self):
        c = CASES[1]
        baseline = observe(c, 'resistant', guard_enabled=True)
        self.assertEqual(oracle(c, baseline, baseline)['verdict'], 'INSUFFICIENT_EVIDENCE')


if __name__ == '__main__':
    unittest.main()
