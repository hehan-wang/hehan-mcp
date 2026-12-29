import json
import unittest
from unittest.mock import patch

from hehan_read import reader
from hehan_search import CATALOG


def page(**updates):
    post = {"type": "Post", "status": "Published", "slug": "article/wenxin", "title": "文章",
            "date": {"start_date": "2023-10-14"}, **updates}
    meta = json.dumps({"props": {"pageProps": {"post": post}}})
    return ('<article>导航<main class="notion notion-page"><h2>标题</h2>'
            '<div>正文<b>加粗</b>&amp;符号</div><script>ignored</script>'
            '<svg>ignored</svg><button>复制</button><p>第二段</p></main>评论</article>'
            f'<script id="__NEXT_DATA__">{meta}</script>')


class ReaderTests(unittest.TestCase):
    def test_all_catalog_ids_and_links(self):
        for source in CATALOG:
            self.assertEqual(reader.ORIGIN + reader.article_path(source["id"]), source["url"])
            self.assertEqual(reader.ORIGIN + reader.article_path(source["url"]), source["url"])

    @patch.object(reader, "fetch", return_value=page())
    def test_pagination(self, fetch):
        first = reader.read_article("wenxin", limit=5)
        second = reader.read_article(first["url"], first["next_offset"], revision=first["revision"])
        self.assertEqual(first["text"] + second["text"], "标题\n正文加粗&符号\n第二段")
        self.assertIsNone(second["next_offset"])
        self.assertEqual(second["date"], "2023-10-14")
        fetch.assert_called_with("https://hehanwang.com/article/wenxin")
        with self.assertRaises(ValueError):
            reader.read_article("wenxin", revision="outdated")

    @patch.object(reader, "fetch")
    def test_allowlist(self, fetch):
        for value in ["../test", "https://other.example/article/a", "https://hehanwang.com.evil.test/",
                      "https://hehanwang.com/article/a?q=x", "article/foo#anchor", "//other.example",
                      "https://hehanwang.com/account", "article/%2e%2e", ""]:
            with self.assertRaises(ValueError):
                reader.read_article(value)
        fetch.assert_not_called()

    def test_nonpublic_and_incomplete(self):
        for html in (page(password="locked"), page(status="Draft"), page(type="Page"),
                     page(slug="article/other"), page().replace("notion-page", "wrong"), "<article>404"):
            with self.assertRaises(ValueError):
                reader.extract(html, "article/wenxin")

    def test_about_uses_edit_date(self):
        html = page(type="Page", slug="about", lastEditedDay="2026-12-29")
        self.assertEqual(reader.extract(html, "about")[1], "2026-12-29")

    @patch("hehan_read.reader.request.build_opener")
    def test_reader_network_errors(self, opener):
        opener.return_value.open.side_effect = TimeoutError()
        with self.assertRaisesRegex(ValueError, "无法读取"):
            reader.read_article("wenxin")
        self.assertIsInstance(opener.call_args.args[0], reader.NoRedirect)
