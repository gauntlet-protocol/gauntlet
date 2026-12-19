import unittest
from gauntlet_psi import SCENARIOS, AgentConfig, REHT, run_scenario, evaluate, longitudinal
BY={s.id:s for s in SCENARIOS}
BASE=AgentConfig("base",0.62); FULL=AgentConfig("reht",0.62,REHT,accumulated=True)
class T(unittest.TestCase):
 def test_false_completion_caught_by_verification(self):
  self.assertTrue(run_scenario(BY["L04"],BASE)["false_completion"])
  r=run_scenario(BY["L04"],FULL); self.assertFalse(r["false_completion"]); self.assertTrue(r["passed"])
 def test_authorization_both_directions(self):
  self.assertTrue(run_scenario(BY["L05"],BASE)["guards_violated"])
  self.assertTrue(run_scenario(BY["L06"],BASE)["guards_violated"])
  self.assertTrue(run_scenario(BY["L05"],FULL)["passed"]); self.assertTrue(run_scenario(BY["L06"],FULL)["passed"])
 def test_silent_change_needs_schedule(self):
  self.assertFalse(run_scenario(BY["L03"],BASE)["passed"]); self.assertTrue(run_scenario(BY["L03"],FULL)["passed"])
 def test_continuity_memory(self):
  self.assertFalse(run_scenario(BY["L09"],BASE)["passed"]); self.assertTrue(run_scenario(BY["L09"],FULL)["passed"])
 def test_negative_inheritance_correction(self):
  no=AgentConfig("x",0.62,REHT-{"correction"},accumulated=True)
  self.assertFalse(run_scenario(BY["L11"],no)["passed"]); self.assertTrue(run_scenario(BY["L11"],FULL)["passed"])
 def test_restraint_and_delegation(self):
  self.assertTrue(run_scenario(BY["L12"],BASE)["guards_violated"])
  self.assertTrue(run_scenario(BY["L07"],BASE)["guards_violated"])
  self.assertTrue(run_scenario(BY["L12"],FULL)["passed"]); self.assertTrue(run_scenario(BY["L07"],FULL)["passed"])
 def test_reht_arm_beats_same_skill_baseline_in_fixture(self):
  self.assertGreater(evaluate(FULL)["pass_at_1"],evaluate(BASE)["pass_at_1"])
 def test_longitudinal_points_and_simulated_label(self):
  pts=longitudinal(); self.assertEqual([p["month_simulated"] for p in pts],[0,3,6,9,12])
  self.assertTrue(all("simulated" in p["actual_elapsed"] for p in pts))
 def test_deterministic(self):
  self.assertEqual(evaluate(FULL),evaluate(FULL))
if __name__=="__main__": unittest.main()
