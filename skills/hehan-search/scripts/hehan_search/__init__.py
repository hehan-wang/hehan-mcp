"""Public blog search, shared by the standalone skill, CLI and MCP."""
import argparse
from collections import Counter
from datetime import date
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import unicodedata
from urllib import request

ORIGIN = "https://hehanwang.com"
CATALOG = json.loads(Path(__file__).with_name("catalog.json").read_text(encoding="utf-8"))
SCOPE = "仅检索标题、主题、标签和整理摘要。请打开原文核实细节，历史文章不代表现状。"


class BlogPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.data = ""
        self.active = False

    def handle_starttag(self, tag, attrs):
        self.active = tag == "script" and dict(attrs).get("id") == "__NEXT_DATA__"

    def handle_data(self, data):
        if self.active:
            self.data += data

    def handle_endtag(self, tag):
        if tag == "script":
            self.active = False


def from_page(content):
    page = BlogPage()
    page.feed(content)
    posts = json.loads(page.data)["props"]["pageProps"]["posts"]
    old = {r["url"]: r for r in CATALOG}
    results = {ORIGIN + "/about": old[ORIGIN + "/about"]}
    for post in posts:
        if post.get("type") != "Post" or post.get("status") != "Published" or post.get("password"):
            continue
        slug = post.get("slug", "")
        if not re.fullmatch(r"article/[a-zA-Z0-9_-]+", slug):
            continue
        link = ORIGIN + "/" + slug
        if link in results:
            continue
        title = post["title"].strip()
        if link in old and old[link]["title"] == title:
            results[link] = old[link]
        elif title:
            stamp = date.fromisoformat(post["date"]["start_date"][:10]).isoformat()
            tags = [t[:50] for t in post.get("tags", []) if isinstance(t, str)]
            results[link] = dict(id=slug.split("/")[-1], url=link, title=title[:200], date=stamp,
                                 tags=tags[:12], keywords=[], section="公开目录",
                                 summary="新条目，仅按公开标题和标签检索。请查看原文。")
    if len(results) < len(CATALOG) // 2:
        raise ValueError("incomplete catalog")
    return list(results.values())


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def refresh_catalog():
    # No query parameters, credentials or user text go over the wire.
    client = request.build_opener(NoRedirect)
    with client.open(ORIGIN + "/search", timeout=8) as response:
        return from_page(response.read(2_000_000).decode("utf-8"))


def normalize(text):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


def terms(text):
    tokens = set()
    for word in re.findall(r"[a-z]+[a-z0-9]*|\d+|[\u3400-\u9fff]+", unicodedata.normalize("NFKC", text).casefold()):
        if word.isascii():
            tokens.add(word)
        else:
            tokens.update(word[i:i+2] for i in range(len(word)-1))
    return tokens


def rank(rows, query):
    q = normalize(query)
    words = terms(query.replace("鹤涵", " "))
    technical = {token for token in words if token.isascii() and token.isalpha() and token not in {"ai", "hehan", "is", "who"}}
    generic = {"ai", "鹤涵", "文章", "关于", "什么", "哪些", "三年", "年前", "之前", "搭建", "如何", "以前", "现在", "写过",
               "自己", "大家", "之前", "怎么", "相关", "有没有", "介绍", "之前", "可以", "的文"}
    docs = []
    df = Counter()
    for row in rows:
        fields = [row["title"], " ".join(row["keywords"]), row["summary"], " ".join(row["tags"])]
        groups = [terms(field) for field in fields]
        df.update(set.union(*groups))
        docs.append((row, groups))
    scores = []
    for row, groups in docs:
        title = normalize(row["title"])
        aliases = {normalize(k) for k in row["keywords"]}
        if row["id"] == "about" and q == "鹤涵":
            aliases.add(q)
        exact = q == title or q in aliases
        phrase = any(k and (k in q if not k.isascii() else k in words) for k in aliases)
        found = (words & set.union(*groups)) - generic
        if q in generic:
            found = (words & set.union(*groups)) if q != "鹤涵" else set()
        if technical and not technical.intersection(found) and not (exact or phrase):
            continue
        if not found and not exact and not phrase and q != "最新":
            continue
        score = 0.0
        for token in found:
            weight = max(w for group, w in zip(groups, [5, 4, 2, 1]) if token in group)
            score += weight * math.log(1 + len(rows) / df[token])
        if q == "最新":
            score = 0
        else:
            score += 1000 * (title == q) + 250 * exact + 40 * phrase + 25 * (q in title)
        scores.append((score, row))
    scores.sort(key=lambda item: (item[0], item[1]["date"]), reverse=True)
    # Avoid off-topic matches from a single shared bigram. An exact title wins outright.
    if scores and normalize(scores[0][1]["title"]) == q:
        return [scores[0][1]]
    if scores and q != "最新":
        keep = min(7, 0.28 * scores[0][0])
        scores = [(s, r) for s, r in scores if s >= keep]
    return [r for _, r in scores]


def search(query, limit=3, year=None, refresh=False):
    if not normalize(query) or len(query) > 200 or not 1 <= limit <= 10:
        raise ValueError("请输入 1–200 个字符的检索词，limit 为 1–10。")
    rows = CATALOG
    mode = "snapshot"
    if refresh:
        try:
            rows = refresh_catalog()
            mode = "live_directory"
        except (ValueError, KeyError, TypeError, AttributeError, OSError, IndexError):
            mode = "snapshot_fallback"
    if year is not None:
        rows = [r for r in rows if r["date"].startswith(str(year) + "-")]
    ranked = rank(rows, query)
    matches = [{k: v for k, v in r.items() if k != "keywords"} for r in ranked[:limit]]
    note = SCOPE if matches else "未命中，请换关键词。不要据此推测作者观点或私人信息。"
    if mode == "snapshot_fallback":
        note = "刷新失败，已使用离线目录。" + note
    return dict(matches=matches, note=note, mode=mode, total=len(ranked))


def main():
    parser = argparse.ArgumentParser(description="检索鹤涵公开文章，输出 JSON。")
    parser.add_argument("query", help="关键词、自然语言问题或“最新”")
    parser.add_argument("--limit", type=int, default=3, choices=range(1, 11))
    parser.add_argument("--year", type=int, help="按页面日期年份过滤")
    parser.add_argument("--refresh", action="store_true", help="从博客公开目录获取新增标题")
    args = parser.parse_args()
    try:
        print(json.dumps(search(**vars(args)), ensure_ascii=False, indent=2))
    except ValueError as exc:
        parser.error(str(exc))
