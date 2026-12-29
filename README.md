# 鹤涵的 Skills · Hehan MCP

**让你的 AI 找到鹤涵写过的原文。** 试着问它「鹤涵三年前为什么要写公众号？」第一条结果会带你回到 2023 年的[《数字游民-day13》](https://hehanwang.com/article/free-day13)。

[浏览文章目录](ARTICLES.md) · [直接在博客搜索](https://hehanwang.com/search) · [认识鹤涵](https://hehanwang.com/about)

## 安装一个 Skill

有 Node.js 和 Git 的读者可以在终端运行下面一行，按提示选择 Codex、Claude Code 等客户端。脚本只需 Python 3.9+，无需购买 API 或配置密钥。

```bash
npx skills add hehan-wang/hehan-mcp --skill hehan-search
```

打开新会话，输入「用 hehan-search 找三篇鹤涵写数字分身的文章，按时间列出原文链接」。找不到 Python 时，Agent 也可以读取随包附带的目录。

| Skill | 适用问题 | 安装范围 |
| --- | --- | --- |
| [hehan-search](skills/hehan-search/SKILL.md) | 找文章、追溯观点、查技术实践和出处 | 按需安装，无需连接 MCP |

## 直接用 MCP

已有上面的 Skill 就可以搜索。需要结构化工具调用时再选这种方式。安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 Git，选择一种客户端即可。

**Codex CLI**

```bash
codex mcp add hehan -- uvx --from git+https://github.com/hehan-wang/hehan-mcp.git hehan-mcp
```

**Claude Code**

```bash
claude mcp add --transport stdio hehan -- uvx --from git+https://github.com/hehan-wang/hehan-mcp.git hehan-mcp
```

**Cursor** · [添加到 Cursor](https://cursor.com/install-mcp?name=hehan&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJnaXQraHR0cHM6Ly9naXRodWIuY29tL2hlaGFuLXdhbmcvaGVoYW4tbWNwLmdpdCIsImhlaGFuLW1jcCJdfQ%3D%3D)

其他支持 stdio 的客户端可用下面这份 JSON。首次启动需要联网安装依赖。工具在本机运行，没有公开的远程 HTTP 端点。

```json
{
  "mcpServers": {
    "hehan": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/hehan-wang/hehan-mcp.git", "hehan-mcp"]
    }
  }
}
```

## 在终端直接试用

```bash
uvx --from git+https://github.com/hehan-wang/hehan-mcp.git hehan-search "为什么写公众号" --limit 1
```

也可[下载源码 ZIP](https://github.com/hehan-wang/hehan-mcp/archive/refs/heads/main.zip)，解压后在项目目录运行以下命令，无需安装任何 Python 第三方库。

```bash
python3 skills/hehan-search/scripts/search.py "数字分身" --year 2023
python3 skills/hehan-search/scripts/search.py "DeepSeek 本地部署"
python3 skills/hehan-search/scripts/search.py "最新" --refresh
```

## search_hehan_articles

默认 MCP 只暴露这一项工具。输入示例与上面的 CLI 使用同一份实现。

```json
{"query": "视频模型", "year": 2024, "limit": 3, "refresh": false}
```

- `query` 必填，最长 200 字符。支持中文词组、英文技术名词、标题或「最新」。
- `year` 可选，按页面标注的年份筛选。`limit` 默认 3，范围 1–10。
- `refresh` 默认关闭。打开后，仅请求博客公开目录 /search，不上传检索词。新文章先按标题和标签检索，不覆盖文件。刷新失败会明确返回 `snapshot_fallback`。
- `matches` 给出原文 URL、标题、日期、整理摘要和标签。`total` 为截断前的匹配数。空结果不代表作者从未讨论过此事。

2026-12-29 核对了 [站点地图](https://hehanwang.com/sitemap.xml) 与公开页面。按网址去重，内置 **75 篇文章和 1 页作者介绍**。使用中文相邻字组合、关键词命中、标题加权和日期排序。检索对象是标题、主题、摘要和标签，不含全文、私人笔记或客户数据。作者介绍显示更新日，文章沿用原站发表日。历史价格、产品能力与活动以当时为准。

## 开发与验证

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
```

MCP 需要 Python 3.11+。早期实验的任务交接和错链检查保留在 `hehan-mcp --full` 下，默认关闭。`hehan-mcp-demo` 演示完整模式，附[示例输入与结果](examples/run.json)。检查一份本地草稿可用 `hehan-mcp-demo --check article.md`。它只校对简单的 Markdown 标题与站内地址，不能验明事实或代替作者批准发布。

索引与检索实现都在 [hehan-search](skills/hehan-search/scripts/hehan_search) 内。每个新增 Skill 有独立目录、使用说明和可复现的例子。文中观点以[作者博客](https://hehanwang.com/)原文为准。
