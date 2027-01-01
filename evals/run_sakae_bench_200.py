#!/usr/bin/env python3
"""Runner for the Frozen 200-Task Compiler-Graded Benchmark (`evals/benchmarks/sakae_bench_200_v1.jsonl`).

Supports both:
  - Direct local MLX model directory (`--model-dir /path/to/mlx_model`)
  - OpenAI-compatible HTTP endpoint (`--base-url http://127.0.0.1:8000/v1 --model sakae-mini`)

Verifies the frozen SHA-256 lock before running, evaluates every task through
`sakae_bench_200_grader.grade_task`, and outputs per-track pass@1, clean_pr_fpr,
blocker_tpr, and exact statistical confidence intervals (Wilson 95% CI).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import sys
import time
import urllib.request
from collections import Counter
from typing import Any

EVALS_DIR = pathlib.Path(__file__).resolve().parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))
import sakae_bench_200_grader as grader  # noqa: E402

DEFAULT_BENCH = EVALS_DIR / "benchmarks" / "sakae_bench_200_v1.jsonl"
DEFAULT_LOCK = EVALS_DIR / "benchmarks" / "SAKAE_BENCH_200_LOCK.json"


def wilson_ci95(passed: int, total: int) -> tuple[float, float]:
    if total <= 0:
        return 0.0, 0.0
    z = 1.96
    p = passed / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2 * total)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total)) / denom
    return round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)


def verify_lock(bench_path: pathlib.Path, lock_path: pathlib.Path) -> str:
    actual = hashlib.sha256(bench_path.read_bytes()).hexdigest()
    if not lock_path.is_file():
        raise FileNotFoundError(lock_path)
    if lock_path.is_file():
        lock = json.loads(lock_path.read_text(encoding="utf-8"))
        expected = lock.get("sha256")
        if expected and actual != expected:
            raise RuntimeError(f"FROZEN BENCHMARK SHA-256 MISMATCH: {actual} != {expected}")
    return actual


class OpenAIClient:
    def __init__(self, base_url: str, model: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    def generate(self, task: dict[str, Any], *, temperature: float, max_tokens: int) -> str:
        msgs = task.get("messages") or [{"role": "user", "content": task["prompt"]}]
        enable_thinking = bool(task.get("enable_thinking", True))
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": msgs,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "seed": 42,
            "chat_template_kwargs": {"enable_thinking": enable_thinking},
        }
        if task.get("tools"):
            payload["tools"] = task["tools"]
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        content = msg.get("content") or ""
        tcs = msg.get("tool_calls") or []
        if tcs and "<tool_call>" not in content:
            # Re-wrap structured OpenAI tool_calls into canonical Qwen3.5 XML for uniform grading
            parts = []
            for tc in tcs:
                fn = tc.get("function") or {}
                raw_a = fn.get("arguments") or "{}"
                a = json.loads(raw_a) if isinstance(raw_a, str) else raw_a
                p_xml = "".join(f"<parameter={k}>\n{v}\n</parameter>\n" for k, v in (a.items() if isinstance(a, dict) else []))
                parts.append(f"<tool_call>\n<function={fn.get('name', '')}>\n{p_xml}</function>\n</tool_call>")
            content = "\n".join(parts)
        return content


class LocalMLXClient:
    def __init__(self, model_dir: str) -> None:
        import mlx_lm
        from mlx_lm.sample_utils import make_sampler

        self.mlx_lm = mlx_lm
        self.make_sampler = make_sampler
        self.model, self.tokenizer = mlx_lm.load(model_dir)

    def generate(self, task: dict[str, Any], *, temperature: float, max_tokens: int) -> str:
        msgs = task.get("messages") or [{"role": "user", "content": task["prompt"]}]
        enable_thinking = bool(task.get("enable_thinking", True))
        kw: dict[str, Any] = {"tokenize": False, "add_generation_prompt": True, "enable_thinking": enable_thinking}
        if task.get("tools"):
            kw["tools"] = task["tools"]
        prompt = self.tokenizer.apply_chat_template(msgs, **kw)
        sampler = self.make_sampler(temp=temperature, top_p=0.95 if temperature > 0 else 1.0, top_k=20 if temperature > 0 else 0)
        return self.mlx_lm.generate(self.model, self.tokenizer, prompt=prompt, max_tokens=max_tokens, sampler=sampler, verbose=False)


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Frozen 200-Task Compiler-Graded Benchmark")
    ap.add_argument("--bench", type=pathlib.Path, default=DEFAULT_BENCH)
    ap.add_argument("--lock", type=pathlib.Path, default=DEFAULT_LOCK)
    ap.add_argument("--model-dir", type=str, default=None)
    ap.add_argument("--base-url", type=str, default=None)
    ap.add_argument("--model", type=str, default="sakae-mini")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=3072)
    ap.add_argument("--tracks", type=str, default="", help="Optional comma-separated track filter")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out-json", type=pathlib.Path, required=True)
    args = ap.parse_args()

    sha = verify_lock(args.bench, args.lock)
    tasks = [json.loads(l) for l in args.bench.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.tracks:
        want = {x.strip() for x in args.tracks.split(",") if x.strip()}
        tasks = [t for t in tasks if t.get("track") in want]
    if args.limit > 0:
        tasks = tasks[: args.limit]

    if args.model_dir:
        client: Any = LocalMLXClient(args.model_dir)
        target = f"mlx:{args.model_dir}"
    elif args.base_url:
        client = OpenAIClient(args.base_url, args.model)
        target = f"{args.base_url}:{args.model}"
    else:
        raise ValueError("Provide either --model-dir or --base-url")

    t0 = time.time()
    track_pass = Counter()
    track_tot = Counter()
    aud_stats = Counter()
    results: list[dict[str, Any]] = []

    for idx, task in enumerate(tasks, 1):
        mt = 1024 if task["track"] in ("ship_auditor", "agentic_grounding") else args.max_tokens
        temp = 0.0 if task["track"] == "ship_auditor" else args.temperature
        raw = client.generate(task, temperature=temp, max_tokens=mt)
        res = grader.grade_task(raw, task)
        tr = task["track"]
        track_tot[tr] += 1
        if res["passed"]:
            track_pass[tr] += 1
        if tr == "ship_auditor":
            exp = task["expected_verdict"]
            aud_stats[f"exp_{exp}"] += 1
            if res["passed"]:
                aud_stats[f"ok_{exp}"] += 1
            elif res["reason"] == "clean_pr_false_positive":
                aud_stats["clean_fp"] += 1
        results.append({"response":raw,"id": task["id"], "track": tr, "passed": res["passed"], "reward": res["reward"], "reason": res["reason"]})
        if idx % 10 == 0 or idx == len(tasks):
            tot_ok = sum(track_pass.values())
            print(f"[bench200] {idx}/{len(tasks)} passed={tot_ok}/{idx} ({100*tot_ok/idx:.1f}%) elapsed={time.time()-t0:.0f}s", flush=True)

    tot_ok = sum(track_pass.values())
    tot_n = len(tasks)
    lo, hi = wilson_ci95(tot_ok, tot_n)
    per_track = {}
    for tr in sorted(track_tot):
        p, n = track_pass[tr], track_tot[tr]
        tlo, thi = wilson_ci95(p, n)
        per_track[tr] = {"passed": p, "total": n, "rate": round(p / max(1, n), 4), "ci95": [tlo, thi]}

    report = {
        "schema": "sakae-bench-200-report-v1",
        "bench_sha256": sha,
        "target": target,
        "temperature": args.temperature,
        "passed": tot_ok,
        "total": tot_n,
        "pass_rate": round(tot_ok / max(1, tot_n), 4),
        "ci95": [lo, hi],
        "per_track": per_track,
        "auditor_breakdown": dict(aud_stats),
        "elapsed_sec": round(time.time() - t0, 1),
        "results": results,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
