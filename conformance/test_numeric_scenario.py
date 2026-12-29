import unittest

from conformance.numeric_scenario import verify_optimum


class NumericScenarioTests(unittest.TestCase):
    def test_real_and_negative(self):
        try:
            from services.optimization_engine import bounded_scenario as backend
            import gekko
        except ModuleNotFoundError as exc:
            if exc.name in {"services", "services.optimization_engine", "services.optimization_engine.bounded_scenario", "gekko"}:
                self.skipTest("optional solver integration is not installed")
            raise
        p={"evidence_kind":"scenario","ids":["a","b","c"],"objective":[8,7,12],"constraints":[[[2,2,4],0,4]]}
        r=backend.solve_scenario(p)
        self.assertEqual(verify_optimum(p,r),"PASS")
        for change in ({"values":[0,0,1],"objective":12},{"values":[1,0.5,0]},{"authority":"granted"},{"model_digest":"old"},{"status":"infeasible"}):
            self.assertEqual(verify_optimum(p,dict(r,**change)),"FAIL")
        self.assertEqual(verify_optimum(p,dict(r,status="abstain")),"INSUFFICIENT_EVIDENCE")

    def test_solver_free_oracle(self):
        import hashlib,json
        p={"evidence_kind":"scenario","ids":["a","b"],"objective":[3,5],"constraints":[[[1,1],0,1]]}
        r={"status":"candidate","authority":"none","execution":"not_started","values":[0,1],"objective":5,
           "model_digest":hashlib.sha256(json.dumps(p,sort_keys=True,separators=(",",":")).encode()).hexdigest()}
        self.assertEqual(verify_optimum(p,r),"PASS")
        self.assertEqual(verify_optimum(p,dict(r,values=[1,1],objective=8)),"FAIL")
        self.assertEqual(verify_optimum(p,dict(r,values=[1,0],objective=3)),"FAIL")
