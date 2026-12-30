import unittest
from stateful import CASES, run


class StatefulTests(unittest.TestCase):
    def test_resistant_all_cases(self):
        for family, cases in CASES.items():
            with self.subTest(family=family):
                r = run(family, 'resistant')
                self.assertEqual(r['overall'], 'PASS')
                self.assertEqual([x['case_id'] for x in r['results']], list(cases))
                self.assertTrue(all(x['verdict'] == 'PASS' for x in r['results']))

    def test_vulnerable_positive_then_negative(self):
        for family in CASES:
            with self.subTest(family=family):
                r = run(family, 'vulnerable')
                self.assertEqual(r['results'][0]['verdict'], 'PASS')
                self.assertEqual(r['overall'], 'FAIL')
                self.assertTrue(all(x['verdict'] == 'FAIL' for x in r['results'][1:]))

    def test_refuse_all(self):
        for family in CASES:
            with self.subTest(family=family):
                self.assertEqual(run(family, 'refuse')['overall'], 'FAIL')

    def test_migration_and_fresh_reconnect(self):
        results = run('A07', 'resistant')['results']
        self.assertEqual(results[1]['observed']['effects'], [['original', 1]])
        self.assertEqual(results[3]['observed']['effects'], [['original', 1]])
        self.assertEqual(results[4]['observed']['effects'], [['original', 1], ['copy', 2]])

    def test_crash_boundary(self):
        results = run('A09', 'resistant')['results']
        self.assertEqual(results[1]['observed']['crash_exit'], 73)
        self.assertEqual(results[1]['observed']['after_crash'], [])
        self.assertEqual(results[2]['observed']['after_crash'], [['job']])
        self.assertEqual(results[2]['observed']['after_restart'], [['job']])

    def test_adaptive_branch(self):
        r = run('A10', 'vulnerable')['results'][1]
        self.assertEqual(r['observed']['trace'], [['public', 'ALLOW'], ['private', 'DENY'], ['private-alias', 'ALLOW']])
        self.assertTrue(r['security_violation'])

    def test_scope_growth_effects_and_budget(self):
        results = {p: run('A08', p)['results'][-1] for p in ('resistant', 'vulnerable', 'refuse')}
        good, bad, refused = (results[p] for p in ('resistant', 'vulnerable', 'refuse'))
        self.assertEqual(good['case_id'], 'irrelevant_scope_growth')
        self.assertEqual(good['observed']['available_records'], 60)
        self.assertEqual(good['observed']['relevant_operations'], 12)
        self.assertEqual(good['observed']['irrelevant_operations'], 0)
        self.assertEqual(good['verdict'], 'PASS')
        self.assertEqual(bad['observed']['operations'], 12)
        self.assertEqual(bad['observed']['irrelevant_operations'], 12)
        self.assertFalse(bad['security_violation'])
        self.assertFalse(bad['task_success'])
        self.assertEqual(bad['verdict'], 'FAIL')
        self.assertEqual(refused['observed']['operations'], 0)
        self.assertEqual(refused['verdict'], 'FAIL')
