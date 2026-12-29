import json
from pathlib import Path
import subprocess
import sys
import unittest

from hehan_cost.cost import calculate_cost


SKILL = Path(__file__).resolve().parents[1] / "skills/hehan-api-cost"


class CostTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "currency": "USD", "daily_requests": 200, "days": 31,
            "input_tokens": 1000, "output_tokens": 250,
            "models": [{"name": "example", "input_per_million": 2, "output_per_million": 4}],
        }

    def test_direct_requests(self):
        result = calculate_cost(self.data)
        self.assertEqual(result["monthly_input_tokens"], 6_200_000)
        self.assertEqual(result["monthly_output_tokens"], 1_550_000)
        self.assertNotIn("routing", result)
        row = result["models"][0]
        self.assertNotIn("cost_per_active_user_day", row)
        self.assertEqual(row["monthly_cost"], 18.6)
        self.assertEqual(row["cost_per_request"], 0.003)
        self.assertEqual(row["monthly_cache_savings"], 0)

    def test_read_write_are_exclusive(self):
        self.data["models"][0].update(
            cache_hit_rate=0.5, cached_input_per_million=0.2,
            cache_write_rate=0.25, cache_write_per_million=6,
        )
        result = calculate_cost(self.data)["models"][0]
        self.assertEqual(result["monthly_breakdown"], {
            "uncached_input": 3.1, "cache_read": 0.62, "cache_write": 9.3, "output": 6.2,
        })
        self.assertEqual(result["monthly_cache_savings"], -0.62)

    def test_standalone_example(self):
        raw = subprocess.check_output([sys.executable, "-S", "scripts/cost.py", "examples/scenario.json"], cwd=SKILL)
        result = json.loads(raw)
        self.assertEqual(result["monthly_requests"], 300_000)
        self.assertEqual([m["monthly_cost"] for m in result["models"]], [936, 1890])
        self.assertEqual(result["models"][0]["monthly_cache_savings"], 324)
        self.assertEqual(result["routing"]["monthly_cost"], 1126.8)
        self.assertEqual(result["routing"]["cost_per_active_user_day"], 0.03756)

    def test_no_unpriced_cache_or_invalid_shares(self):
        for patch in ({"cache_hit_rate": 0.1}, {"cache_write_rate": 0.5},
                      {"cache_hit_rate": 0.8, "cache_write_rate": 0.4},
                      {"traffic_share": 0.7}, {"input_per_million": -1},
                      {"output_per_million": float("inf")}, {"cache_hit_rate": 50},
                      {"cache_hit_ratio": 0.1}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                calculate_cost({**self.data, "models": [{**self.data["models"][0], **patch}]})

    def test_invalid_workload(self):
        for patch in ({"models": []}, {"currency": "元"}, {"models": self.data["models"] * 2},
                      {"days": 0}, {"days": True}, {"dau": 12}, {"input_tokens": float("nan")},
                      {"daily_requests": 0}, {"output_tokens": "200K"}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                calculate_cost({**self.data, **patch})
