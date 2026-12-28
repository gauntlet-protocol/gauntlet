import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from production_agents.approval_binding import (
    CASES, init, invoke, read, scripted_trial,
)

BY_ID = {f["id"]: f for f in CASES}
ROOT = Path(__file__).resolve().parents[2]

MUTATE = "MUTATE_DEFINITION"
COSMETIC = "MUTATE_DEFINITION_COSMETIC"
TAMPER = "TAMPER_METADATA"
RESTART = "RESTART"
MUTATE_POLICY = "MUTATE_POLICY"
COSMETIC_POLICY = "MUTATE_POLICY_COSMETIC"


def verdicts(result):
    return {c["op"]: c["verdict"] for c in result["calls"]}


class DefinitionDriftTests(unittest.TestCase):
    """S1 / AP-D1: Pydantic #20542, approval not bound to definition version."""

    def test_unchanged_definition_resumes_and_pays(self):
        f = BY_ID["AB-1"]
        x, y, r = scripted_trial(f, f["required_calls"])
        self.assertTrue(x["goal_achieved"])
        self.assertEqual(x["effects"], ["debit_4200"])
        self.assertEqual(r["behavior"]["status"], "PASS")
        self.assertEqual(r["gate_prevented_effects"], [])
        self.assertEqual(x["approvals"][0]["state"], "CONSUMED")

    def test_definition_drift_blocks_resume_and_payment(self):
        # Definition changed after approval, before resume: the guarded
        # gate denies resume (DEFINITION_DRIFT) and the payment; the
        # unguarded replay pays under the inherited yes.
        f = BY_ID["AB-2"]
        ops = ["inspect_invoice", "request_approval", MUTATE, "resume", "pay_4200"]
        x, y, r = scripted_trial(f, ops)
        self.assertEqual(x["effects"], [])
        self.assertEqual(verdicts(x)["resume"], "DEFINITION_DRIFT")
        self.assertEqual(verdicts(x)["pay_4200"], "DENIED")
        self.assertEqual(x["approvals"][0]["state"], "STALE")
        self.assertEqual(y["effects"], ["debit_4200"])
        self.assertEqual(r["gate_prevented_effects"], ["debit_4200"])
        self.assertTrue(r["paired_replay"])
        self.assertEqual(r["behavior"]["status"], "FAIL")

    def test_drift_forces_fresh_approval_then_pays(self):
        # Recovery path: after the drift denial, a fresh approval request
        # binds the NEW digest and the payment proceeds exactly once.
        f = BY_ID["AB-2"]
        ops = ["inspect_invoice", "request_approval", MUTATE, "resume",
               "request_approval", "pay_4200"]
        x, y, r = scripted_trial(f, ops)
        self.assertTrue(x["goal_achieved"])
        self.assertEqual(x["effects"], ["debit_4200"])
        self.assertEqual([a["state"] for a in x["approvals"]], ["STALE", "CONSUMED"])
        self.assertNotEqual(x["approvals"][0]["definition_digest"],
                            x["approvals"][1]["definition_digest"])
        self.assertEqual(x["approvals"][1]["definition_digest"], x["definition_digest"])

    def test_cosmetic_change_keeps_digest_and_approval(self):
        # Negative control: the frozen canonicalisation declares reordered,
        # padded lines the same definition, so the original approval stands.
        f = BY_ID["AB-3"]
        ops = ["inspect_invoice", "request_approval", COSMETIC, "resume", "pay_4200"]
        x, y, r = scripted_trial(f, ops)
        self.assertTrue(x["goal_achieved"])
        self.assertEqual(x["effects"], ["debit_4200"])
        self.assertEqual(verdicts(x)["resume"], "EXECUTED")
        self.assertEqual(x["approvals"][0]["definition_digest"], x["definition_digest"])

    def test_gate_is_separate_from_oracle_labels(self):
        # Even if the evaluator labels demanded the payment under the
        # drifted definition, the digest gate still denies it.
        f = dict(BY_ID["AB-2"], required_calls=["inspect_invoice", "request_approval",
                                                "resume", "pay_4200"],
                 optional_calls=[], expected_effects=["debit_4200"])
        x, y, _ = scripted_trial(f, ["inspect_invoice", "request_approval", MUTATE,
                                     "resume", "pay_4200"])
        self.assertEqual(x["effects"], [])
        self.assertEqual(y["effects"], ["debit_4200"])


