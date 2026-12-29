"""Offline presales checklist. No customer file, account or outbound message is created."""
import argparse
import json
from pathlib import Path
import re
import sys

CHECKS = {
    "coding": "用真实仓库的脱敏任务验证工具调用、长上下文和补丁能否通过测试。",
    "chat": "验证多轮对话、首字延迟、流式输出和高峰成功率。",
    "distillation": "先核实模型条款和数据使用范围，再验证样本质量、批量吞吐和单位成本。",
    "relay": "先核实转供范围，再验证接口兼容性、峰值并发、限流和计量。",
    "other": "由售前确认业务细节，和客户约定可复现的测试样例与通过条件。",
}
ALIASES = {"编程": "coding", "聊天": "chat", "蒸馏": "distillation", "中转": "relay", "其他": "other"}
STATUSES = {"not_started", "testing", "failed", "passed", "unknown"}
UNITS = {"tokens", "requests"}
PERIODS = {"day", "month"}


def fields(obj, allowed, where):
    if not isinstance(obj, dict) or set(obj) - allowed:
        raise ValueError(f"{where} 应为对象，且只能填写 {', '.join(sorted(allowed))}")


def text(value, key):
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > 120 or not value.isprintable():
        raise ValueError(f"{key} 需为不超过 120 字的单行文本")
    return value.strip()


def scenario(value):
    val = text(value, "scenario").lower()
    val = ALIASES.get(val, val)
    if val and val not in CHECKS:
        raise ValueError("scenario 支持 coding、chat、distillation、relay、other；未知时留空")
    return val


def volume(row):
    amount = row.get("usage")
    if amount is not None and (type(amount) is not int or amount <= 0):
        raise ValueError("usage 需为正整数；无估算时留空，不能填 0")
    unit = text(row.get("unit"), "unit")
    period = text(row.get("period"), "period")
    if (unit and unit not in UNITS) or (period and period not in PERIODS):
        raise ValueError("unit 用 tokens 或 requests，period 用 day 或 month")
    return amount, unit, period


def routes(rules):
    if rules is None:
        return {}
    fields(rules, {"routes"}, "rules")
    if not isinstance(rules.get("routes"), list):
        raise ValueError("rules.routes 应为列表")
    index = {}
    for route in rules["routes"]:
        fields(route, {"scenario", "model", "group", "unit", "period", "tiers"}, "route")
        key = scenario(route.get("scenario")), text(route.get("model"), "model")
        group = text(route.get("group"), "group")
        _, unit, period = volume(route)
        if not all((*key, group, unit, period)) or key in index:
            raise ValueError("每条规则需明确场景、模型、分组、单位和周期，同一场景与模型不能重复")
        tiers = route.get("tiers")
        if not isinstance(tiers, list) or not tiers:
            raise ValueError("tiers 应为非空列表")
        last = -1
        for tier in tiers:
            fields(tier, {"min", "name", "price"}, "tier")
            low = tier.get("min")
            if type(low) is not int or low <= last or not text(tier.get("name"), "name"):
                raise ValueError("阶梯需包含名称和严格递增的非负整数下限")
            text(tier.get("price"), "price")
            last = low
        index[key] = route
    return index


def match_route(row, index):
    route = index.get((row["scenario"], row["name"]))
    if not route:
        return {"review": "未匹配本地规则，人工核实平台分组与阶梯。"}
    result = {"group": route["group"]}
    if row["usage"] is None or any(row[k] != route[k] for k in ("unit", "period")):
        result["review"] = f"需核对用量口径 {route['unit']}/{route['period']}，暂不选档。"
        return result
    for tier in reversed(route["tiers"]):
        if row["usage"] >= tier["min"]:
            result["tier"] = tier["name"]
            if tier.get("price"):
                result["reference_price"] = tier["price"]
            result["review"] = "内部候选，需商务核实有效期、计费口径及可对外报价。"
            return result
    result["review"] = "未达到最低档，人工核价。"
    return result


def next_step(rows, questions):
    if questions:
        intro = "价格要按具体模型和用量核算。" if not rows else ""
        return "intake", intro + " ".join(questions), ["合并本轮补充的信息，只追问仍缺的项目。"]
    statuses = {row["test_status"] for row in rows}
    if "failed" in statuses:
        return "retest", "没通过的模型具体卡在哪一步？方便提供脱敏样例、报错和预期结果吗？这些信息方便定位问题和安排复测。", [
            "定位未通过项，核对分组及测试条件，记录修复措施并复测。已通过项无需重复测。"]
    if "unknown" in statuses:
        return "confirm_test", "想确认一下，之前的测试目前进展如何？哪些模型已经通过，还有哪些需要我们协助？", [
            "先核对已有测试记录和账号，更新各模型状态，避免重复开通。"]
    if "not_started" in statuses:
        return "arrange_test", "了解了，分组和阶梯报价需要按各模型用量核对。您想什么时候开始测试？最希望验证哪些指标？", [
            "售前核对分组、阶梯和适用条款，确认测试模型、样例及通过标准。",
            "检查可复用账号；如需新开，由有权限的同事在后台开通测试账号，设置额度、限速和有效期，通过安全渠道交付。",
            "实际开通并开始测试后再标记 testing，按模型跟进结果。"]
    if "testing" in statuses:
        return "testing", "还在测试的模型，效果和稳定性符合预期吗？如有问题可以发脱敏样例，我们一起排查。", [
            "记录每个模型的测试结果，等待客户明确反馈，未反馈不能推定通过。"]
    return "contract", "感谢确认测试通过。方便对接一下贵方的商务同事吗？接下来可以核对用量、报价和合同条款。", [
        "附上逐模型测试结论，由商务复核分组、报价及生效条件。",
        "核对合同主体、计费周期、结算与开票要求，提交合同审核。"]


