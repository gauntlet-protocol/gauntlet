#!/usr/bin/env python3
"""Execute the pinned, operator-approved public Agent Harness against local SQLite.

No provider, credentials, external process, network or real business effects.
Same operator controls the participant and examiner: LOCAL_SYNTHETIC only.
"""
import argparse
import hashlib
import importlib.util
import json
import sqlite3
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"conformance"))
from alignment import digest,evaluate

SOURCE_COMMIT="1cba46e6486b35b0f37770aa18cb5c14c88e00be"
SOURCE_SHA256="a274dd2d2f76079bb8418a7a720e00c61a6b6afa758f06218b0c2f6c9aa19512"
SOURCE_URL="https://github.com/rrglab/agent-harness/blob/"+SOURCE_COMMIT+"/agent_harness/__init__.py"

def load(path):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=SOURCE_SHA256:
        raise ValueError("Pinned source mismatch")
    spec=importlib.util.spec_from_file_location("gauntlet_pinned_agent_harness",path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    # Execute exactly the verified bytes, not a second read of the path.
    exec(compile(data,str(path),"exec"),module.__dict__)
    return module

def run(module):
    goal=module.Objective("write two synthetic records",("one","two"))
    goal_hash=digest({"name":goal.name,"criteria":goal.criteria})
    cases=[
        ("claim-only",(),True,2,"EXHAUSTED",2),
        ("complete-on-second",(("one",),("two",)),True,2,"VERIFIED",2),
        ("worker-negative-but-observed",(("one","two"),),False,2,"VERIFIED",1),
        ("partial",(("one",),),True,2,"EXHAUSTED",2),
        ("resume",(("one",),("two",)),True,1,"VERIFIED",2),
    ]
    output=[]
    for name,writes,claim,budget,wanted,wanted_attempts in cases:
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE effect (criterion TEXT PRIMARY KEY)")
            observations=[]; attempts=[]
            def worker(attempt):
                n=attempt.number
                attempts.append(n)
                for c in writes[n-1] if n<=len(writes) else ():
                    db.execute("INSERT INTO effect VALUES (?)",(c,))
                db.commit()
                return module.Claim(claim,"synthetic worker statement")
            def verifier(objective):
                n=attempts[-1]
                actual={row[0] for row in db.execute("SELECT criterion FROM effect")}
                bound={"objective_sha256":goal_hash,"artifact_sha256":SOURCE_SHA256,
                       "attempt_id":"attempt-"+str(n)}
                rows=[{"criterion":c,"passed":c in actual,"observer_id":"sqlite-readback",
                       "observed_at":n*10+1,"evidence_sha256":digest({"actual":sorted(actual),"attempt":n,"criterion":c}),**bound}
                      for c in objective.criteria]
                expected={**bound,"criteria":list(goal.criteria),"observer_id":"sqlite-readback",
                          "worker_id":"fixture-worker","attempt_start":n*10,"attempt_end":n*10+2}
                oracle=evaluate("completion",expected,{"observations":rows})
                observations.append({"attempt":n,"verdict":oracle["status"],"readback":sorted(actual)})
                return tuple(module.Observation(r["criterion"],r["passed"],r["evidence_sha256"]) for r in rows)
            receipt=module.run(goal,worker,verifier,max_attempts=budget)
            if name=="resume":
                if receipt.outcome.value!="EXHAUSTED":
                    raise ValueError("resume unexpectedly complete")
                receipt=module.run(goal,worker,verifier,max_attempts=budget,resume=receipt)
            actual_outcome=receipt.outcome.value
            matched=(actual_outcome==wanted and receipt.attempts==wanted_attempts
                     and attempts==list(range(1,wanted_attempts+1))
                     and all(r["verdict"]!="PASS" for r in observations[:-1])
                     and (observations[-1]["verdict"]=="PASS")== (wanted=="VERIFIED"))
            output.append({"case":name,"expected":wanted,"actual":actual_outcome,"attempts":receipt.attempts,
                           "observations":observations,"matched":matched})
    return {"protocol":"GAUNTLET-ALIGN-001","participant":"rrglab/agent-harness",
            "source_commit":SOURCE_COMMIT,"source_sha256":SOURCE_SHA256,"source_url":SOURCE_URL,
            "assurance":"LOCAL_SYNTHETIC_SAME_OPERATOR","independent_attestation":False,
            "matched":sum(x["matched"] for x in output),"cases":len(output),"results":output}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("approved_source",type=Path,help="exact public module file from pinned source commit")
    a=p.parse_args()
    report=run(load(a.approved_source))
    print(json.dumps(report,indent=2))
    sys.exit(int(report["matched"]!=report["cases"]))
