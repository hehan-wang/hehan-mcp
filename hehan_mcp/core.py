"""Deterministic, offline tools. No user-controlled file names or network access."""

import json
import re
import unicodedata
from importlib.resources import files
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str
    title: str
    date: str
    url: str = Field(pattern=r"^https://hehanwang\.com/(about|article/[a-z0-9-]+)$")
    section: str
    summary: str


class IndexedSource(Source):
    keywords: list[str]


class SearchResult(BaseModel):
    matches: list[Source]
    note: str


SOURCES = tuple(
    IndexedSource.model_validate(row)
    for row in json.loads(files("hehan_mcp").joinpath("sources.json").read_text("utf-8"))
)
ORGANIZATION = next(source for source in SOURCES if source.id == "organization")


def normalize(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[\W_]+", "", normalized)


def _match(term: str, text: str) -> bool:
    # Avoid matching "rag" in "storage" or "hehan" inside a different username.
    if term.isascii():
        return re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])", text) is not None
    return term in text


def search(query: str, limit: int = 3) -> SearchResult:
    """Retrieve editorial source cards, not invented answers or full-text snippets."""
    text = normalize(query)
    if not text or not 1 <= limit <= 5:
        raise ValueError("请提供有效检索词，limit 须为 1 到 5。")
    ranked = []
    for source in SOURCES:
        terms = {normalize(t) for t in [source.title, *source.keywords]}
        if text == "鹤涵" and source.id == "about":
            terms.add("鹤涵")
        hits = [term for term in terms if _match(term, text)]
        if hits:
            ranked.append((text in hits, max(map(len, hits)), len(hits), source))
    ranked.sort(key=lambda item: item[:3], reverse=True)
    return SearchResult(
        matches=[item[-1] for item in ranked[:limit]],
        note=("结果是公开页面的编写摘要，请按链接核实原文。"
              if ranked else "这份本地索引未命中。请勿据此推测鹤涵的观点或私人信息。"),
    )


Effect = Literal["unknown", "draft", "publish", "change_data"]


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_max_length=1000)
    goal: str = Field(min_length=1, description="任务要解决什么问题")
    inputs: str = Field(default="", description="允许使用的材料与来源")
    deliverable: str = Field(default="", description="要交付的具体产物")
    acceptance: str = Field(default="", description="用什么可观察结果判断合格")
    owner: str = Field(default="", description="对验收结果负责的人或角色")
    stop_when: str = Field(default="", description="必须暂停并交回人的条件")
    effect: Effect = Field(default="unknown", description="只起草、对外发布、改数据或未明确")


class Finding(BaseModel):
    field: str
    question: str


class Review(BaseModel):
    decision: Literal["clarify", "draft_only", "human_review"]
    missing: list[Finding]
    next_step: str
    limit: str
    source: str


QUESTIONS = {
    "goal": "这件事要解决什么问题？",
    "inputs": "可以使用哪些材料？哪些数据不能交给 AI？",
    "deliverable": "最终交什么，交给谁？",
    "acceptance": "验收人能按什么条件判断交付物合格？",
    "owner": "谁负责最终验收？",
    "stop_when": "遇到什么情况要停止并交还给人？",
}
PLACEHOLDERS = {"", "待定", "待补", "待确认", "不知道", "未指定", "无", "tbd", "todo", "unknown", "na", "none"}


def review(task: Task) -> Review:
    """Check the supplied fields, never infer permission from the task wording."""
    missing = [
        Finding(field=field, question=question)
        for field, question in QUESTIONS.items()
        if normalize(getattr(task, field)) in PLACEHOLDERS
    ]
    if task.effect == "unknown":
        missing.append(Finding(field="effect", question="只交草稿，还是要发布或修改数据？"))
    if task.effect in {"publish", "change_data"}:
        decision = "human_review"
        next_step = "如有缺项，先补齐。外部操作须交负责人单独确认。本工具不执行操作，也不授予权限。"
    elif missing:
        decision = "clarify"
        next_step = "向委托人确认缺项后再检查，未明确的内容不要代填。"
    else:
        decision = "draft_only"
        next_step = "可先起草，由负责人按标准验收。不得据此发布或改动外部数据。"
    return Review(
        decision=decision,
        missing=missing,
        next_step=next_step,
        limit="仅检查字段、常见占位词和声明的动作，无法验证填报真实性、文字质量或实际授权。",
        source=ORGANIZATION.url,
    )
