import asyncio
import json
from pathlib import Path
import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import ValidationError

from hehan_mcp.core import SOURCES, Task, review, search
from hehan_mcp.demo import BRIEF, GOOD, NEW_LINK, OLD_LINK, SWAPPED, run_demo
from hehan_mcp.links import check_links


class IndexTests(unittest.TestCase):
    def test_title_queries(self):
        for source in SOURCES:
            with self.subTest(source=source.id):
                self.assertEqual(search(source.title).matches[0].id, source.id)

    def test_lookup(self):
        for query, expected in (
            ("鹤涵是谁？", "about"), ("OneAPI", "wenxin"),
            ("知识库怎么切分", "llm-cvp"), ("交给 Agent", "organization"),
            ("ＥＲＮＩＥ-Bot", "wenxin"), ("谁是鹤涵", "about"),
        ):
            self.assertEqual(search(query).matches[0].id, expected)

    def test_no_match(self):
        for query in ("鹤涵的客户名单", "storage", "如何种玉米"):
            self.assertEqual(search(query).matches, [])

    def test_limit_and_empty(self):
        self.assertEqual(len(search("数字分身 超级组织", 1).matches), 1)
        for query, limit in (("...", 2), ("数字分身", 11), ("数字分身", 0)):
            with self.assertRaises(ValueError):
                search(query, limit)

    def test_unique(self):
        for key in ("id", "url", "title"):
            self.assertEqual(len({getattr(s, key) for s in SOURCES}), len(SOURCES))


class ReviewTests(unittest.TestCase):
    def test_gaps(self):
        report = review(Task(goal="写篇文章", effect="draft"))
        self.assertEqual(report.decision, "clarify")
        self.assertEqual([x.field for x in report.missing],
                         ["inputs", "deliverable", "acceptance", "owner", "stop_when"])

    def test_placeholder_and_omitted_effect(self):
        report = review(Task(**{**BRIEF, "effect": "unknown", "owner": " 待定 "}))
        self.assertEqual(report.decision, "clarify")
        self.assertEqual([x.field for x in report.missing], ["owner", "effect"])

    def test_draft_only(self):
        self.assertEqual(review(Task(**BRIEF)).decision, "draft_only")

    def test_cannot_approve(self):
        for effect in ("publish", "change_data"):
            self.assertEqual(review(Task(**{**BRIEF, "effect": effect})).decision, "human_review")
        self.assertTrue(review(Task(goal="发布", effect="publish")).missing)

    def test_invalid(self):
        for unexpected in ({"goal": " "}, {"goal": "x", "approve": True}, {"goal": "x", "effect": "auto"}):
            with self.assertRaises(ValidationError):
                Task(**unexpected)


class LinkTests(unittest.TestCase):
    def test_swap(self):
        res = check_links(SWAPPED)
        self.assertEqual(res.status, "needs_review")
        self.assertEqual([x.line for x in res.findings], [1, 2])
        self.assertEqual([x.kind for x in res.findings], ["wrong_target"] * 2)
        self.assertEqual(res.findings[0].expected_url, "https://hehanwang.com/article/wenxin")

    def test_good(self):
        res = check_links(GOOD.replace("wenxin)", "wenxin/?from=post#title)"))
        self.assertEqual(res.status, "consistent")
        self.assertEqual(res.matched_ids, ["wenxin", "organization"])

    def test_ignores_code_images_and_unrelated_links(self):
        md = f"`{OLD_LINK}`\n![a](https://hehanwang.com/image)\n~~~md\n{NEW_LINK}\n~~~\n[site](https://example.org)"
        self.assertEqual(check_links(md).status, "no_match")

    def test_unverified_is_not_success(self):
        self.assertEqual(check_links("[另见](https://hehanwang.com/about)").findings[0].kind, "unverified_label")
        self.assertEqual(check_links("[待补](https://hehanwang.com/new)").findings[0].kind, "unindexed_url")
        self.assertEqual(check_links("没有链接").status, "no_match")

    def test_no_echo_or_remote_access(self):
        md = OLD_LINK.replace("hehanwang.com", "hehanwang.com.example.org").replace("wenxin)", "wenxin?key=not-for-output)")
        res = check_links(md)
        self.assertEqual(res.status, "needs_review")
        self.assertNotIn("not-for-output", res.model_dump_json())


class WireTests(unittest.TestCase):
    def test_demo_replay(self):
        saved = Path(__file__).resolve().parents[1] / "examples/run.json"
        trace = asyncio.run(run_demo())
        self.assertEqual(trace, json.loads(saved.read_text("utf-8")))
        self.assertEqual(len(trace["calls"]), 13)
        self.assertNotIn("keywords", trace["calls"][0]["result"]["matches"][0])

    def test_invalid_call_then_valid_call(self):
        asyncio.run(self._wire())

    async def _wire(self):
        params = StdioServerParameters(command=sys.executable, args=["-m", "hehan_mcp.server"])
        async with asyncio.timeout(30):
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    self.assertEqual({tool.name for tool in tools}, {
                        "search_hehan_articles", "read_hehan_article", "plan_api_presales",
                        "calculate_api_cost", "summarize_benchmark", "design_agent_task"})
                    for tool in tools:
                        self.assertTrue(tool.annotations.readOnlyHint)
                        self.assertEqual(tool.annotations.openWorldHint,
                                         tool.name in {"search_hehan_articles", "read_hehan_article"})
                        self.assertIsNotNone(tool.outputSchema)
                    failed = await session.call_tool("search_hehan_articles", {"query": "数字分身", "limit": 0})
                    self.assertTrue(failed.isError)
                    ok = await session.call_tool("search_hehan_articles", {"query": "数字分身", "limit": 1})
                    self.assertFalse(ok.isError)
                    self.assertEqual(ok.structuredContent["matches"][0]["id"], "wenxin")


if __name__ == "__main__":
    unittest.main()
