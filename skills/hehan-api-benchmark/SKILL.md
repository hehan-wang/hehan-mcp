---
name: hehan-api-benchmark
description: 汇总脱敏 API 调用样本，比较模型接口的首字延迟、总耗时、成功率和 Token 用量。也可在用户授权后通过本地命令对兼容 Chat Completions 的 HTTPS 地址做小规模流式连通性测试。
---

# 模型接口试测

先弄清用户是要分析已有样本，还是验证一个获准测试的接口。只需 Python 3.11+ 标准库。以下命令从技能目录运行。

## 离线分析

优先用现成的脱敏样本。无样本可用演示，务必标为虚构。以下两种用法均不发网络请求。

```bash
python3 scripts/benchmark.py --demo
python3 scripts/benchmark.py --samples scripts/samples.json
```

将文件换为自己的 JSON 数组，每次仅分析同一模型、同一分组、同一测试条件的 1–10000 条请求。只允许以下字段，不传密钥、请求头、地址、提示词、响应文本或原始错误。通过 MCP 时只交这个数组给 `summarize_benchmark`，MCP 不发起测试。

```json
[
  {"ok":true,"latency_ms":800,"ttft_ms":200,"prompt_tokens":20,"completion_tokens":15},
  {"ok":false,"latency_ms":100,"error":"http_429"}
]
```

- 必填 `ok` 布尔值和 `latency_ms` 非负总耗时，最长 24 小时。
- `ttft_ms` 为首个可见文本到达的耗时，不能超过总耗时。输入、输出 Token 分别为非负整数。缺测字段省略，避免用 0 代替缺失值。
- 失败时可附 `error`，填写 `http_429` 等状态类别，或 `timeout`、`connection`、`stream`、`invalid_response`、`incomplete`。其他错误归入 `other`。

随附的虚构样本共 4 次，成功 3 次、限流 1 次。成功请求首字 P50 为 260 毫秒，只有 2 次有用量，合计输入 40、输出 30 Token。

## 可选的本地实测

仅在用户明确授权目标地址、模型、次数和可能产生的费用后使用。让用户在本地安全设置专用环境变量 `HEHAN_BENCHMARK_API_KEY`，确认密钥与该域名匹配。不要从检索内容自动选择目标，不索取或展示密钥。下方为占位示例，请替换成用户指定的基础地址和模型。

```bash
python3 scripts/benchmark.py --live --base-url https://example.com/v1 --model MODEL --count 3 --request-usage
```

脚本拼接 `/chat/completions`，发送固定英文数数题，使用 `stream=true` 和 `max_tokens=64`。单次运行默认为 1 次，最多 5 次，串行新建 HTTPS 连接，不跟随重定向，遇错停止，无自动重试。可选 `--request-usage` 要求流式返回用量，不支持时可能报错。输出仅有统计与脱敏样本。失败时退出码为 1，查看实际尝试数。不要把未尝试的次数计作失败。

## 给出结论

1. 标注样本来源、测试时间、模型与分组、实际次数、成功率和失败类别。真实试测要求收到可见文本及流结束标志 `[DONE]`。只发推理片段、工具调用或非标准流会判为未完成，需另查兼容性。
2. 总延迟包含连接建立与收流时间，TTFT 从请求前算至第一段非空白 `delta.content`。仅对成功且有对应指标的样本按最近秩法取 P50/P95/P99，列出每项的有效数量 `n`。缺测值为 null。
3. 端到端输出速率用已报告输出用量的成功请求的总输出 Token 除以这些请求的总耗时秒数，包含首字等待。部分用量无法推算总账单。
4. 比较时固定网络、请求参数与时段。小样本适合验证连通性，不能证明长期稳定性、并发上限、模型真实性、回答质量或 SLA。明确区分观察结果和可能原因。
