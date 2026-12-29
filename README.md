# 鹤涵的 MCP · hehan-mcp

**让一篇旧文帮忙检查下一篇新稿。** 这是一个可在本机运行的只读 MCP 服务，使用标准输入输出（stdio）通信。它只读取随包提供的 4 份公开资料摘要，不读取个人笔记、公司文档或账号，也没有发布功能。

从 [2023 年的数字分身](https://hehanwang.com/article/wenxin) 到 [2026 年的任务交接方法](https://hehanwang.com/article/ai-super-organization-2026)，这次选择了一个可以自己验收的例子。把两篇文章的地址对调，检查器能否找出问题？[查看 9 次真实调用的输入和输出](examples/run.json)。

## 在终端试一次

在项目根目录运行。需要 Python 3.11 或以上版本，以下为 macOS / Linux 命令。首次安装需下载依赖，之后运行工具无需联网或 API Key。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/hehan-mcp-demo
```

命令会启动一个独立的 MCP 服务进程，由 Python MCP 客户端完成初始化、发现工具和调用。输出是一份 JSON 记录。只想检查自己的 Markdown 文件时，执行如下命令，将文件名换成实际路径。

```bash
.venv/bin/hehan-mcp-demo --check article.md
```

客户端只在本机读取指定文件，发送正文给本地子进程。输出不包含稿件正文。命中且已检查的链接一致时退出码为 0，有疑点或未匹配时为 1。整个文件最多 50,000 字符，UTF-8 编码。

## 接入 Codex CLI

在已安装上面依赖的项目目录中执行一次。此步骤会修改当前用户的 Codex 配置，演示不依赖此步骤。

```bash
codex mcp add hehan -- "$PWD/.venv/bin/hehan-mcp"
codex mcp list
```

新开会话，试着输入「用 hehan 查一下我在 2023 年怎么做数字分身，返回来源。如果查不到就明说」。其他支持 stdio 的客户端可把 command 设为上述可执行文件的绝对路径，参数留空。卸载配置可执行 `codex mcp remove hehan`。

## 三个工具

| 工具 | 输入 | 结果与局限 |
| --- | --- | --- |
| `search_hehan_articles` | `query` 与可选的 `limit` | 以配置的关键词和标题检索本地摘要，附原文链接、日期和章节。查不到返回空列表，不做语义搜索。 |
| `review_agent_task` | 一个 `task` 对象 | 检查字段、常见占位词与声明的动作。提示补充信息、仅起草或交给人。不能核实文字质量或批准执行。 |
| `check_hehan_links` | `markdown` 字符串 | 对照索引检查标题与链接配对，给出行号和建议地址。不打开网页，无法判断页面存活或内容真实性。 |

### 一份任务单

```json
{
  "task": {
    "goal": "复盘一次 MCP 实验",
    "inputs": "公开博客和本地调用记录",
    "deliverable": "交给作者的中文初稿",
    "acceptance": "保留来源、失败案例和复现步骤",
    "owner": "作者",
    "stop_when": "找不到原文或实测不符",
    "effect": "draft"
  }
}
```

只填已知信息。缺项或动作未知时得到 `clarify`。字段齐全且声明只起草时得到 `draft_only`。请求 `publish` 或 `change_data` 一律得到 `human_review`，同时报告缺项。状态只供参考，实际权限应在执行动作的系统中独立控制。规则是对公开文章的一种工程实现。

### 一条错链

```markdown
[用文心一言搭建数字分身！](https://hehanwang.com/article/ai-super-organization-2026)
```

标题对应的预期地址是 `https://hehanwang.com/article/wenxin`，因此返回 `wrong_target`。已收录地址配了简称会提示 `unverified_label`，站内未收录的地址会提示 `unindexed_url`，都要人工判断。检查范围仅限简单的单行 `[标题](绝对网址)`，忽略常见代码块、图片和无关外链。引用式链接、嵌套括号、HTML 与微信编辑器转换后的内容不在范围内。

## 数据和验证

[索引](hehan_mcp/sources.json)只包含作者 3 篇文章和 1 页个人介绍的摘要、标签和来源，核对日期为 2026-12-29。文章用原发表日期，个人介绍用页面更新时间。新增时请只放可公开材料，确保 id、标题和地址唯一。修改索引后重新安装，并核对影响到的示例输出。

```bash
.venv/bin/python -m unittest discover -s tests -v
```

测试会检查索引、字段校验、错链、无结果、异常输入恢复，并通过独立服务进程重放示例。案例与规则均可在仓库内审阅。工具本身不调用大模型；如果通过其他 AI 客户端使用，仍要注意该客户端会如何处理输入。请勿传入客户资料、密钥或未授权内容。

[鹤涵的博客](https://hehanwang.com/) · [个人介绍](https://hehanwang.com/about) · [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
