import contextlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from hehan_benchmark import benchmark as bench

SKILL = Path(__file__).resolve().parents[1] / "skills/hehan-api-benchmark"
BASE = "https://api.example.com/v1/"
LIVE = ["--live", "--base-url", BASE, "--model", "model-x", "--count", "3"]


class MetricsTests(unittest.TestCase):
    def test_example(self):
        rows = json.loads((SKILL / "scripts/samples.json").read_text(encoding="utf-8"))
        result = bench.summarize_benchmark(rows)
        self.assertEqual(result["success_rate"], 0.75)
        self.assertEqual(result["ttft_ms"], {"n": 3, "p50": 260, "p95": 390, "p99": 390})
        self.assertEqual(result["completion_tokens"], {"n": 2, "sum": 30})
        self.assertEqual(result["errors"], {"http_429": 1})
        self.assertEqual(result["end_to_end_output_tokens_per_second"], 16.667)

    def test_nearest_rank_and_missing(self):
        rows = [{"ok": True, "latency_ms": i} for i in range(100, 0, -1)]
        result = bench.summarize_benchmark(rows)
        self.assertEqual(result["latency_ms"], {"n": 100, "p50": 50, "p95": 95, "p99": 99})
        self.assertIsNone(result["ttft_ms"]["p50"])
        self.assertIsNone(result["prompt_tokens"]["sum"])
        self.assertIsNone(result["end_to_end_output_tokens_per_second"])

    def test_all_failed(self):
        result = bench.summarize_benchmark([{"ok": False, "latency_ms": 200, "error": "private"}])
        self.assertEqual(result["success_rate"], 0)
        self.assertEqual(result["errors"], {"other": 1})
        self.assertIsNone(result["latency_ms"]["p99"])
        self.assertNotIn("private", str(result))

    def test_bad_measurements(self):
        good = {"ok": True, "latency_ms": 10}
        for rows in ([], [good] * 10001, [None], [{}], [dict(good, ok=1)],
                     [dict(good, ttft_ms=11)], [dict(good, latency_ms=float("nan"))],
                     [dict(good, completion_tokens=-1)], [dict(good, prompt="private")]):
            with self.assertRaises(ValueError):
                bench.summarize_benchmark(rows)


class ProbeTests(unittest.TestCase):
    def cli(self, args, key="dummy"):
        output = io.StringIO()
        with (patch.object(sys, "argv", ["benchmark.py", *args]),
              patch.dict(os.environ, HEHAN_BENCHMARK_API_KEY=key),
              contextlib.redirect_stdout(output), contextlib.redirect_stderr(output)):
            try:
                bench.main()
            except SystemExit as exc:
                return exc.code, output.getvalue()
        return 0, output.getvalue()

    @patch.object(bench, "HTTPSConnection")
    def test_offline_or_invalid_settings_do_not_connect(self, connect):
        self.assertEqual(json.loads(self.cli([])[1])["mode"], "demo")
        for url in ("http://example.com", "https://a:b@example.com", BASE + "?key=sensitive",
                    BASE + "#secret", "https://bad host"):
            self.assertNotEqual(self.cli(["--live", "--base-url", url, "--model", "m"])[0], 0)
        self.assertNotEqual(self.cli(LIVE[1:])[0], 0)
        self.assertNotEqual(self.cli(LIVE, key="")[0], 0)
        self.assertNotEqual(self.cli(LIVE[:-1] + ["6"])[0], 0)
        self.assertNotIn("sensitive", self.cli(["--key", "sensitive"])[1])
        connect.assert_not_called()

    @patch.object(bench, "HTTPSConnection")
    def test_stream_and_usage(self, connect):
        response = connect.return_value.getresponse.return_value
        response.status = 200
        stream = io.BytesIO(
            b'data: {"choices":[{"delta":{"role":"assistant"}}]}\n'
            b'data: {"choices":[{"delta":{"content":"private"}}]}\n'
            b'data: {"choices":[],"usage":{"prompt_tokens":20,"completion_tokens":3}}\n'
            b'data: [DONE]\n'
        )
        response.readline.side_effect = stream.readline
        with patch.object(bench.time, "monotonic", side_effect=[0, .01, .05, .1, .2, .3, .4]):
            status, raw = self.cli(LIVE[:-1] + ["1", "--request-usage"])
        self.assertEqual(status, 0)
        self.assertEqual(connect.return_value.request.call_args.args, ("POST", "/v1/chat/completions"))
        self.assertNotIn("dummy", raw)
        self.assertNotIn("private", raw)
        self.assertNotIn("Count from", raw)
        self.assertEqual(json.loads(raw)["samples"], [
            {"ok": True, "ttft_ms": 100, "latency_ms": 400, "prompt_tokens": 20, "completion_tokens": 3}
        ])

    @patch.object(bench, "HTTPSConnection")
    def test_redirect_and_limit_stop_without_retry(self, connect):
        for code in (302, 429):
            connect.reset_mock()
            connect.return_value.getresponse.return_value.status = code
            status, raw = self.cli(LIVE)
            self.assertEqual(status, 1)
            self.assertEqual(json.loads(raw)["summary"]["errors"], {f"http_{code}": 1})
            self.assertEqual(connect.return_value.request.call_count, 1)

    @patch.object(bench, "HTTPSConnection")
    def test_incomplete_error_and_timeout(self, connect):
        response = connect.return_value.getresponse.return_value
        response.status = 200
        for data, reason in ((b'data: {"choices":[{"delta":{"content":"private"}}]}\n', "incomplete"),
                             (b'data: {"error":"private"}\n', "stream"),
                             (b'data: [DONE]\n', "incomplete"), (b"data: private\n", "invalid_response")):
            response.readline.side_effect = io.BytesIO(data).readline
            status, raw = self.cli(LIVE)
            self.assertEqual(status, 1)
            self.assertNotIn("private", raw)
            self.assertEqual(json.loads(raw)["summary"]["errors"], {reason: 1})
        response.readline.side_effect = TimeoutError("private")
        status, raw = self.cli(LIVE)
        self.assertEqual(status, 1)
        self.assertNotIn("private", raw)
        self.assertEqual(json.loads(raw)["summary"]["errors"], {"timeout": 1})
