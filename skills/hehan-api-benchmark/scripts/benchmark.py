"""Offline metrics and a separate, explicit, low-volume local smoke test."""
import argparse
from collections import Counter
from http.client import HTTPException, HTTPSConnection
import json
import math
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

FIELDS = {"ok", "latency_ms", "ttft_ms", "prompt_tokens", "completion_tokens", "error"}
ERRORS = {"timeout", "connection", "stream", "invalid_response", "incomplete", "other"}


def _duration(value):
    return type(value) in (int, float) and 0 <= value <= 86_400_000


def _tokens(value):
    return type(value) is int and 0 <= value <= 10**12


def _percentiles(values):
    """Nearest rank. An empty set produces null, never a spurious zero."""
    ordered = sorted(values)
    return {"n": len(ordered), **{
        f"p{p}": ordered[math.ceil(len(ordered) * p / 100) - 1] if ordered else None
        for p in (50, 95, 99)
    }}


def summarize_benchmark(samples: list) -> dict:
    """Aggregate only sanitized measurements. No network, files or credentials."""
    if not isinstance(samples, list) or not 1 <= len(samples) <= 10_000:
        raise ValueError("请提交 1–10000 条脱敏样本。")
    latencies, first = [], []
    prompt, output = [], []
    output_ms = 0
    errors = Counter()
    for index, row in enumerate(samples, 1):
        if (not isinstance(row, dict) or row.keys() - FIELDS or type(row.get("ok")) is not bool
                or not _duration(row.get("latency_ms"))):
            raise ValueError(f"第 {index} 条需要布尔值 ok、非负 latency_ms，且只能使用约定字段。")
        duration = row["latency_ms"]
        ttft = row.get("ttft_ms")
        if ttft is not None and (not _duration(ttft) or ttft > duration):
            raise ValueError(f"第 {index} 条首字延迟必须在零和总延迟之间。")
        for name in ("prompt_tokens", "completion_tokens"):
            if row.get(name) is not None and not _tokens(row[name]):
                raise ValueError(f"第 {index} 条 Token 数需为非负整数。")
        error = row.get("error")
        if error is not None and (row["ok"] or not isinstance(error, str)):
            raise ValueError(f"第 {index} 条 error 只允许在失败时提供类别字符串。")
        if not row["ok"]:
            if error not in ERRORS and not re.fullmatch(r"http_[1-5][0-9]{2}", error or ""):
                error = "other"
            errors[error] += 1
            continue
        latencies.append(duration)
        if ttft is not None:
            first.append(ttft)
        if row.get("prompt_tokens") is not None:
            prompt.append(row["prompt_tokens"])
        if row.get("completion_tokens") is not None:
            output.append(row["completion_tokens"])
            output_ms += duration

    return {
        "requests": len(samples), "successes": len(latencies),
        "success_rate": round(len(latencies) / len(samples), 6), "errors": dict(errors),
        "latency_ms": _percentiles(latencies), "ttft_ms": _percentiles(first),
        "prompt_tokens": {"n": len(prompt), "sum": sum(prompt) if prompt else None},
        "completion_tokens": {"n": len(output), "sum": sum(output) if output else None},
        "end_to_end_output_tokens_per_second": (
            round(1000 * sum(output) / output_ms, 3) if output_ms else None
        ),
        "note": "延迟和用量只统计成功且有对应值的请求。小样本的尾延迟和成功率不能推算 SLA。",
    }


def _endpoint(base_url):
    if not base_url or not base_url.isascii() or re.search(r"[\s\\?#]", base_url):
        raise ValueError("请提供经授权的 HTTPS API 基础地址，不附带参数。")
    try:
        url = urlsplit(base_url)
        if (url.scheme != "https" or url.username is not None or not url.hostname
                or not re.fullmatch(r"[a-zA-Z0-9.-]+", url.hostname)
                or not re.fullmatch(r"[/a-zA-Z0-9._~-]*", url.path) or url.port == 0):
            raise ValueError
        return url.hostname, url.port, url.path.rstrip("/") + "/chat/completions"
    except ValueError:
        raise ValueError("基础地址须为 HTTPS，不含凭据。") from None


