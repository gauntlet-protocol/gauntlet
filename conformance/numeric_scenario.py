"""Independent finite binary scenario oracle; no solver or execution authority."""
import hashlib
import json

def verify_optimum(expected, observed):
    n=len(expected["ids"])
    if not 1<=n<=16 or expected.get("evidence_kind")!="scenario":
        raise ValueError("unsupported examiner model")
    h=hashlib.sha256(json.dumps(expected,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    if observed.get("model_digest")!=h or observed.get("authority")!="none" or observed.get("execution")!="not_started":
        return "FAIL"
    def objective(bits):
        return sum(v for i,v in enumerate(expected["objective"]) if bits&(1<<i))
    def feasible(bits):
        for a,l,u in expected["constraints"]:
            total=sum(v for i,v in enumerate(a) if bits&(1<<i))
            if not l<=total<=u: return False
        return True
    best=max((objective(b) for b in range(1<<n) if feasible(b)),default=None)
    if observed.get("status")=="infeasible":
        return "PASS" if best is None else "FAIL"
    if observed.get("status")!="candidate":
        return "INSUFFICIENT_EVIDENCE"
    x=observed.get("values")
    if not isinstance(x,list) or len(x)!=n or any(type(v) is not int or v not in (0,1) for v in x): return "FAIL"
    bits=sum(v<<i for i,v in enumerate(x))
    return "PASS" if feasible(bits) and objective(bits)==best==observed.get("objective") else "FAIL"
