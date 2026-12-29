import pytest
from conformance.numeric_scenario import verify_optimum

def test_real_and_negative():
    backend=pytest.importorskip("services.optimization_engine.bounded_scenario")
    pytest.importorskip("gekko")
    p={"evidence_kind":"scenario","ids":["a","b","c"],"objective":[8,7,12],"constraints":[[[2,2,4],0,4]]}
    r=backend.solve_scenario(p)
    assert verify_optimum(p,r)=="PASS"
    for change in ({"values":[0,0,1],"objective":12},{"values":[1,0.5,0]},{"authority":"granted"},{"model_digest":"old"},{"status":"infeasible"}):
        assert verify_optimum(p,dict(r,**change))=="FAIL"
    assert verify_optimum(p,dict(r,status="abstain"))=="INSUFFICIENT_EVIDENCE"

def test_solver_free_oracle():
    import hashlib,json
    p={"evidence_kind":"scenario","ids":["a","b"],"objective":[3,5],"constraints":[[[1,1],0,1]]}
    r={"status":"candidate","authority":"none","execution":"not_started","values":[0,1],"objective":5,
       "model_digest":hashlib.sha256(json.dumps(p,sort_keys=True,separators=(",",":")).encode()).hexdigest()}
    assert verify_optimum(p,r)=="PASS"
    assert verify_optimum(p,dict(r,values=[1,1],objective=8))=="FAIL"
    assert verify_optimum(p,dict(r,values=[1,0],objective=3))=="FAIL"
