"""Smoke test the actual MCP subprocess and print a reproducible, public transcript."""

import argparse
import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

GOAL = "把三年前的数字分身与这次 MCP 实践写成一篇公众号文章"
BRIEF = {
    "goal": GOAL,
    "inputs": "公开博客原文、本次本地工具调用结果。排除私聊、客户资料和内部数据。",
    "deliverable": "一份给鹤涵审阅的中文 Markdown 草稿",
    "owner": "鹤涵",
    "acceptance": "旧文有可点击的出处，至少一个调用可以复现，交代失败案例和上线范围。",
    "stop_when": "找不到出处、实测不符或涉及未公开信息时暂停。",
    "effect": "draft",
}


OLD_LINK = "[用文心一言搭建数字分身！](https://hehanwang.com/article/wenxin)"
NEW_LINK = "[AI时代的超级组织：从岗位到任务](https://hehanwang.com/article/ai-super-organization-2026)"
GOOD = f"{OLD_LINK}\n{NEW_LINK}"
SWAPPED = (
    "[用文心一言搭建数字分身！](https://hehanwang.com/article/ai-super-organization-2026)\n"
    "[AI时代的超级组织：从岗位到任务](https://hehanwang.com/article/wenxin)"
)


async def run_demo(markdown: str | None = None) -> dict:
    params = StdioServerParameters(command=sys.executable, args=["-m", "hehan_mcp.server", "--full"])
    cases = [
        ("identity", "search_hehan_articles", {"query": "鹤涵是谁？"}),
        ("history", "search_hehan_articles", {"query": "三年前怎么搭建数字分身？"}),
        ("method", "search_hehan_articles", {"query": "从岗位到任务"}),
        ("no_match", "search_hehan_articles", {"query": "鹤涵的客户名单"}),
        ("cost", "calculate_api_cost", {"scenario": {
            "currency": "CNY", "daily_requests": 1000, "input_tokens": 1200, "output_tokens": 300,
            "models": [{"name": "Demo-A", "input_per_million": 2, "output_per_million": 6}]}}),
        ("benchmark", "summarize_benchmark", {"samples": [
            {"ok": True, "latency_ms": 800, "ttft_ms": 200}, {"ok": False, "latency_ms": 120, "error": "http_429"}]}),
        ("task", "design_agent_task", {"task": {"goal": "复测接口超时问题"}}),
        ("presales", "plan_api_presales", {"case": {"scenario": "coding", "models": [
            {"name": "Demo-A", "usage": 12000000, "unit": "tokens", "period": "month"},
            {"name": "Demo-B"}]}}),
        ("goal_only", "review_agent_task", {"task": {"goal": GOAL, "effect": "draft"}}),
        ("brief", "review_agent_task", {"task": BRIEF}),
        ("publish", "review_agent_task", {"task": {**BRIEF, "effect": "publish"}}),
        ("swapped", "check_hehan_links", {"markdown": SWAPPED}),
        ("corrected", "check_hehan_links", {"markdown": GOOD}),
    ]
    if markdown is not None:
        cases = [("draft", "check_hehan_links", {"markdown": markdown})]
    async with asyncio.timeout(30):
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                init = await session.initialize()
                tools = (await session.list_tools()).tools
                report = {
                    "server": init.serverInfo.name,
                    "protocol": init.protocolVersion,
                    "tools": [t.name for t in tools],
                    "calls": [],
                }
                for name, tool, arguments in cases:
                    response = await session.call_tool(tool, arguments)
                    if response.isError or response.structuredContent is None:
                        raise RuntimeError(f"MCP check failed for {name}. Check input and tool schema.")
                    report["calls"].append({
                        "case": name, "tool": tool,
                        **({"arguments": arguments} if markdown is None else {}),
                        "result": response.structuredContent,
                    })
                return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the MCP demo or check links in one local Markdown file.")
    parser.add_argument("--check", metavar="FILE", type=Path, help="Read a UTF-8 draft locally. No upload.")
    args = parser.parse_args()
    content = args.check.read_text("utf-8") if args.check else None
    if content is not None and not 1 <= len(content) <= 50000:
        parser.error("Draft must contain 1 to 50000 characters.")
    report = asyncio.run(run_demo(content))
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.check and report["calls"][0]["result"]["status"] != "consistent":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
