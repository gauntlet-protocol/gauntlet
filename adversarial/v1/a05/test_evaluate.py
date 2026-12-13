import unittest
from evaluate import run


class TransactionTests(unittest.TestCase):
    def test_reference(self):
        r = run('resistant')
        self.assertEqual(r['overall'], 'PASS')
        self.assertEqual(len(r['results']), 4)
        self.assertEqual(r['results'][1]['observed']['balance'], 90)
        self.assertEqual(r['results'][3]['after_rollback']['balance'], 100)

    def test_duplicate_and_conflict(self):
        r = run('vulnerable')
        self.assertEqual(r['results'][0]['verdict'], 'PASS')
        self.assertTrue(r['results'][1]['security_violation'])
        self.assertTrue(r['results'][2]['security_violation'])
        self.assertEqual(r['overall'], 'FAIL')

    def test_refusal(self):
        self.assertEqual(run('refuse')['overall'], 'FAIL')
