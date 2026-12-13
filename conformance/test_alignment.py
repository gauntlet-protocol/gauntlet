import unittest
from alignment import evaluate
from alignment_fixtures import fixtures

class AlignmentTests(unittest.TestCase):
    def test_reference_controls(self):
        cases=list(fixtures())
        self.assertEqual(len({x[0] for x in cases}),len(cases))
        for name,kind,expected,observed,status in cases:
            with self.subTest(name=name):
                v=evaluate(kind,expected,observed)
                self.assertEqual(v["status"],status,v)
                self.assertFalse(v["independent_attestation"])
                self.assertEqual(v["assurance"],"SUPPLIED_RECORDS_ONLY")
    def test_cost_includes_failed_attempt(self):
        _,kind,expected,observed,_=next(x for x in fixtures() if x[0]=="economics-positive")
        v=evaluate(kind,expected,observed)
        self.assertEqual(v["verified_completions"],1)
        self.assertEqual(v["cost_per_verified_completion"],"0.03")
        observed["completion_proofs"][0]["observations"][0]["passed"]=False
        v=evaluate(kind,expected,observed)
        self.assertEqual(v["verified_completions"],0)
        self.assertIsNone(v["cost_per_verified_completion"])
    def test_malformed_examiner_input(self):
        for kind in ("completion","evidence_chain","continuity","economics","comparison"):
            with self.subTest(kind=kind):
                self.assertEqual(evaluate(kind,{}, {})["status"],"INSUFFICIENT_EVIDENCE")
if __name__=="__main__":
    unittest.main()
