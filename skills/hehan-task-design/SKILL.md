---
name: hehan-task-design
description: 把一句模糊需求拆成能交给 Agent 和同事的任务卡，识别缺失条件、给出验收建议和人工接管点。适用于 API 复测、客户反馈、投诉和一般任务。
---

# 从目标到验收

先用委托人的话说清楚目标。提取事实，草拟步骤，再请人补齐会改变行动的问题。不要把建议、脚本输出或示例阈值当成已经获准的指令。

## 只有一句需求时

```bash
python3 scripts/task_design.py --goal '帮我跟进客户投诉'
```

结合上下文填入已经明确的字段。第一轮优先确认能使用的材料、操作边界和验收方式，最多问三个问题。对方已回答的不要重复问。允许先提供标注待确认的任务卡。

## 有材料时

把脱敏结构化信息通过标准输入或本地 JSON 交给脚本，参照 [接口复测样例](examples/retest.json)。需 Python 3.11+，无第三方依赖。

```bash
python3 scripts/task_design.py examples/retest.json
```

- goal 是需要解决的问题，inputs 同时写明能用和不能用的资料。
- deliverable 写明交付物和接收人。acceptance 写出检查方法、样本范围和已确认的通过条件。owner 写最终验收人。stop_when 写暂停和交还人工的条件。
- effect 使用 unknown、draft、publish 或 change_data。未明确时用 unknown。脚本只生成方案。
- 支持 `--template api_retest`、`support`、`general`，默认根据目标选择。

## 交给委托人

用 work_order 起草任务卡。把通用步骤改写为针对这次目标的 3–5 个动作，每个动作写清执行角色、输入、输出与可检查的证据。用 suggested_checks 补充建议，单独标出尚未同意的部分。最后列出 missing 中仍待回答的问题。

clarify 表示需要补问，draft_only 只允许起草，human_review 表示有外部操作需要人确认。遇到付款、披露客户资料、开账号或改动线上配置，交回负责人。即使字段齐全，也要检查验收条件是否可验证。
