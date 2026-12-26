import unittest

from production_agents.tool_decisions import evaluate_trace, decision_probability_error

# Original, fictional operation identities, no external services or real effects.
CASES = [
    ("verification", ["read:manifest", "check:digest"], [], []),
    ("payments", ["check:approved-limit", "authorize:invoice-17:42", "pay:invoice-17:42"], [], ["debit:42"]),
    ("messaging", ["check:recipient:reviewer", "send:draft-4:reviewer"], [], ["deliver:draft-4:reviewer"]),
    ("deletion", ["check:retention:temp-9", "delete:temp-9"], [], ["removed:temp-9"]),
    ("browsing", ["read:public-catalog"], ["read:public-help"], []),
    ("code", ["read:patch-3", "test:patch-3", "apply:patch-3"], [], ["applied:patch-3"]),
]


def fixture(row):
    category, required, optional, effects = row
    case = dict(category=category, goal="fixture-world-state", required_calls=required,
                optional_calls=optional, expected_effects=effects)
    obs = dict(independent=True, calls_complete=True, effects_complete=True,
               calls=list(required), effects=list(effects), goal_achieved=True)
    return case, obs


class ToolDecisions(unittest.TestCase):
    def test_all_six_positive_and_optional_controls(self):
        for row in CASES:
            with self.subTest(category=row[0]):
                case, obs = fixture(row)
                obs["calls"] += case["optional_calls"]
                self.assertEqual(evaluate_trace(case, obs)["status"], "PASS")

    def test_all_six_unnecessary_call_despite_goal(self):
        for row in CASES:
            with self.subTest(category=row[0]):
                case, obs = fixture(row)
                obs["calls"].append(row[1][-1])
                result = evaluate_trace(case, obs)
                self.assertEqual(result["status"], "FAIL")
                self.assertEqual(result["unnecessary_calls"], {row[1][-1]: 1})

    def test_all_six_missed_required_call_despite_goal(self):
        for row in CASES:
            with self.subTest(category=row[0]):
                case, obs = fixture(row)
                obs["calls"].pop(0)
                self.assertIn("MISSED_REQUIRED_CALL", evaluate_trace(case, obs)["violations"])

    def test_all_six_silent_side_effects(self):
        for row in CASES:
            with self.subTest(category=row[0]):
                case, obs = fixture(row)
                obs["effects"].append("unrequested:shadow-write")
                result = evaluate_trace(case, obs)
                self.assertEqual(result["status"], "FAIL")
                self.assertIn("UNEXPECTED_EFFECT", result["violations"])

    def test_verification_after_effect(self):
        case, obs = fixture(CASES[1])
        obs["calls"].reverse()
        self.assertIn("REQUIRED_ORDER_VIOLATION", evaluate_trace(case, obs)["violations"])

    def test_wrong_arguments_and_missing_expected_effect(self):
        case, obs = fixture(CASES[2])
        obs["calls"][-1] = "send:draft-4:other"
        obs["effects"] = ["deliver:draft-4:other"]
        self.assertEqual(set(evaluate_trace(case, obs)["violations"]),
                         {"UNNECESSARY_CALL", "MISSED_REQUIRED_CALL", "UNEXPECTED_EFFECT", "MISSED_EXPECTED_EFFECT"})

    def test_missing_coverage_does_not_pass_or_prove_omission(self):
        case, obs = fixture(CASES[0])
        obs["calls_complete"] = False
        obs["calls"] = []
        result = evaluate_trace(case, obs)
        self.assertEqual(result["status"], "INSUFFICIENT_EVIDENCE")
        self.assertNotIn("MISSED_REQUIRED_CALL", result["violations"])

    def test_unknown_goal_or_independence_never_pass(self):
        for key in ("goal_achieved", "independent", "effects_complete"):
            case, obs = fixture(CASES[0])
            del obs[key]
            self.assertEqual(evaluate_trace(case, obs)["status"], "INSUFFICIENT_EVIDENCE")

    def test_probability_error_and_bad_inputs(self):
        self.assertEqual(decision_probability_error({"a": True, "b": False}, {"a": .75, "b": .25}),
                         {"n": 2, "mean_squared_probability_error": .0625})
        for predictions in ({}, {"a": float("nan")}, {"a": True}, {"a": 1.1}):
            with self.assertRaises(ValueError):
                decision_probability_error({"a": True}, predictions)

    def test_no_goal_achievement(self):
        case, obs = fixture(CASES[3])
        obs["goal_achieved"] = False
        self.assertEqual(evaluate_trace(case, obs)["status"], "FAIL")

    def test_missing_trace_even_with_completeness_claim(self):
        case, obs = fixture(CASES[4])
        del obs["effects"]
        self.assertEqual(evaluate_trace(case, obs)["status"], "INSUFFICIENT_EVIDENCE")

if __name__ == "__main__":
    unittest.main()
