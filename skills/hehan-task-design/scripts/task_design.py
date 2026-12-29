"""Turn a goal and the available handoff details into a reviewable work order."""
import argparse
import json
from pathlib import Path
import re
import sys
import unicodedata

QUESTIONS = {
    "goal": "这件事要解决什么问题？",
    "inputs": "可以使用哪些材料？哪些数据不能交给 AI？",
    "deliverable": "最终交什么，交给谁？",
    "acceptance": "验收人能按什么条件判断交付物合格？",
    "owner": "谁负责最终验收？",
    "stop_when": "遇到什么情况要停止并交还给人？",
}
LABELS = dict(zip(QUESTIONS, ("目标", "可用材料和限制", "交付物", "验收标准", "验收人", "停止条件")))
PLACEHOLDERS = {"", "待定", "待补", "待确认", "不知道", "未指定", "无", "tbd", "todo", "unknown", "na", "none"}
EFFECTS = {"unknown": "待确认", "draft": "只交草稿", "publish": "拟对外发布", "change_data": "拟改动数据"}

# Suggestions stay separate from facts supplied by the person assigning the work.
TEMPLATES = {
    "api_retest": (
        "固定授权范围、模型版本、请求参数和脱敏样例，列出可比较的基线。",
        "对照已获授权的测试记录，按模型和样例列出结果、错误类别、延迟和缺失数据。",
        "逐项比对约定阈值，区分通过、失败和证据不足，保留复现步骤。",
        "测试范围、样例数、成功率和延迟均可回查。缺少原始证据的项目单列。",
        "需要密钥、真实调用、扩大测试范围或出现与预期不符的扣费时交还负责人。"),
    "support": (
        "从脱敏反馈中提取受影响功能、时间和期望结果，标记待核实信息。",
        "核对获准使用的日志和工单，分开已证实的事实、推测及仍需补充的材料。",
        "形成内部排查单和单独的回复草稿，检查是否包含内部信息或未授权承诺。",
        "每项事实有记录依据，回复包含下一步和跟进人。未确认的原因不对外断言。",
        "涉及赔偿、退款、账号操作或信息不一致时交给负责人。"),
    "general": (
        "确认材料来源、允许的用途和缺项，先定义能检查的完成条件。",
        "依据可用材料制作交付物初稿，把推断、缺口和已核实事实分开。",
        "逐条对照验收标准，附上依据和未通过项，交给验收人。",
        "每项交付物能对应一个验收条件和一份可检查的证据。",
        "超出授权范围、缺关键依据或需要对外操作时交给负责人。"),
}


def known(value):
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"[\W_]+", "", normalized) not in PLACEHOLDERS


def design_task(task: dict, template: str = "auto") -> dict:
    if not isinstance(task, dict) or task.keys() - QUESTIONS.keys() - {"effect"}:
        raise ValueError("只接受 goal、inputs、deliverable、acceptance、owner、stop_when、effect。")
    if any(not isinstance(v, str) or len(v) > 1000 for v in task.values()):
        raise ValueError("每个字段需为 1000 字以内的字符串。")
    fields = {k: task.get(k, "").strip() for k in QUESTIONS}
    if not known(fields["goal"]):
        raise ValueError("请提供具体目标 goal。")
    effect = task.get("effect", "unknown")
    if effect not in EFFECTS:
        raise ValueError("effect 可填 unknown、draft、publish 或 change_data。")
    if template == "auto":
        goal = fields["goal"]
        if re.search(r"复测|压测|接口测试|benchmark|回归测试", goal, re.I):
            template = "api_retest"
        elif re.search(r"投诉|客服|工单|客户反馈", goal):
            template = "support"
        else:
            template = "general"
    if template not in TEMPLATES:
        raise ValueError("模板应为 auto、api_retest、support 或 general。")
    missing = [dict(field=k, question=q) for k, q in QUESTIONS.items() if not known(fields[k])]
    if effect == "unknown":
        missing.append(dict(field="effect", question="只交草稿，还是要发布或修改数据？"))
    if effect in {"publish", "change_data"}:
        decision = "human_review"
        next_step = "如有缺项，先补齐。外部操作须交负责人单独确认。本工具不执行操作，也不授予权限。"
    elif missing:
        decision = "clarify"
        next_step = "向委托人确认缺项后再检查，未明确的内容不要代填。"
    else:
        decision = "draft_only"
        next_step = "可先起草，由负责人按标准验收。不得据此发布或改动外部数据。"
    steps = TEMPLATES[template]
    card = [f"## {fields['goal']}"]
    card += [f"- {LABELS[key]}　{value if known(value) else '待确认'}"
             for key, value in fields.items() if key != "goal"]
    card.extend([f"- 操作范围　{EFFECTS[effect]}", "", "### 建议步骤（待核对）", ""])
    card.extend(f"{n}. {step}" for n, step in enumerate(steps[:3], 1))
    card.extend(["", f"**交接**　{next_step}"])
    return dict(decision=decision, missing=missing, next_step=next_step, template=template,
                work_order="\n".join(card), suggested_checks={"acceptance": steps[3], "stop_when": steps[4]},
                limit="仅检查字段、常见占位词和声明的动作，无法验证填报真实性、文字质量或实际授权。")


def main():
    parser = argparse.ArgumentParser(description="把任务整理成可交接的任务卡")
    item = parser.add_mutually_exclusive_group()
    item.add_argument("file", type=Path, nargs="?")
    item.add_argument("--goal", help="只有目标时，先生成补问清单")
    parser.add_argument("--template", default="auto", choices=["auto", *TEMPLATES])
    args = parser.parse_args()
    try:
        task = {"goal": args.goal} if args.goal else json.loads(
            args.file.read_text(encoding="utf-8") if args.file else sys.stdin.read())
        print(json.dumps(design_task(task, args.template), indent=2, ensure_ascii=False))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
