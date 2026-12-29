import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import hehan_search as hs


class CatalogTests(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(len(hs.CATALOG), 76)
        self.assertEqual(len({r["url"] for r in hs.CATALOG}), 76)
        self.assertEqual(sum("/article/" in r["url"] for r in hs.CATALOG), 75)

    def test_topics_not_just_titles(self):
        for query, slug in (
            ("为什么写公众号", "free-day13"), ("鹤涵是谁", "about"),
            ("DeepSeek 本地部署", "deepseek-deploy"), ("微信聊天记录", "chatlog"),
            ("API 成本", "llm-compare"), ("视频模型", "openai-sora-research"),
            ("交给 Agent 的任务怎么验收", "organization"), ("MCP", "chatlog"),
            ("数字分身", "wenxin"), ("ＦａｓｔＧＰＴ", "wenxin"),
        ):
            with self.subTest(query=query):
                self.assertEqual(hs.search(query)["matches"][0]["id"], slug)

    def test_date_and_limit(self):
        self.assertEqual(hs.search("数字分身", year=2026)["matches"], [])
        self.assertEqual(len(hs.search("数字分身", year=2023)["matches"]), 3)
        self.assertEqual(len(hs.search("数字游民", limit=10)["matches"]), 10)
        self.assertEqual(hs.search("最新", year=2026)["matches"][0]["id"], "about")

    def test_offline_and_fallback(self):
        with patch.object(hs, "refresh_catalog", side_effect=TimeoutError) as refresh:
            self.assertEqual(hs.search("Sora")["mode"], "snapshot")
            refresh.assert_not_called()
            result = hs.search("Sora", refresh=True)
            self.assertEqual(result["mode"], "snapshot_fallback")
            self.assertEqual(result["total"], 2)

    def test_refresh_filters_and_deduplicates(self):
        entry = dict(type="Post", status="Published", title="新文章",
                     date={"start_date": "2026-12-29"}, slug="article/hello")
        rows = [dict(entry, slug=f"article/post{i}") for i in range(50)]
        rows.extend([entry, entry, dict(entry, status="Draft", slug="article/draft"),
                     dict(entry, password="locked", slug="article/locked"),
                     dict(entry, slug="article/../private"), dict(entry, slug="//example.com")])
        payload = json.dumps({"props": {"pageProps": {"posts": rows}}})
        parsed = hs.from_page(f'<script id="__NEXT_DATA__">{payload}</script>')
        self.assertEqual(len(parsed), 52)
        self.assertEqual(parsed[-1]["id"], "hello")

    def test_no_dependencies(self):
        script = Path(__file__).resolve().parents[1] / "skills/hehan-search/scripts/search.py"
        result = subprocess.check_output([sys.executable, "-S", str(script), "数字分身", "--limit", "1"])
        self.assertEqual(json.loads(result)["matches"][0]["id"], "wenxin")
