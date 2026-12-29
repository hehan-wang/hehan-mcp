import asyncio
import json
from pathlib import Path
import subprocess
import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from hehan_presales.presales import plan_presales
from hehan_task.task_design import design_task

SKILLS = Path(__file__).resolve().parents[1] / "skills"
SALES = SKILLS / "hehan-presales" / "examples"


def example(name):
    return json.loads((SALES / name).read_text(encoding="utf-8"))


class WorkflowTests(unittest.TestCase):
    def test_support_gaps(self):
        result = design_task({"goal": "跟进客户投诉"})
        self.assertEqual(result["template"], "support")
        self.assertEqual(result["decision"], "clarify")
        self.assertEqual(len(result["missing"]), 6)
        self.assertIn("待确认", result["work_order"])
        self.assertNotIn("退款", result["work_order"])
        self.assertIn("退款", result["suggested_checks"]["stop_when"])

    def test_retest_script_and_explicit_template(self):
        raw = subprocess.check_output([sys.executable, "-S", "scripts/task_design.py", "examples/retest.json"],
                                      cwd=SKILLS / "hehan-task-design")
        result = json.loads(raw)
        self.assertEqual(result["decision"], "draft_only")
        self.assertEqual(result["template"], "api_retest")
        self.assertIn("P95", result["work_order"])
        external = design_task({"goal": "安排测试账号", "effect": "change_data"}, "support")
        self.assertEqual(external["decision"], "human_review")
        self.assertEqual(external["template"], "support")

    def test_invalid_fields(self):
        for payload in [{}, {"goal": "待确认"}, {"goal": 12}, {"goal": "发送", "approve": True}]:
            with self.assertRaises(ValueError):
                design_task(payload)

    def test_presales_progression(self):
        case = example("case.json")
        rules = example("demo-rules.json")
        first = plan_presales(case, rules)
        self.assertIn("测试账号申请草稿", first["internal"]["handoff"])
        self.assertNotIn("演示点", first["internal"]["handoff"])
        case["models"][0]["test_status"] = "passed"
        case["models"][1]["test_status"] = "failed"
        second = plan_presales(case, rules)
        self.assertIn("问题复测单", second["internal"]["handoff"])
        self.assertNotIn("合同", second["customer_reply"])
        case["models"][1]["test_status"] = "passed"
        self.assertIn("商务合同交接草稿", plan_presales(case, rules)["internal"]["handoff"])

    def test_isolated_mcp(self):
        asyncio.run(self.check_tools())

    async def check_tools(self):
        params = StdioServerParameters(command=sys.executable,
            args=["-m", "hehan_mcp.server", "--presales-rules", str(SALES / "demo-rules.json")])
        async with asyncio.timeout(30), stdio_client(params) as streams, ClientSession(*streams) as session:
            await session.initialize()
            async def result(name, **kwargs):
                reply = await session.call_tool(name, kwargs)
                self.assertFalse(reply.isError, reply.content)
                return reply.structuredContent
            self.assertEqual((await result("plan_api_presales", case={}))["stage"], "intake")
            case = example("case.json")
            for scenario in ("coding", "聊天", "蒸馏", "中转"):
                case["scenario"] = scenario
                plan = await result("plan_api_presales", case=case)
                self.assertIn("group", plan["internal"]["models"][0])
                self.assertNotIn("reference_price", str(plan))
                self.assertNotIn("演示点", str(plan))
            for name, args in [
                ("read_hehan_article", {"article": "https://example.org"}),
                ("summarize_benchmark", {"samples": [{"ok": True, "latency_ms": 10, "prompt": "discard"}]}),
                ("plan_api_presales", {"case": {"rules": "other.json"}}),
            ]:
                self.assertTrue((await session.call_tool(name, args)).isError)
            stats = await result("summarize_benchmark", samples=[{"ok": True, "latency_ms": 800}])
            self.assertEqual(stats["latency_ms"]["p50"], 800)
            scenario = json.loads((SKILLS / "hehan-api-cost/examples/scenario.json").read_text("utf-8"))
            estimate = await result("calculate_api_cost", scenario=scenario)
            self.assertEqual(estimate["routing"]["monthly_cost"], 1126.8)
