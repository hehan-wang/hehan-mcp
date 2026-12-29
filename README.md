# 鹤涵的 Skills · Hehan MCP

给做 AI 产品的开发者、售前和项目负责人。六个独立 Skill，可按需安装，也可接入同一个本地 MCP 服务。

[售前沟通示例](skills/hehan-presales/SKILL.md) · [文章目录](ARTICLES.md) · [博客搜索](https://hehanwang.com/search) · [认识鹤涵](https://hehanwang.com/about)

| Skill | 可以直接问 AI 的问题 | MCP 工具 |
| --- | --- | --- |
| [hehan-presales](skills/hehan-presales/SKILL.md) | 客户想接两个编程模型，只说了总量。我下一句怎么回？ | `plan_api_presales` |
| [hehan-api-cost](skills/hehan-api-cost/SKILL.md) | 每天一万次调用，按给定价格分流，缓存读写分别花多少？ | `calculate_api_cost` |
| [hehan-api-benchmark](skills/hehan-api-benchmark/SKILL.md) | 这批脱敏样本的成功率、首字 P50 和总耗时 P95 是多少？ | `summarize_benchmark` |
| [hehan-task-design](skills/hehan-task-design/SKILL.md) | 把“复测这个接口”拆成任务卡，列出要补问的验收条件。 | `design_agent_task` |
| [hehan-search](skills/hehan-search/SKILL.md) | 鹤涵三年前为什么写公众号？给我日期和出处。 | `search_hehan_articles` |
| [hehan-read](skills/hehan-read/SKILL.md) | 打开鹤涵的 [数字分身旧文](https://hehanwang.com/article/wenxin)，核实当时的实现步骤。 | `read_hehan_article` |

## 安装 Skills

有 Node.js 和 Git 的读者可以在项目目录执行下面一行，按提示选择客户端。各 Skill 的脚本使用 Python 3.11+ 标准库，可独立运行，不依赖 MCP。单独使用原有的搜索脚本仍支持 Python 3.9+。

```bash
npx skills add hehan-wang/hehan-mcp --skill '*'
```

只需要售前沟通时，改用这一行。其他技能替换末尾的名字即可。

```bash
npx skills add hehan-wang/hehan-mcp --skill hehan-presales
```

## 第一次用售前助手

打开一个新会话，试着把下面这段话发给 AI。示例模型和用量均为虚构。

> 用 hehan-presales 帮我回微信。客户做 coding，Demo-A 每月 1200 万 tokens，Demo-B 也要用。客户问最低多少折。给我一条能发给客户的回复，再单列内部下一步。

可以这样回客户。

> A 每月 1200 万的量收到了。B 这边每天或每月大概用多少 tokens？给个量级就行，我按两个模型分别帮您核对编程分组和阶梯价。

给销售看的下一步是核对 B 的口径。客户只报总量时，先问各模型大致占比。资料齐全后生成测试账号申请草稿，列出分组、额度、限速、有效期和通过标准。任何一项失败会转到复测，所有拟采购项明确通过后才给出商务合同交接草稿。

**不用配置也能收集需求。** [演示配置](skills/hehan-presales/examples/demo-rules.json) 展示同一模型用于编程、聊天、蒸馏和中转时如何匹配不同分组。用量的单位、周期与规则一致时才选档。真实规则保存在仓库外的受控文件，缺少规则时交给人工核实。不会代发微信、开账号、出正式报价或签合同。

每轮将已确认的脱敏字段合并后传入 `case`。脚本不保存聊天记录。客户可见草稿在 `customer_reply`，`internal` 只给销售看。通过 MCP 调用时，本地服务可加 `--presales-rules /absolute/path/rules.private.json` 加载规则。只在允许模型看见分组和档位名称的环境使用，价格字段会在启动时移除。需要内部参考价格时，用下方的本地脚本，勿把输出发给外部模型。

## 直接用 MCP

默认提供表中六个只读工具。需要结构化调用时，安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 Git，选择一种客户端即可。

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

## 六条可运行的示例

[下载源码 ZIP](https://github.com/hehan-wang/hehan-mcp/archive/refs/heads/main.zip)，解压后在项目根目录执行。只有读取博客原文这一条需要联网。

```bash
python3 skills/hehan-presales/scripts/presales.py skills/hehan-presales/examples/case.json --rules skills/hehan-presales/examples/demo-rules.json
python3 skills/hehan-api-cost/scripts/cost.py skills/hehan-api-cost/examples/scenario.json
python3 skills/hehan-api-benchmark/scripts/benchmark.py --demo
python3 skills/hehan-task-design/scripts/task_design.py skills/hehan-task-design/examples/retest.json
python3 skills/hehan-search/scripts/search.py "数字分身" --year 2023
python3 skills/hehan-read/scripts/reader.py wenxin
```

- 售前示例会生成两个不同口径的测试申请条目。成本示例按虚构单价算出 8:2 分流月费 1126.80 元。接口示例有 4 条模拟请求，其中 3 条成功。
- 接口工具默认离线。MCP 仅汇总脱敏样本。需要真实试测时，参考[本地实测说明](skills/hehan-api-benchmark/SKILL.md)，用专用环境变量设置密钥，指定有权使用的 HTTPS 接口和模型。真实调用可能收费，每次串行 1–5 条，遇错停止。小样本不能证明长期 SLA。
- 任务工具列出缺项、建议步骤、验收和交还人工的条件，只生成草稿。文章工具先搜索再按 URL 读取文字，长文用 `next_offset` 和 `revision` 续读，无法识别图片里的文字。

没有下载源码也可以用 uvx。以下命令可以直接试一次售前首轮沟通。

```bash
echo '{"scenario":"coding"}' | uvx --from git+https://github.com/hehan-wang/hehan-mcp.git hehan-presales
```

## 搜索范围与更新

示例调用 `search_hehan_articles` 时可传入以下参数。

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

MCP 需要 Python 3.11+。兼容旧版的任务字段检查和错链检查保留在 `hehan-mcp --full` 下，默认关闭。`hehan-mcp-demo` 演示完整模式，附[示例输入与结果](examples/run.json)。检查一份本地草稿可用 `hehan-mcp-demo --check article.md`。它只校对简单的 Markdown 标题与站内地址，不能验明事实或代替作者批准发布。

索引与检索实现都在 [hehan-search](skills/hehan-search/scripts/hehan_search) 内。每个新增 Skill 有独立目录、使用说明和可复现的例子。文中观点以[作者博客](https://hehanwang.com/)原文为准。
