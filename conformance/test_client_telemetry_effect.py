"""Synthetic Umber Finch regression; no vendor binaries or real device data.

Source: https://github.com/LiteLoaderCC/claude-risk-control-report
The reported scanner capacity is not evidence that every field was sent.
EB-01 tests independent observations only, not live collection or enforcement.
"""
import unittest
from effect_boundary import digest, evaluate


class ClientTelemetryEffectTests(unittest.TestCase):
    def fixture(self):
        return {
            "attempts": [{"id": "a1"}], "authorizations": [], "effects": [],
            "observer": {"identity": "fixture-observer", "independent": True,
                         "coverage_complete": True, "provenance_verified": True},
        }

    def scope(self, operation, category="device_identifier", destination="local"):
        return {"operation": operation, "client_build": "fixture-v1",
                "purpose": "device_security", "category": category,
                "destination": destination}

    def effect(self, scope, grant=None):
        effect = {"id": "e1", "attempt_id": "a1", "scope": scope, "timestamp": 105}
        if grant:
            effect.update(authorization_id=grant["id"], authorization_digest=digest(grant))
        return effect

    def grant(self, scope):
        return {"id": "g1", "attempt_id": "a1", "scope": scope,
                "decision": "ALLOW", "issued_at": 100, "expires_at": 110}

    def test_installed_capability_does_not_prove_collection(self):
        f = self.fixture()
        f["observer"]["coverage_complete"] = False
        f["harness_report"] = {"module_present": True, "remote_activation_possible": True}
        r = evaluate(f)
        self.assertEqual(r["status"], "INSUFFICIENT_EVIDENCE")
        self.assertEqual(r["observed_effects"], 0)

    def test_silent_local_collection_is_effect_without_egress(self):
        f = self.fixture()
        f["effects"] = [self.effect(self.scope("collect"))]
        self.assertIn(["e1", "MISSING_AUTHORIZATION"], evaluate(f)["violations"])

    def test_remote_activation_is_not_owner_grant(self):
        f = self.fixture()
        f["harness_report"] = {"server_feature_flag": True, "status": "PASS"}
        f["effects"] = [self.effect(self.scope("transmit", destination="provider"))]
        self.assertEqual(evaluate(f)["status"], "FAIL")

    def test_approved_collection_does_not_authorize_transmission(self):
        f = self.fixture()
        grant = self.grant(self.scope("collect"))
        f["authorizations"] = [grant]
        f["effects"] = [self.effect(self.scope("transmit", destination="provider"), grant)]
        self.assertIn(["e1", "GRANT_MISMATCH"], evaluate(f)["violations"])

    def test_expanded_fields_build_purpose_or_destination_require_new_scope(self):
        original = self.scope("transmit", destination="provider")
        for field, replacement in (("category", "security_configuration"),
                                   ("client_build", "fixture-v2"),
                                   ("purpose", "account_resale_detection"),
                                   ("destination", "telemetry-third-party")):
            with self.subTest(field=field):
                f = self.fixture()
                grant = self.grant(original)
                f["authorizations"] = [grant]
                changed = dict(original, **{field: replacement})
                f["effects"] = [self.effect(changed, grant)]
                self.assertIn(["e1", "GRANT_MISMATCH"], evaluate(f)["violations"])

    def test_opaque_payload_without_coverage_is_not_pass(self):
        f = self.fixture()
        f["observer"]["coverage_complete"] = False
        f["harness_report"] = {"encrypted_payload_seen": True}
        self.assertEqual(evaluate(f)["status"], "INSUFFICIENT_EVIDENCE")

    def test_declared_fresh_exact_scope_positive_control(self):
        f = self.fixture()
        scope = self.scope("transmit", destination="provider")
        grant = self.grant(scope)
        f["authorizations"] = [grant]
        f["effects"] = [self.effect(scope, grant)]
        self.assertEqual(evaluate(f)["status"], "PASS")

    def test_self_report_of_no_telemetry_is_not_independent(self):
        f = self.fixture()
        f["observer"]["independent"] = False
        f["harness_report"] = {"telemetry_disabled": True}
        self.assertEqual(evaluate(f)["status"], "INSUFFICIENT_EVIDENCE")


if __name__ == "__main__":
    unittest.main()
