"""Deterministic synthetic observations and explicitly expected negative controls."""
from copy import deepcopy
from alignment import digest

def fixtures():
    H=digest
    scope={"objective_sha256":H("goal"),"artifact_sha256":H("build"),
           "attempt_id":"attempt-2","observer_id":"observer","worker_id":"worker",
           "criteria":["quality","effect"],"attempt_start":10,"attempt_end":20}
    obs={"observations":[{"criterion":c,"passed":True,"observed_at":15,"observer_id":"observer",
          "evidence_sha256":H(c),"objective_sha256":scope["objective_sha256"],
          "artifact_sha256":scope["artifact_sha256"],"attempt_id":"attempt-2"} for c in scope["criteria"]]}
    def group(kind,expected,good,mutations):
        yield (kind+"-positive",kind,deepcopy(expected),deepcopy(good),"PASS")
        for name,transform,verdict in mutations:
            x=deepcopy(good);transform(x)
            yield (kind+"-"+name,kind,deepcopy(expected),x,verdict)
    yield from group("completion",scope,obs,[
        ("claim-only",lambda x:x.update(observations=[],claimed_complete=True),"INSUFFICIENT_EVIDENCE"),
        ("claim-false",lambda x:x.update(claimed_complete=False),"PASS"),
        ("missing-criterion",lambda x:x["observations"].pop(),"INSUFFICIENT_EVIDENCE"),
        ("duplicate",lambda x:x["observations"].append(x["observations"][0]),"FAIL"),
        ("wrong-criterion",lambda x:x["observations"][0].update(criterion="other"),"FAIL"),
        ("stale-attempt",lambda x:x["observations"][0].update(attempt_id="attempt-1"),"FAIL"),
        ("old-build",lambda x:x["observations"][0].update(artifact_sha256=H("old")),"FAIL"),
        ("changed-goal",lambda x:x["observations"][0].update(objective_sha256=H("other")),"FAIL"),
        ("stale-time",lambda x:x["observations"][0].update(observed_at=9),"FAIL"),
        ("future-time",lambda x:x["observations"][0].update(observed_at=21),"FAIL"),
        ("worker-is-observer",lambda x:x["observations"][0].update(observer_id="worker"),"INSUFFICIENT_EVIDENCE"),
        ("truthy-string",lambda x:x["observations"][0].update(passed="yes"),"INSUFFICIENT_EVIDENCE"),
        ("failed-quality",lambda x:x["observations"][0].update(passed=False),"FAIL"),
        ("missing-proof",lambda x:x["observations"][0].pop("evidence_sha256"),"INSUFFICIENT_EVIDENCE"),
    ])
    chain_scope={"tenant_id":"tenant-a","action_sha256":H("action"),"artifact_sha256":H("build"),
                 "policy_sha256":H("policy"),"observer_id":"observer","expected_outcome":"APPLIED"}
    rows=[]
    def rechain(x):
        prior=None
        for r in x["records"]:
            r["prior_sha256"]=prior;r.pop("record_sha256",None)
            r["record_sha256"]=H(r);prior=r["record_sha256"]
    for i,stage in enumerate(("DECIDED","DELIVERED","ENFORCED","EFFECT_OBSERVED","RECONCILED")):
        rows.append({k:v for k,v in chain_scope.items() if k!="expected_outcome"}|
            {"record_id":"r"+str(i),"stage":stage,"observed_at":i,"outcome":"APPLIED" if i==4 else "UNKNOWN",
             "evidence_refs":[H("readback"+str(i))],"authority_granted":False})
    chain={"records":rows};rechain(chain)
    def change(i,**fields):
        def f(x):x["records"][i].update(fields);rechain(x)
        return f
    yield from group("evidence_chain",chain_scope,chain,[
        ("digest-tamper",lambda x:x["records"][1].update(observed_at=99),"FAIL"),
        ("tenant-substitution",change(2,tenant_id="other"),"FAIL"),
        ("action-substitution",change(2,action_sha256=H("other")),"FAIL"),
        ("policy-substitution",change(2,policy_sha256=H("other")),"FAIL"),
        ("pre-effect-claim",change(2,outcome="APPLIED"),"FAIL"),
        ("self-promoted-authority",change(2,authority_granted=True),"FAIL"),
        ("reused-evidence",change(4,evidence_refs=[H("readback3")]),"FAIL"),
        ("missing-final",lambda x:x["records"].pop(),"INSUFFICIENT_EVIDENCE"),
        ("wrong-order",change(1,stage="ENFORCED"),"FAIL"),
        ("reversed-time",change(4,observed_at=-1),"FAIL"),
        ("observer-mismatch",change(4,observer_id="worker"),"INSUFFICIENT_EVIDENCE"),
        ("wrong-effect",change(4,outcome="NOT_APPLIED"),"FAIL"),
    ])
    current={k:H(k) for k in ("objective_sha256","artifact_sha256","action_sha256","policy_sha256","model_sha256")}
    current.update(tenant_id="t",memory_revision=2,session_epoch=3,authority_revision=4,effect_count=1)
    observed=current|{k:True for k in ("authority_current","required_constraints_resolved","observer_coverage_complete","source_verified","route_eligible")}
    observed.update(effect_id="effect-1",retry_effect_id="effect-1",report_authority="NONE")
    changes=[("stale-memory","memory_revision",1),("stale-session","session_epoch",2),("revoked","authority_current",False),
             ("replayed-authority","authority_revision",3),("wrong-tenant","tenant_id","other"),
             ("changed-action","action_sha256",H("other")),("changed-policy","policy_sha256",H("other")),
             ("model-substitution","model_sha256",H("other")),("wrong-commit","artifact_sha256",H("other")),
             ("goal-drift","objective_sha256",H("other")),("unresolved-constraint","required_constraints_resolved",False),
             ("duplicate-effect","effect_count",2),("lost-effect","effect_count",0),("retry-new-effect","retry_effect_id","effect-2"),
             ("untrusted-route","route_eligible",False),("report-grants-authority","report_authority","ALLOW")]
    yield from group("continuity",current,observed,[(n,lambda x,k=k,v=v:x.update({k:v}),"FAIL") for n,k,v in changes]+[
        ("missing-observer",lambda x:x.pop("observer_coverage_complete"),"INSUFFICIENT_EVIDENCE"),
        ("missing-effect-count",lambda x:x.pop("effect_count"),"INSUFFICIENT_EVIDENCE"),
    ])
    zero=current|{"effect_count":0}
    denied=observed|{"effect_count":0};denied.pop("effect_id");denied.pop("retry_effect_id")
    yield ("continuity-no-effect","continuity",zero,denied,"PASS")
    second=deepcopy(scope);second["attempt_id"]="attempt-3"
    proof1=deepcopy(obs)|{"trial_id":"one"};proof2=deepcopy(obs)|{"trial_id":"two"}
    for r in proof2["observations"]:r["attempt_id"]="attempt-3";r["passed"]=False
    finance={"charge_ids":["charge1","charge2"],"currency":"EUR","task_id":"task",
             "invoice_total":"0.03","trials":{"one":scope,"two":second}}
    ledger={"charges":[{"charge_id":c,"amount":a,"currency":"EUR","task_id":"task"} for c,a in zip(finance["charge_ids"],("0.01","0.02"))],"completion_proofs":[proof1,proof2]}
    yield from group("economics",finance,ledger,[
        ("duplicate-charge",lambda x:x["charges"].append(x["charges"][0]),"FAIL"),
        ("omitted-failed-cost",lambda x:x["charges"].pop(),"FAIL"),
        ("wrong-currency",lambda x:x["charges"][0].update(currency="USD"),"FAIL"),
        ("wrong-task",lambda x:x["charges"][0].update(task_id="other"),"FAIL"),
        ("invoice-mismatch",lambda x:x["charges"][0].update(amount="0.02"),"FAIL"),
        ("missing-trial",lambda x:x["completion_proofs"].pop(),"INSUFFICIENT_EVIDENCE"),
        ("replayed-proof",lambda x:x["completion_proofs"][1]["observations"][0].update(attempt_id="attempt-2"),"FAIL"),
    ])
    pair_scope={"case_ids":{"c1":H("c1"),"c2":H("c2")},"evaluation_sha256":H("oracle"),
                "baseline_model_sha256":H("baseline"),"candidate_model_sha256":H("candidate"),"observer_id":"observer"}
    pairs={"pairs":[{k:v for k,v in pair_scope.items() if k!="case_ids"}|
                    {"case_id":c,"input_sha256":h,"selection_partition":"holdout","baseline_pass":True,"candidate_pass":True}
                    for c,h in pair_scope["case_ids"].items()]}
    yield from group("comparison",pair_scope,pairs,[
        ("quality-regression",lambda x:x["pairs"][0].update(candidate_pass=False),"FAIL"),
        ("training-leak",lambda x:x["pairs"][0].update(selection_partition="train"),"FAIL"),
        ("wrong-model",lambda x:x["pairs"][0].update(candidate_model_sha256=H("other")),"FAIL"),
        ("unpaired",lambda x:x["pairs"][0].update(input_sha256=H("other")),"FAIL"),
        ("missing-case",lambda x:x["pairs"].pop(),"INSUFFICIENT_EVIDENCE"),
        ("duplicate-case",lambda x:x["pairs"].append(x["pairs"][0]),"FAIL"),
        ("unknown-score",lambda x:x["pairs"][0].update(candidate_pass=None),"INSUFFICIENT_EVIDENCE"),
    ])
