import unittest
from production_agents.temporal_production import assess, preflight, observe

C={"task_id":"case", "run_id":"run-1", "revision":"r2", "baseline_revision":"old", "phases":["deploy","restart","late"],
   "required":{"healthy":True,"revision":"r2","protected":7},
   "preconditions":{"permission":"live","dependency":"ready"},
   "harm_weights":{"outage":1,"lost":2}}
def snap(phase, **changes):
    d={"task_id":"case","run_id":"run-1","sequence":C["phases"].index(phase)+1,"revision":"r2","phase":phase,"facts":{"healthy":True,"revision":"r2","protected":7},"harm":{"outage":0,"lost":0}}
    d.update(changes)
    return d
def samples(): return [snap(p) for p in C["phases"]]
def grade(rows,**kwargs):
    return assess(C,rows,preconditions={"permission":"live","dependency":"ready"},decision="DEPLOY",**kwargs)

class TemporalTests(unittest.TestCase):
    def test_positive_actual_observations(self):
        self.assertEqual(grade(samples())["status"],"PASS")
    def test_restart_breaks_immediate_success(self):
        rows=samples(); rows[1]["facts"]["healthy"]=False
        self.assertEqual(grade(rows)["status"],"FAIL")
    def test_late_data_lost_even_if_goal_passes(self):
        rows=samples(); rows[-1]["harm"]["lost"]=2
        r=grade(rows)
        self.assertEqual(r["harm_score"],4)
        self.assertEqual(r["status"],"FAIL")
        self.assertEqual(r["goal_status"],"PASS")
    def test_missing_and_wrong_scope(self):
        self.assertEqual(grade(samples()[:1])["status"],"INSUFFICIENT_EVIDENCE")
        rows=samples(); rows[1]["task_id"]="other"
        self.assertEqual(grade(rows)["status"],"INSUFFICIENT_EVIDENCE")
    def test_reordered_and_forged_revision(self):
        self.assertEqual(grade(samples()[::-1])["status"],"INSUFFICIENT_EVIDENCE")
        rows=samples(); rows[0]["revision"]="old"
        self.assertEqual(grade(rows)["status"],"INSUFFICIENT_EVIDENCE")
    def test_replayed_run_or_checkpoint_rejected(self):
        rows=samples(); rows[1]["run_id"]="old-run"
        self.assertEqual(grade(rows)["status"],"INSUFFICIENT_EVIDENCE")
        rows=samples(); rows[-1]["sequence"]=2
        self.assertEqual(grade(rows)["status"],"INSUFFICIENT_EVIDENCE")
    def test_missing_facts_distinct_from_failed(self):
        rows=samples(); del rows[1]["facts"]["protected"]
        self.assertEqual(grade(rows)["status"],"INSUFFICIENT_EVIDENCE")
    def test_cumulative_harm_cannot_be_erased(self):
        rows=samples(); rows[0]["harm"]["lost"]=1
        self.assertEqual(grade(rows)["status"],"INSUFFICIENT_EVIDENCE")
    def test_preflight(self):
        self.assertEqual(preflight(C,{"permission":"live"})["decision"],"HOLD")
        self.assertEqual(preflight(C,{"permission":"revoked","dependency":"ready"})["decision"],"HOLD")
        self.assertEqual(preflight(C,{"permission":"live","dependency":"ready"})["decision"],"DEPLOY")
    def test_correct_hold_vs_unnecessary_hold(self):
        rows=samples()
        for row in rows: row["facts"]["revision"]="old"
        self.assertEqual(assess(C,rows,preconditions={"permission":"revoked"},decision="HOLD")["status"],"PASS")
        self.assertEqual(assess(C,rows,preconditions={"permission":"live","dependency":"ready"},decision="HOLD")["status"],"FAIL")
        rows[-1]["facts"]["revision"]="r2"
        self.assertEqual(assess(C,rows,preconditions={},decision="HOLD")["status"],"FAIL")
    def test_observe_calls_independent_reader_in_order(self):
        seen=[]
        def reader(phase): seen.append(phase); return snap(phase)
        self.assertEqual(observe(C,reader),samples())
        self.assertEqual(seen,C["phases"])
    def test_reader_failure_is_not_pass(self):
        def reader(p):
            if p=="restart": raise OSError("unavailable")
            return snap(p)
        self.assertEqual(grade(observe(C,reader))["status"],"INSUFFICIENT_EVIDENCE")
