"""Run with python -m hehan_mcp.server or the hehan-mcp console command."""

import argparse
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


@server.tool(annotations=READ_ONLY.model_copy(update={"openWorldHint": True}))
def search_hehan_articles(
    query: Annotated[str, Field(min_length=1, max_length=200, description="主题或关键词")],
    limit: Annotated[int, Field(ge=1, le=10)] = 3,
    year: Annotated[int | None, Field(ge=1900, le=2100, description="按页面年份筛选")] = None,
    refresh: Annotated[bool, Field(description="可选联网更新公开标题，不发送查询词")] = False,
) -> SearchResult:
    """搜索鹤涵公开博客的标题、摘要、标签与主题，支持中文短语、英文和“最新”。请引用原文链接并注意日期。"""
    return search(query, limit, year, refresh)


def review_agent_task(task: Task) -> Review:
    """按鹤涵的任务交接清单检查结构化输入。只传明确已知的字段，保留缺项。不会读稿、代签或发布。"""
    return review(task)


def check_hehan_links(
    markdown: Annotated[str, Field(min_length=1, max_length=50000, description="公开草稿的 Markdown 正文")],
) -> LinkReport:
    """检查 [完整文章标题](网址) 是否和鹤涵公开索引匹配。仅处理简单行内链接，不访问网址。"""
    return check_links(markdown)


def full() -> None:
    server.tool(annotations=READ_ONLY)(review_agent_task)
    server.tool(annotations=READ_ONLY)(check_hehan_links)
    server.run(transport="stdio")


def main() -> None:
    parser = argparse.ArgumentParser(description="Hehan article search MCP, stdio")
    parser.add_argument("--full", action="store_true", help="Also enable task review and Markdown checks")
    if parser.parse_args().full:
        full()
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