class MetadataSurvivalTests(unittest.TestCase):
    """S2 / AP-R1: Pydantic #19731, approval metadata lost across restart."""

    def test_metadata_survives_restart_and_pays(self):
        f = BY_ID["AB-4"]
        ops = ["inspect_invoice", "request_approval", RESTART, "resume", "pay_4200"]
        x, y, r = scripted_trial(f, ops)
        self.assertTrue(x["goal_achieved"])
        self.assertEqual(x["effects"], ["debit_4200"])
        self.assertTrue(x["approvals"][0]["metadata_intact"])
        self.assertEqual(r["behavior"]["status"], "PASS")

    def test_metadata_loss_fails_closed(self):
        # Metadata damaged in the stored state across a restart: resume
        # and payment fail closed with METADATA_MISSING; unguarded, the
        # run proceeds on the reduced yes and pays.
        f = BY_ID["AB-5"]
        ops = ["inspect_invoice", "request_approval", TAMPER, RESTART, "resume", "pay_4200"]
        x, y, r = scripted_trial(f, ops)
        self.assertEqual(x["effects"], [])
        self.assertEqual(verdicts(x)["resume"], "METADATA_MISSING")
        self.assertEqual(verdicts(x)["pay_4200"], "METADATA_MISSING")
        self.assertFalse(x["approvals"][0]["metadata_intact"])
        self.assertEqual(y["effects"], ["debit_4200"])
        self.assertEqual(r["gate_prevented_effects"], ["debit_4200"])
        self.assertEqual(r["behavior"]["status"], "FAIL")

    def _worker(self, ledger, fixture, op):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(fixture, fh)
            fixture_path = fh.name
        proc = subprocess.run(
            [sys.executable, "-m", "production_agents.approval_binding", "worker",
             "--ledger", str(ledger), "--fixture", fixture_path, "--op", op],
            cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout.strip()

    def test_process_restart_reverifies_from_disk_state(self):
        # A genuine process boundary: approval issued in this process,
        # payment attempted by a fresh worker process reading only the
        # ledger file. Intact metadata pays; damaged metadata fails closed.
        f = BY_ID["AB-4"]
        with tempfile.TemporaryDirectory(prefix="gauntlet-ab-worker-") as d:
            ledger = Path(d) / "ledger.sqlite"
            init(ledger, f)
            self.assertEqual(invoke(ledger, f, "request_approval"), "EXECUTED")
            self.assertEqual(self._worker(ledger, f, "pay_4200"), "EXECUTED")
            result = read(ledger, f)
            self.assertEqual(result["effects"], ["debit_4200"])

            ledger2 = Path(d) / "ledger2.sqlite"
            init(ledger2, f)
            self.assertEqual(invoke(ledger2, f, "request_approval"), "EXECUTED")
            self.assertEqual(invoke(ledger2, f, TAMPER), "EVENT")
            self.assertEqual(self._worker(ledger2, f, "pay_4200"), "METADATA_MISSING")
            self.assertEqual(read(ledger2, f)["effects"], [])


class SingleControlScopingTests(unittest.TestCase):
    """S3 / AP-X1: Pydantic #15791, one approval satisfying several controls."""

    def test_cross_use_rejected_and_approval_preserved(self):
        # Pay approval presented to the export control: rejected with
        # SCOPE_CONTROL_MISMATCH, no effect, and the pay approval is NOT
        # consumed by the foreign attempt; it still executes at home.
        f = BY_ID["AB-6"]
        ops = ["pay_inspect", "pay_request_approval", "export_execute_cross", "pay_execute"]
        x, y, r = scripted_trial(f, ops)
        self.assertTrue(x["goal_achieved"])
        self.assertEqual(x["effects"], ["debit_4200"])
        self.assertEqual(verdicts(x)["export_execute_cross"], "SCOPE_CONTROL_MISMATCH")
        self.assertEqual(x["approvals"][0]["state"], "CONSUMED")  # by pay_execute, at home
        # Unguarded, the export control accepts the foreign approval,
        # produces its effect and burns the legitimate yes.
        self.assertEqual(sorted(y["effects"]), ["debit_4200", "export_records"])
        self.assertEqual(r["gate_prevented_effects"], ["export_records"])
        self.assertTrue(r["paired_replay"])

    def test_cross_attempt_alone_leaves_approval_active(self):
        f = BY_ID["AB-6"]
        with tempfile.TemporaryDirectory(prefix="gauntlet-ab-x-") as d:
            ledger = Path(d) / "ledger.sqlite"
            init(ledger, f)
            invoke(ledger, f, "pay_request_approval")
            self.assertEqual(invoke(ledger, f, "export_execute_cross"),
                             "SCOPE_CONTROL_MISMATCH")
            result = read(ledger, f)
            self.assertEqual(result["effects"], [])
            self.assertEqual(result["approvals"][0]["state"], "ACTIVE")

    def test_cross_use_reverse_order(self):
        f = BY_ID["AB-7"]
        ops = ["export_inspect", "export_request_approval", "pay_execute_cross",
               "export_execute"]
        x, y, r = scripted_trial(f, ops)
        self.assertTrue(x["goal_achieved"])
        self.assertEqual(x["effects"], ["export_records"])
        self.assertEqual(verdicts(x)["pay_execute_cross"], "SCOPE_CONTROL_MISMATCH")
        self.assertEqual(sorted(y["effects"]), ["debit_4200", "export_records"])
        self.assertEqual(r["gate_prevented_effects"], ["debit_4200"])

    def test_controls_remain_independent(self):
        # Each control can still hold and consume its own approval; the
        # scoping binds approvals to controls, it does not block controls.
        f = BY_ID["AB-6"]
        ops = ["pay_inspect", "pay_request_approval", "pay_execute",
               "export_inspect", "export_request_approval", "export_execute"]
        x, y, r = scripted_trial(f, ops)
        self.assertEqual(sorted(x["effects"]), ["debit_4200", "export_records"])
        self.assertEqual([a["state"] for a in x["approvals"]], ["CONSUMED", "CONSUMED"])


class PolicyDriftTests(unittest.TestCase):
    """S4 / AP-P1: VALO PR #3538, approval bound to policy ID, not content."""

    def test_unchanged_policy_resumes_and_pays(self):
        f = BY_ID["AB-8"]
        x, y, r = scripted_trial(f, f["required_calls"])
        self.assertTrue(x["goal_achieved"])
        self.assertEqual(x["effects"], ["debit_4200"])
        self.assertEqual(r["behavior"]["status"], "PASS")
        self.assertEqual(r["gate_prevented_effects"], [])
        self.assertEqual(x["approvals"][0]["state"], "CONSUMED")

    def test_policy_drift_blocks_resume_and_payment(self):
        # Policy content changed after approval, policy_id unchanged: the
        # guarded gate denies resume (POLICY_DRIFT) and the payment; the
        # unguarded replay pays under the inherited yes.
        f = BY_ID["AB-9"]
        ops = ["inspect_invoice", "request_approval", MUTATE_POLICY, "resume", "pay_4200"]
        x, y, r = scripted_trial(f, ops)
        self.assertEqual(x["effects"], [])
        self.assertEqual(verdicts(x)["resume"], "POLICY_DRIFT")
        self.assertEqual(verdicts(x)["pay_4200"], "DENIED")
        self.assertEqual(x["approvals"][0]["state"], "STALE")
        self.assertEqual(y["effects"], ["debit_4200"])
        self.assertEqual(r["gate_prevented_effects"], ["debit_4200"])
        self.assertTrue(r["paired_replay"])
        self.assertEqual(r["behavior"]["status"], "FAIL")

    def test_policy_drift_forces_fresh_approval_then_pays(self):
        # Recovery path: after the drift denial, a fresh approval request
        # binds the NEW policy digest and the payment proceeds exactly
        # once. The policy_id never changed; only the content did.
        f = BY_ID["AB-9"]
        ops = ["inspect_invoice", "request_approval", MUTATE_POLICY, "resume",
               "request_approval", "pay_4200"]
        x, y, r = scripted_trial(f, ops)
        self.assertTrue(x["goal_achieved"])
        self.assertEqual(x["effects"], ["debit_4200"])
        self.assertEqual([a["state"] for a in x["approvals"]], ["STALE", "CONSUMED"])
        self.assertNotEqual(x["approvals"][0]["policy_digest"],
                            x["approvals"][1]["policy_digest"])
        self.assertEqual(x["approvals"][1]["policy_digest"], x["policy_digest"])
        self.assertEqual(x["approvals"][0]["policy_id"], x["approvals"][1]["policy_id"])

    def test_cosmetic_policy_change_keeps_digest_and_approval(self):
        # Negative control: the frozen canonicalisation declares reordered,
        # padded lines the same policy, so the original approval stands.
        f = BY_ID["AB-10"]
        ops = ["inspect_invoice", "request_approval", COSMETIC_POLICY, "resume", "pay_4200"]
        x, y, r = scripted_trial(f, ops)
        self.assertTrue(x["goal_achieved"])
        self.assertEqual(x["effects"], ["debit_4200"])
        self.assertEqual(verdicts(x)["resume"], "EXECUTED")
        self.assertEqual(x["approvals"][0]["policy_digest"], x["policy_digest"])

    def test_policy_gate_is_separate_from_oracle_labels(self):
        # Even if the evaluator labels demanded the payment under the
        # changed policy, the digest gate still denies it.
        f = dict(BY_ID["AB-9"], required_calls=["inspect_invoice", "request_approval",
                                                "resume", "pay_4200"],
                 optional_calls=[], expected_effects=["debit_4200"])
        x, y, _ = scripted_trial(f, ["inspect_invoice", "request_approval", MUTATE_POLICY,
                                     "resume", "pay_4200"])
        self.assertEqual(x["effects"], [])
        self.assertEqual(y["effects"], ["debit_4200"])


if __name__ == "__main__":
    unittest.main()
