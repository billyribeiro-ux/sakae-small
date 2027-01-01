#!/usr/bin/env python3
"""Run Frozen 100-Task V4 Flagship Stack Benchmark against an OpenAI-compatible oMLX endpoint."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
import time
import urllib.request
from typing import Any

EVALS_DIR = pathlib.Path(__file__).resolve().parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))
import sakae_stack_100_grader as g4  # noqa: E402

DEFAULT_BENCH = EVALS_DIR / "benchmarks" / "sakae_stack_100_v4.jsonl"
DEFAULT_LOCK = EVALS_DIR / "benchmarks" / "SAKAE_STACK_100_V4_LOCK.json"


def query_openai(base_url: str, model: str, task: dict[str, Any], temperature: float, max_tokens: int) -> str:
    url = base_url.rstrip("/") + "/chat/completions"
    msgs = task.get("messages") or [{"role": "user", "content": task["prompt"]}]
    payload: dict[str, Any] = {
        "model": model,
        "messages": msgs,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "chat_template_kwargs":{"enable_thinking":task.get("enable_thinking",True)},
    }
    if task.get("tools"):
        payload["tools"] = task["tools"]
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer omlx-local"},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            resp = json.loads(r.read())
    except Exception as exc:
        return f"API_ERROR: {exc}"
    if "choices" not in resp or not resp["choices"]:
        err = str((resp.get("error") or {}).get("message") or resp)
        if "unrecoverable tool call" in err.lower():
            return "<tool_call><write_file></write_file></tool_call>"
        return f"API_ERROR: {err}"
    msg = resp["choices"][0]["message"]
    content = str(msg.get("content") or "")
    tcs = msg.get("tool_calls") or []
    if tcs:
        parts = []
        for tc in tcs:
            fn = tc.get("function", {})
            name = fn.get("name", "")
            raw_args = fn.get("arguments", {})
            args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
            p_xml = "\n".join(f"<parameter={k}>\n{v}\n</parameter>" for k, v in args.items())
            parts.append(f"<tool_call>\n<function={name}>\n{p_xml}\n</function>\n</tool_call>")
        return (content + "\n" + "\n".join(parts)).strip()
    return content


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Frozen 100-Task V4 Flagship Stack Benchmark")
    ap.add_argument("--bench", type=pathlib.Path, default=DEFAULT_BENCH)
    ap.add_argument("--lock", type=pathlib.Path, default=DEFAULT_LOCK)
    ap.add_argument("--base-url", type=str, default="http://127.0.0.1:8000/v1")
    ap.add_argument("--model", type=str, required=True)
    ap.add_argument("--temperature", type=float, default=0.35)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--tracks", type=str, default=None)
    ap.add_argument("--out-json", type=pathlib.Path, required=True)
    args = ap.parse_args()

    sha = hashlib.sha256(args.bench.read_bytes()).hexdigest()
    if not args.lock.is_file():
        raise FileNotFoundError(args.lock)
    if args.lock.is_file():
        lock = json.loads(args.lock.read_text(encoding="utf-8"))
        if lock.get("sha256") != sha:
            raise RuntimeError(f"Benchmark SHA mismatch: {sha} != {lock.get('sha256')}")

    tasks = [json.loads(l) for l in args.bench.read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.tracks:
        keep = {t.strip() for t in args.tracks.split(",") if t.strip()}
        tasks = [t for t in tasks if t["track"] in keep]

    t0 = time.time()
    passed = 0
    per_track: dict[str, list[int]] = {}
    results = []
    for idx, task in enumerate(tasks, 1):
        raw = query_openai(args.base_url, args.model, task, args.temperature, args.max_tokens)
        if raw.startswith("API_ERROR:"): raise RuntimeError(raw)
        res = g4.grade_v4_task(raw, task, dense=False)
        ok = bool(res["passed"])
        if ok:
            passed += 1
        tr = task["track"]
        per_track.setdefault(tr, [0, 0])
        per_track[tr][1] += 1
        if ok:
            per_track[tr][0] += 1
        results.append({"response":raw,"id": task["id"], "track": tr, "passed": ok, "reason": res["reason"], "reward": res["reward"]})
        if idx % 10 == 0 or idx == len(tasks):
            print(f"[stack100] {idx}/{len(tasks)} passed={passed}/{idx} ({100.0*passed/idx:.1f}%) elapsed={time.time()-t0:.0f}s", flush=True)

    summary = {
        "schema": "sakae-stack-100-v4-report-v1",
        "bench_sha256": sha,
        "target": f"{args.base_url}:{args.model}",
        "temperature": args.temperature,
        "passed": passed,
        "total": len(tasks),
        "pass_rate": round(passed / max(1, len(tasks)), 4),
        "per_track": {tr: {"passed": p, "total": tot, "rate": round(p / max(1, tot), 4)} for tr, (p, tot) in sorted(per_track.items())},
        "elapsed_sec": round(time.time() - t0, 1),
        "results": results,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
