"""Check visible Markdown links against a small, offline title-to-URL index."""

import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel

from hehan_search import normalize
from .core import SOURCES

# Intentionally limited to simple, single-line links, not a full Markdown parser.
LINK = re.compile(r"(?<!!)\[([^\[\]\n]{1,300})\]\((https?://[^\s()<>]+)\)", re.I)
BY_TITLE = {normalize(s.title): s for s in SOURCES}
BY_URL = {s.url: s for s in SOURCES}


class LinkFinding(BaseModel):
    line: int
    kind: Literal["wrong_target", "unindexed_url", "unverified_label"]
    expected_url: str | None = None


class LinkReport(BaseModel):
    status: Literal["consistent", "needs_review", "no_match"]
    checked: int
    matched_ids: list[str]
    findings: list[LinkFinding]
    scope: str = "仅对照本地索引检查行内 Markdown 链接的标题和地址。未联网，也未核验正文观点。"


def check_links(markdown: str) -> LinkReport:
    """Never fetch a target or echo a supplied URL, title, or draft in the result."""
    matched = []
    findings = []
    fence = ""
    for number, line in enumerate(markdown.splitlines(), 1):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = ""
            continue
        if marker:
            fence = marker[1]
            continue
        line = re.sub(r"`[^`\n]*`", "", line)
        for label, url in LINK.findall(line):
            expected = BY_TITLE.get(normalize(label))
            try:
                parsed = urlsplit(url)
                local = parsed.netloc.lower() == "hehanwang.com"
                clean = f"{parsed.scheme}://{parsed.netloc.lower()}{parsed.path.rstrip('/')}"
            except ValueError:
                local, clean = False, ""
            target = BY_URL.get(clean)
            if expected is not None and target is not expected:
                findings.append(LinkFinding(line=number, kind="wrong_target", expected_url=expected.url))
            elif expected is not None:
                matched.append(expected.id)
            elif target is not None:
                findings.append(LinkFinding(line=number, kind="unverified_label"))
            elif local:
                findings.append(LinkFinding(line=number, kind="unindexed_url"))

    return LinkReport(
        status="needs_review" if findings else ("consistent" if matched else "no_match"),
        checked=len(matched) + len(findings),
        matched_ids=matched,
        findings=findings,
    )
