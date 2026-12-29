"""MCP result types and the optional handoff checklist."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
import hehan_search
from hehan_search import normalize


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str
    title: str
    date: str
    url: str = Field(pattern=r"^https://hehanwang\.com/(about|article/[a-zA-Z0-9_-]+)$")
    section: str
    summary: str
    tags: list[str]


class SearchResult(BaseModel):
    matches: list[Source]
    note: str
    mode: str
    total: int


SOURCES = tuple(Source.model_validate({k: v for k, v in row.items() if k != "keywords"})
                for row in hehan_search.CATALOG)
ORGANIZATION = next(source for source in SOURCES if source.id == "organization")


def search(query: str, limit: int = 3, year: int | None = None, refresh: bool = False) -> SearchResult:
    return SearchResult.model_validate(hehan_search.search(query, limit, year, refresh))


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
