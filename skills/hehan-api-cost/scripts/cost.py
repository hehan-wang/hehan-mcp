"""Offline comparison of token costs under a common workload."""
import argparse
from decimal import Decimal, localcontext
import json
from pathlib import Path
import re
import sys


_WORKLOAD = {
    "currency", "days", "daily_requests", "dau", "requests_per_user",
    "input_tokens", "output_tokens", "models",
}
_MODEL = {
    "name", "input_per_million", "output_per_million", "cache_hit_rate",
    "cached_input_per_million", "cache_write_rate", "cache_write_per_million",
    "traffic_share",
}


def _fields(data, allowed, label):
    if not isinstance(data, dict):
        raise ValueError(f"{label} 必须为对象")
    if data.keys() - allowed:
        raise ValueError(f"{label} 有未知字段，请核对拼写和计价单位")


def _number(data, key, *, maximum=10**15, positive=False):
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError(f"{key} 必须提供数字")
    if not 0 <= value <= maximum or (positive and not value):
        raise ValueError(f"{key} 必须{'大于' if positive else '大于等于'} 0 且不超过 {maximum}")
    return Decimal(str(value))


def _model(model, seen, inputs, outputs, routed):
    _fields(model, _MODEL, "models[]")
    name = model.get("name")
    if not isinstance(name, str) or not name.strip() or name.strip() in seen:
        raise ValueError("每个方案需有唯一且非空的 name")
    name = name.strip()
    seen.add(name)
    price = _number(model, "input_per_million")
    out_price = _number(model, "output_per_million")
    read = _number(model, "cache_hit_rate", maximum=1) if "cache_hit_rate" in model else Decimal(0)
    write = _number(model, "cache_write_rate", maximum=1) if "cache_write_rate" in model else Decimal(0)
    if read + write > 1:
        raise ValueError("缓存命中与写入占比之和不能超过 1")
    read_price = (_number(model, "cached_input_per_million")
                  if read or "cached_input_per_million" in model else price)
    write_price = (_number(model, "cache_write_per_million")
                   if write or "cache_write_per_million" in model else price)
    share = _number(model, "traffic_share", maximum=1) if routed else None
    parts = {
        "uncached_input": inputs * (1 - read - write) * price / 1_000_000,
        "cache_read": inputs * read * read_price / 1_000_000,
        "cache_write": inputs * write * write_price / 1_000_000,
        "output": outputs * out_price / 1_000_000,
    }
    no_cache = (inputs * price + outputs * out_price) / 1_000_000
    return name, parts, no_cache, share


def calculate_cost(scenario: dict) -> dict:
    """Compare full-traffic alternatives. Optional shares add a mixed-routing estimate."""
    _fields(scenario, _WORKLOAD, "scenario")
    currency = scenario.get("currency")
    if not isinstance(currency, str) or not re.fullmatch("[A-Z]{3}", currency):
        raise ValueError("currency 请使用 CNY、USD 等三位大写代码")
    days = scenario.get("days", 30)
    if type(days) is not int or not 1 <= days <= 31:
        raise ValueError("days 应为 1 至 31 的整数")
    models = scenario.get("models")
    if not isinstance(models, list) or not 1 <= len(models) <= 100:
        raise ValueError("models 请提供 1 至 100 种方案")
    with localcontext() as ctx:
        ctx.prec = 80
        per_user = None
        if "daily_requests" in scenario:
            if "dau" in scenario or "requests_per_user" in scenario:
                raise ValueError("daily_requests 与 dau、requests_per_user 两套口径只能选一套")
            daily = _number(scenario, "daily_requests", positive=True)
        else:
            per_user = _number(scenario, "requests_per_user", positive=True)
            daily = _number(scenario, "dau", positive=True) * per_user
        inputs = _number(scenario, "input_tokens")
        outputs = _number(scenario, "output_tokens")
        requests = daily * days
        result = {
            "currency": currency, "days": days, "daily_requests": float(daily),
            "monthly_requests": float(requests),
            "monthly_input_tokens": float(inputs * requests),
            "monthly_output_tokens": float(outputs * requests),
            "models": [],
            "note": "各模型按同一批全部请求独立估算，请勿相加。混合路由另列。仅含所填 Token 费用，非正式报价。",
        }

        def totals(unit):
            values = {
                "cost_per_request": float(unit),
                "daily_cost": float(unit * daily),
                "monthly_cost": float(unit * requests),
            }
            if per_user is not None:
                values["cost_per_active_user_day"] = float(unit * per_user)
            return values

        routed = any(isinstance(m, dict) and "traffic_share" in m for m in models)
        seen = set()
        combined = total_share = Decimal(0)
        for model in models:
            name, parts, no_cache, share = _model(model, seen, inputs, outputs, routed)
            unit = sum(parts.values())
            entry = {
                "name": name, **totals(unit),
                "monthly_breakdown": {key: float(value * requests) for key, value in parts.items()},
                "monthly_cost_without_cache": float(no_cache * requests),
                "monthly_cache_savings": float((no_cache - unit) * requests),
            }
            if routed:
                combined += unit * share
                total_share += share
                entry["traffic_share"] = float(share)
            result["models"].append(entry)
        if routed:
            if total_share != 1:
                raise ValueError("各模型 traffic_share 之和必须为 1")
            result["routing"] = totals(combined)
        return result


def main():
    parser = argparse.ArgumentParser(description="按用户提供的每百万 Token 价格估算模型费用")
    parser.add_argument("file", nargs="?", default="-", help="JSON 文件路径，默认从标准输入读取")
    args = parser.parse_args()
    try:
        raw = sys.stdin.read() if args.file == "-" else Path(args.file).read_text(encoding="utf-8")
        print(json.dumps(calculate_cost(json.loads(raw)), ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
