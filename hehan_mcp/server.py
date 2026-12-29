"""Run with python -m hehan_mcp.server or the hehan-mcp console command."""

from typing import Annotated

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import Settings
from mcp.types import ToolAnnotations
from pydantic import Field

from .core import Review, SearchResult, Task, review, search
from .links import LinkReport, check_links

# Resolve the SDK's forward reference to FastMCP before pydantic-settings reads it.
Settings.model_rebuild()
server = FastMCP(
    "hehan-mcp",
    instructions="只读工具。摘要供定位原文，任务评审仅供人参考。未命中时请明确说明。不要发送秘密。",
    log_level="WARNING",
)
READ_ONLY = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)


@server.tool(annotations=READ_ONLY)
def search_hehan_articles(
    query: Annotated[str, Field(min_length=1, max_length=200, description="主题或关键词")],
    limit: Annotated[int, Field(ge=1, le=5)] = 3,
) -> SearchResult:
    """按关键词查鹤涵的公开文章和介绍。返回标题、日期、章节、摘要与原文链接，未命中返回空列表。"""
    return search(query, limit)


@server.tool(annotations=READ_ONLY)
def review_agent_task(task: Task) -> Review:
    """按鹤涵的任务交接清单检查结构化输入。只传明确已知的字段，保留缺项。不会读稿、代签或发布。"""
    return review(task)


@server.tool(annotations=READ_ONLY)
def check_hehan_links(
    markdown: Annotated[str, Field(min_length=1, max_length=50000, description="公开草稿的 Markdown 正文")],
) -> LinkReport:
    """检查 [完整文章标题](网址) 是否和鹤涵公开索引匹配。仅处理简单行内链接，不访问网址。"""
    return check_links(markdown)


def main() -> None:
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
