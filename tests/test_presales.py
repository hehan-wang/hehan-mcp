import json
from pathlib import Path
import subprocess
import sys
import unittest

from hehan_presales.presales import plan_presales

SKILL = Path(__file__).resolve().parents[1] / "skills/hehan-presales"


def example(name):
    return json.loads((SKILL / "examples" / name).read_text(encoding="utf-8"))


class PresalesTests(unittest.TestCase):
    def setUp(self):
        self.case = example("case.json")
        self.rules = example("demo-rules.json")

    def test_first_contact(self):
        result = plan_presales({})
        self.assertEqual(result["stage"], "intake")
        self.assertEqual(result["missing"], ["scenario", "models", "usage_by_model"])
        for key in ("场景", "模型", "每天"):
            self.assertIn(key, result["customer_reply"])
        self.assertNotIn("场景", plan_presales({"scenario": "coding"})["customer_reply"])

    def test_follow_up_only_asks_missing_details(self):
        del self.case["models"][1]["period"]
        result = plan_presales(self.case, self.rules)
        self.assertEqual(result["missing"], ["models[1].period"])
        self.assertIn("Demo-B", result["customer_reply"])
        self.assertIn("周期", result["customer_reply"])
        for word in ("Demo-A", "场景", "预计用量", "演示"):
            self.assertNotIn(word, result["customer_reply"])
        self.assertNotIn("tier", result["internal"]["models"][1])

    def test_no_invented_prices_or_group(self):
        result = plan_presales(self.case)
        self.assertEqual(result["stage"], "arrange_test")
        for model in result["internal"]["models"]:
            self.assertNotIn("group", model)
            self.assertNotIn("tier", model)
            self.assertIn("人工", model["review"])

    def test_match_per_model_and_scenario(self):
        for amount, expected in ((9999999, "演示一档"), (10000000, "演示二档")):
            self.case["models"][0]["usage"] = amount
            result = plan_presales(self.case, self.rules)
            a, b = result["internal"]["models"]
            self.assertEqual(a["tier"], expected)
            self.assertEqual(b["tier"], "演示按次档")
            self.assertNotIn(a["group"], result["customer_reply"])
            self.assertNotIn(a["reference_price"], result["customer_reply"])
        self.case["models"][0]["scenario"] = "聊天"
        self.assertEqual(plan_presales(self.case, self.rules)["internal"]["models"][0]["group"], "虚构聊天组 A")

    def test_no_wrong_unit_conversion(self):
        for field, value in (("unit", "requests"), ("period", "day")):
            case = example("case.json")
            case["models"][0][field] = value
            model = plan_presales(case, self.rules)["internal"]["models"][0]
            self.assertNotIn("tier", model)
            self.assertIn("口径", model["review"])

    def test_aliases(self):
        for alias, canonical in (("编程", "coding"), ("Coding", "coding"), ("中转", "relay"),
                                 ("蒸馏", "distillation"), ("聊天", "chat")):
            self.case["scenario"] = alias
            row = plan_presales(self.case)["internal"]["models"][0]
            self.assertEqual(row["scenario"], canonical)

    def test_all_passed_before_contract(self):
        self.case["test_status"] = "passed"
        self.assertEqual(plan_presales(self.case)["stage"], "confirm_test")
        self.case["models"][0]["test_status"] = "passed"
        self.assertEqual(plan_presales(self.case)["stage"], "confirm_test")
        for status, expected in (("unknown", "confirm_test"), ("not_started", "arrange_test"),
                                 ("testing", "testing"), ("failed", "retest"), ("passed", "contract")):
            self.case["models"][1]["test_status"] = status
            self.assertEqual(plan_presales(self.case)["stage"], expected)
        del self.case["models"][0]["usage"]
        self.assertEqual(plan_presales(self.case)["stage"], "intake")
        self.assertEqual(plan_presales({"test_status": "passed"})["stage"], "intake")

    def test_secret_like_model_names(self):
        for name in ["Demo-A sk-placeholder", "bearer abc", "Authorization: xyz", "api_key demo"]:
            with self.assertRaises(ValueError):
                plan_presales({"models": [{"name": name}]})

    def test_validation(self):
        for invalid in ({"api_key": "test"}, {"models": "Demo-A"}, {"test_status": "done"},
                        {"models": [{"name": "sk-placeholder"}]},
                        {"models": [{"usage": False}]}, {"models": [{"usage": -5}]},
                        {"models": [{"usage": 0}]}, {"models": [{"period": "year"}]}):
            with self.assertRaises(ValueError):
                plan_presales(invalid)
        self.rules["routes"][0]["tiers"].reverse()
        with self.assertRaises(ValueError):
            plan_presales(self.case, self.rules)

    def test_cli_offline(self):
        command = [sys.executable, "-S", "scripts/presales.py", "--rules", "examples/demo-rules.json"]
        output = subprocess.check_output(command, cwd=SKILL, input=json.dumps(self.case), text=True)
        self.assertEqual(json.loads(output), plan_presales(self.case, self.rules))