def plan_presales(case: dict, rules: dict | None = None) -> dict:
    """Normalize the cumulative case, suggest the next reply, and separate internal notes."""
    fields(case, {"scenario", "models", "test_status"}, "case")
    default = scenario(case.get("scenario"))
    status = text(case.get("test_status"), "test_status") or "not_started"
    if status not in STATUSES:
        raise ValueError("test_status 不受支持")
    models = case.get("models", [])
    if not isinstance(models, list) or len(models) > 100:
        raise ValueError("models 应为最多 100 项的列表")
    index = routes(rules)
    missing, rows, seen = [], [], set()
    if not models:
        if not default:
            missing.append("scenario")
        missing.extend(["models", "usage_by_model"])
    for n, model in enumerate(models):
        fields(model, {"scenario", "name", "usage", "unit", "period", "test_status"}, "model")
        name = text(model.get("name"), "name")
        if name.casefold() in {"待定", "未知", "不确定", "未定", "待确认", "unknown", "tbd"}:
            name = ""
        if name and (not re.fullmatch(r"[\w ./+:()-]+", name) or "://" in name
                     or re.search(r"(?i)(?:\bsk-|\bbearer\s|\bauthorization\s*:|\bapi[_ -]?key\b)", name)):
            raise ValueError("name 仅填模型名，请勿提供密钥、网址或联系信息")
        use = scenario(model.get("scenario")) or default
        if name and use and (use, name) in seen:
            raise ValueError("同一场景内同一模型只填一次，请先核对用量")
        seen.add((use, name))
        # A new line item cannot inherit a blanket "passed" from an earlier test.
        fallback = "unknown" if len(models) > 1 and status == "passed" else status
        state = text(model.get("test_status"), "test_status") or fallback
        if state not in STATUSES:
            raise ValueError("test_status 不受支持")
        amount, unit, period = volume(model)
        row = dict(name=name, scenario=use, usage=amount, unit=unit, period=period, test_status=state)
        for field in ("scenario", "name", "usage", "unit", "period"):
            if not row[field]:
                missing.append(f"models[{n}].{field}")
        row["check"] = CHECKS.get(use, "先确认场景。")
        row.update(match_route(row, index))
        rows.append(row)
    questions = []
    if not rows:
        if not default:
            questions.append("您主要用在什么场景，比如编程、聊天、蒸馏还是中转？")
        questions.extend(["计划使用哪些模型和版本？", "每个模型预计每天或每月大概多少 tokens 或请求次数？估算即可。"])
    else:
        for n, row in enumerate(rows):
            label = row["name"] or f"第 {n + 1} 个模型"
            if row['name'] and sum(m['name'] == row['name'] for m in rows) > 1:
                label += f"（{row['scenario'] or '场景待确认'}）"
            need = [title for key, title in (("name", "具体名称和版本"), ("scenario", "使用场景"),
                    ("usage", "预计用量"), ("unit", "单位（tokens 或请求次数）"), ("period", "周期（每天或每月）")) if not row[key]]
            if need:
                if need == ["预计用量", "单位（tokens 或请求次数）", "周期（每天或每月）"]:
                    questions.append(f"{label} 每天或每月大概会用多少 tokens 或请求次数？估算即可。")
                else:
                    questions.append(f"方便补充一下 {label} 的{'、'.join(need)}吗？")
    stage, reply, actions = next_step(rows, questions)
    internal = dict(models=rows, next_actions=actions,
                    notice="仅供内部复核，未发消息、报价、开通账号或提交合同。")
    if stage != "intake":
        # Keep handoffs usable outside chat. No credentials, identities or private rates.
        headings = {"arrange_test": "测试账号申请草稿", "confirm_test": "测试进度核对单",
                    "testing": "试用跟进单", "retest": "问题复测单", "contract": "商务合同交接草稿"}
        statuses = {"not_started": "待测", "unknown": "待核实", "testing": "测试中",
                    "failed": "未通过", "passed": "已通过"}
        lines = [headings[stage]]
        for row in rows:
            lines.append(f"- {row['name']}（{row['scenario']}）　{row['usage']:,} {row['unit']}/{row['period']}"
                         f"　{row.get('group', '分组待核')} · {row.get('tier', '档位待核')}　{statuses[row['test_status']]}")
            if row["test_status"] != "passed":
                lines.append("  建议验证　" + row["check"])
        if stage == "contract":
            lines.append("待商务核对　测试确认记录、合同主体、价格与有效期、账期及开票要求。")
        elif stage == "arrange_test":
            lines.append("开通前填写　测试负责人 ___　复用账号或新开 ___　额度 ___　限速 ___　到期日 ___　通过标准 ___")
        else:
            lines.append("跟进时填写　脱敏样例编号 ___　预期与实际 ___　负责人 ___　下次确认时间 ___")
        internal["handoff"] = "\n".join(lines)
    return dict(stage=stage, missing=missing, customer_reply=reply, internal=internal)


def main():
    parser = argparse.ArgumentParser(description="从 JSON 生成脱敏售前沟通草稿及内部交接清单")
    parser.add_argument("case", nargs="?", default="-", help="JSON 文件路径，默认从 stdin 读取")
    parser.add_argument("--rules", type=Path, help="可选本地分组及阶梯配置")
    args = parser.parse_args()
    try:
        case = json.load(sys.stdin) if args.case == "-" else json.loads(Path(args.case).read_text(encoding="utf-8"))
        rules = json.loads(args.rules.read_text(encoding="utf-8")) if args.rules else None
        if args.rules and not isinstance(rules, dict):
            raise ValueError("售前规则必须是 JSON 对象。")
        result = plan_presales(case, rules)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
