"""MCP result types and the optional handoff checklist."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
import hehan_search
from hehan_task.task_design import design_task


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


def review(task: Task) -> Review:
    """Compatibility view of the same task-design checks."""
    result = design_task(task.model_dump())
    return Review(**{key: result[key] for key in ("decision", "missing", "next_step", "limit")},
                  source=ORGANIZATION.url)