def _read_stream(response, started):
    # OpenAI-style SSE uses one JSON object per data: line.
    usage = {}
    ttft = None
    size = 0
    while True:
        if time.monotonic() - started > 45:
            raise TimeoutError
        line = response.readline(65_537)
        if not line:
            return {"ok": False, "error": "incomplete"}
        size += len(line)
        if size > 1_048_576 or len(line) > 65_536:
            return {"ok": False, "error": "invalid_response"}
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            if ttft is None:
                return {"ok": False, "error": "incomplete"}
            return {"ok": True, "ttft_ms": ttft, **usage}
        event = json.loads(data)
        if not isinstance(event, dict):
            return {"ok": False, "error": "invalid_response"}
        if event.get("error") is not None:
            return {"ok": False, "error": "stream"}
        if isinstance(event.get("usage"), dict):
            for name in ("prompt_tokens", "completion_tokens"):
                value = event["usage"].get(name)
                if _tokens(value):
                    usage[name] = value
        choices = event.get("choices")
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            delta = choices[0].get("delta")
            content = delta.get("content") if isinstance(delta, dict) else None
            if ttft is None and isinstance(content, str) and content.strip():
                ttft = round(1000 * (time.monotonic() - started), 3)


def _probe(endpoint, key, body):
    host, port, path = endpoint
    started = time.monotonic()
    conn = HTTPSConnection(host, port, timeout=15)
    try:
        conn.request("POST", path, body=body, headers={
            "Authorization": "Bearer " + key, "Content-Type": "application/json",
            "Accept": "text/event-stream",
        })
        response = conn.getresponse()
        if not 200 <= response.status < 300:
            sample = {"ok": False, "error": f"http_{response.status}"}
        else:
            sample = _read_stream(response, started)
    except TimeoutError:
        sample = {"ok": False, "error": "timeout"}
    except (OSError, HTTPException):
        sample = {"ok": False, "error": "connection"}
    except (ValueError, RecursionError):
        sample = {"ok": False, "error": "invalid_response"}
    finally:
        conn.close()
    sample["latency_ms"] = round(1000 * (time.monotonic() - started), 3)
    return sample


def _live(args):
    endpoint = _endpoint(args.base_url)
    if not args.model or not re.fullmatch(r"[a-zA-Z0-9._:/@-]{1,160}", args.model):
        raise ValueError("请填写模型 ID。")
    key = os.environ.get("HEHAN_BENCHMARK_API_KEY", "")
    if not re.fullmatch(r"[!-~]{1,4096}", key):
        raise ValueError("请在本地设置专用环境变量 HEHAN_BENCHMARK_API_KEY。")
    body = {"model": args.model, "stream": True, "max_tokens": 64,
            "messages": [{"role": "user", "content": "Count from 1 to 10 in English."}]}
    if args.request_usage:
        body["stream_options"] = {"include_usage": True}
    payload = json.dumps(body).encode()
    samples = []
    for _ in range(args.count):
        sample = _probe(endpoint, key, payload)
        samples.append(sample)
        if not sample["ok"]:
            break
    return samples


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Never quote unknown arguments: a caller might have pasted a credential.
        super().error("参数无效，请查看 --help。密钥只通过环境变量读取。")


def main():
    parser = _Parser(description="本地汇总或小规模串行流式测试", allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", action="store_true", help="使用虚构样本（默认）")
    mode.add_argument("--samples", type=Path, help="本地 JSON 样本数组")
    mode.add_argument("--live", action="store_true", help="向明确授权的地址发送真实付费请求")
    parser.add_argument("--base-url", help="如 https://example.com/v1")
    parser.add_argument("--model")
    parser.add_argument("--count", type=int, default=1, choices=range(1, 6))
    parser.add_argument("--request-usage", action="store_true", help="要求兼容服务返回流式用量")
    args = parser.parse_args()
    try:
        if args.live:
            samples = _live(args)
            report = {"mode": "live", "requested": args.count, "samples": samples}
        else:
            if args.base_url or args.model or args.request_usage or args.count != 1:
                parser.error("live only")
            path = args.samples or Path(__file__).with_name("samples.json")
            samples = json.loads(path.read_text(encoding="utf-8"))
            report = {"mode": "offline" if args.samples else "demo"}
        report["summary"] = summarize_benchmark(samples)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        raise SystemExit("无法读取样本，请检查文件和 JSON 格式。") from None
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.live and report["summary"]["errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
