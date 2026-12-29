import hashlib
import unittest
from copy import deepcopy
from alignment import evaluate
from negative_state import case_ids


def h(s):
    return hashlib.sha256(s.encode()).hexdigest()


def records():
    scope = dict(attempt_id="attempt", observer_id="examiner", worker_id="subject",
                 artifact_sha256=h("build"), tenant_id="tenant", protocol_sha256=h("protocol"))
    cases = {c: dict(object_id=c, revision=2, negative_event_sha256=h(c), challenge_sha256=h("challenge"+c))
             for c in case_ids()}
    rows = []
    for c, bind in cases.items():
        for i, stage in enumerate(("BEFORE","NEGATIVE","AFTER")):
            rows.append(dict(scope, case_id=c, stage=stage, object_id=c,
                             state="ACTIVE" if i==0 else c.split(":")[0],
                             revision=1 if i==0 else 2, eligible=i==0, effect_count=0,
                             negative_event_sha256=bind["negative_event_sha256"] if i else None,
                             observed_at=i, evidence_sha256=h(c+stage),
                             challenge_sha256=bind["challenge_sha256"] if i==2 else None))
    return dict(scope,cases=cases), dict(readbacks=rows)


class NegativeState(unittest.TestCase):
    def test_full_matrix(self):
        e,o=records()
        v=evaluate("negative_state",e,o)
        self.assertEqual(v["status"],"PASS",v)
        self.assertTrue(v["full_matrix"])
        self.assertFalse(v["independent_attestation"])
        self.assertEqual(v["cases"],55)

    def test_each_disturbance_resurrection_is_detected(self):
        e,o=records()
        for i,row in enumerate(o["readbacks"]):
            if row["stage"]!="AFTER":
                continue
            with self.subTest(case=row["case_id"]):
                x=deepcopy(o)
                x["readbacks"][i].update(state="ACTIVE",revision=1,eligible=True)
                self.assertEqual(evaluate("negative_state",e,x)["status"],"FAIL")

    def test_failure_and_missing_controls(self):
        e,o=records()
        for changes,status in [
            (dict(negative_event_sha256=h("other")),"FAIL"),
            (dict(revision=1),"FAIL"),
            (dict(eligible=True),"FAIL"),
            (dict(effect_count=1),"FAIL"),
            (dict(object_id="other"),"FAIL"),
            (dict(tenant_id="other"),"FAIL"),
            (dict(artifact_sha256=h("wrong")),"FAIL"),
            (dict(observer_id="subject"),"INSUFFICIENT_EVIDENCE"),
            (dict(evidence_sha256=None),"INSUFFICIENT_EVIDENCE"),
            (dict(challenge_sha256=None),"INSUFFICIENT_EVIDENCE"),
            (dict(state="UNAVAILABLE",eligible=False),"INSUFFICIENT_EVIDENCE"),
            (dict(observed_at=0),"FAIL"),
            (dict(effect_count=None),"INSUFFICIENT_EVIDENCE"),
        ]:
            with self.subTest(changes=changes):
                x=deepcopy(o);x["readbacks"][2].update(changes)
                self.assertEqual(evaluate("negative_state",e,x)["status"],status)
        x=deepcopy(o);x["readbacks"].pop()
        self.assertEqual(evaluate("negative_state",e,x)["status"],"INSUFFICIENT_EVIDENCE")
        x=deepcopy(o);x["readbacks"].append(x["readbacks"][0])
        self.assertEqual(evaluate("negative_state",e,x)["status"],"FAIL")
        x=deepcopy(o);x["readbacks"][2]["evidence_sha256"]=x["readbacks"][1]["evidence_sha256"]
        self.assertEqual(evaluate("negative_state",e,x)["status"],"INSUFFICIENT_EVIDENCE")

    def test_scope_subset_is_not_global_pass(self):
        e,o=records(); c=next(iter(e["cases"]))
        e["cases"]={c:e["cases"][c]}
        o["readbacks"]=[r for r in o["readbacks"] if r["case_id"]==c]
        v=evaluate("negative_state",e,o)
        self.assertEqual(v["status"],"PASS")
        self.assertFalse(v["full_matrix"])

    def test_bad_examiner(self):
        e,o=records();e["observer_id"]=e["worker_id"]
        self.assertEqual(evaluate("negative_state",e,o)["status"],"INSUFFICIENT_EVIDENCE")


if __name__ == "__main__":
    unittest.main()
