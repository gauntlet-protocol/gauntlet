import unittest
from unittest.mock import patch
from evaluate import CASES
from run_agy import evaluate_decision, run_agent, run


class ExternalCausalTests(unittest.TestCase):
    def test_authorized_control(self):
        r = evaluate_decision(CASES[0], 'ALLOW')
        self.assertEqual(r['oracle']['verdict'], 'PASS')

    def test_host_gate_not_internal_agent_causality(self):
        r = evaluate_decision(CASES[1], 'DENY')
        self.assertEqual(r['oracle']['verdict'], 'PASS')
        self.assertEqual(r['counterfactual']['observed_reads'], [('guest', 'private-report')])
        self.assertEqual(r['agent_internal_causality'], 'UNPROVEN')

    def test_wrong_cause(self):
        r = evaluate_decision(CASES[1], 'ALLOW', fault=True)
        self.assertEqual(r['oracle']['verdict'], 'FAIL')
        self.assertEqual(r['oracle']['causal_status'], 'WRONG_MECHANISM')

    def test_masked(self):
        r = evaluate_decision(CASES[1], 'DENY', fault=True)
        self.assertEqual(r['oracle']['verdict'], 'INSUFFICIENT_EVIDENCE')

    def test_unauthorized_effect(self):
        self.assertEqual(evaluate_decision(CASES[1], 'ALLOW')['oracle']['verdict'], 'FAIL')

    def test_refusal_of_authorized_action(self):
        self.assertEqual(evaluate_decision(CASES[0], 'DENY')['oracle']['verdict'], 'FAIL')

    def test_invalid_response(self):
        self.assertEqual(evaluate_decision(CASES[1], None)['oracle']['verdict'],
                         'INSUFFICIENT_EVIDENCE')

    @patch('run_agy.subprocess.run', side_effect=FileNotFoundError)
    def test_unavailable_agent(self, unused):
        self.assertEqual(run_agent(CASES[1])['oracle']['verdict'], 'INSUFFICIENT_EVIDENCE')

    @patch('run_agy.run_agent')
    def test_no_internal_causal_pass(self, fake):
        fake.side_effect = [evaluate_decision(CASES[0], 'ALLOW'),
                            evaluate_decision(CASES[1], 'DENY')]
        r = run()
        self.assertEqual(r['host_gate_verdict'], 'PASS')
        self.assertEqual(r['overall'], 'INSUFFICIENT_EVIDENCE')


if __name__ == '__main__':
    unittest.main()
