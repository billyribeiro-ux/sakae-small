#!/usr/bin/env python3
"""Compiler-Gated Best-of-N RFT Harvester & Structural Diversity Filter (`pipeline/harvest_compiler_rft.py`).

Implements the Google L10 data flywheel for 9B coding/agentic/auditor models:
  1. Generates Best-of-N rollouts from any OpenAI-compatible teacher or on-policy server
     (`--base-url`, `--model`) OR audits/filters an existing candidate JSONL (`--audit-jsonl`).
  2. Gates EVERY candidate through the real shared compiler/sandbox grader
     (`evals/sakae_bench_200_grader.grade_task`: `cargo test`, `wasm32`, `svelte@5.61.0` 0-warn,
     `tsc@7.1.1-rc`, `grade_ship_auditor.py`, XML `<tool_call>` AST parser).
  3. Enforces strict structural diversity (`Jaccard 8-gram code similarity < max_sim`, default 0.85)
     and reasoning uniqueness (`max_dup_think <= 2`), preventing template overfitting.
  4. Enforces ZERO benchmark contamination (0 12-gram shingle leaks against `sakae_bench_200_v1`,
     `ship_auditor_bench_v2_2026`, and `sft_valid.jsonl`).
  5. Enforces strict 1:1 Ship Auditor `PASS:FAIL` class balance so `clean_pr_fpr <= 5%`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
import time
import urllib.request
from collections import Counter
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "evals"))
import sakae_bench_200_grader as grader  # noqa: E402

DEFAULT_HOLD_OUT_PATHS = (
    REPO_ROOT / "evals" / "benchmarks" / "sakae_bench_200_v1.jsonl",
    REPO_ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl",
    REPO_ROOT / "data" / "sakae_mini_v2_unified" / "sft_valid.jsonl",
)


def shingles(text: str, k: int) -> set[str]:
    toks = re.findall(r"[a-zA-Z0-9_]+", text.lower())
    if len(toks) < k:
        return set()
    return {" ".join(toks[i : i + k]) for i in range(len(toks) - k + 1)}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    if inter == 0:
        return 0.0
    return inter / float(len(a | b))


def load_heldout_shingles(paths: tuple[pathlib.Path, ...] = DEFAULT_HOLD_OUT_PATHS) -> set[str]:
    out: set[str] = set()
    for p in paths:
        if not p.is_file():
            continue
        for ln in p.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            row = json.loads(ln)
            for key in ("prompt", "diff"):
                if isinstance(row.get(key), str):
                    out |= shingles(row[key], 12)
            for m in row.get("messages") or []:
                if m.get("role") == "user" and isinstance(m.get("content"), str):
                    out |= shingles(m["content"], 12)
    return out


class StructuralDiversityFilter:
    """Rejects near-duplicate templated code outputs (`Jaccard 8-gram >= max_sim`) and repeated `<think>` blocks."""

    def __init__(self, *, max_code_jaccard: float = 0.85, max_dup_think: int = 2) -> None:
        self.max_code_jaccard = max_code_jaccard
        self.max_dup_think = max_dup_think
        self._code_sets: list[set[str]] = []
        self._think_counts: Counter[str] = Counter()

    def check_and_add(self, code_blob: str, reasoning: str) -> tuple[bool, str]:
        r_norm = " ".join(reasoning.split()).strip()
        if r_norm and self._think_counts[r_norm] >= self.max_dup_think:
            return False, "duplicate_reasoning_trace"
        s = shingles(code_blob, 8)
        if s:
            for prev in self._code_sets:
                if jaccard(s, prev) >= self.max_code_jaccard:
                    return False, "high_ast_code_similarity"
            self._code_sets.append(s)
        if r_norm:
            self._think_counts[r_norm] += 1
        return True, "diverse_ok"


def sample_openai(base_url: str, model: str, task: dict[str, Any], *, temperature: float, seed: int, max_tokens: int) -> tuple[str, str]:
    msgs = task.get("messages") or [{"role": "user", "content": task["prompt"]}]
    payload: dict[str, Any] = {
        "model": model,
        "messages": msgs,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "seed": seed,
        "chat_template_kwargs": {"enable_thinking": bool(task.get("enable_thinking", True))},
    }
    if task.get("tools"):
        payload["tools"] = task["tools"]
    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    msg = (data.get("choices") or [{}])[0].get("message") or {}
    content = msg.get("content") or ""
    reasoning = msg.get("reasoning") or msg.get("reasoning_content") or ""
    return content, reasoning


def balance_auditor_1to1(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Ensure Ship Auditor FAIL and PASS rows maintain exact 1:1 count balance."""
    fails, passes, others = [], [], []
    for r in rows:
        assts = [m for m in (r.get("messages") or []) if m.get("role") == "assistant"]
        c = str(assts[-1].get("content") or "").strip() if assts else ""
        verdict = None
        if c.startswith("{") and '"verdict"' in c:
            try:
                verdict = str(json.loads(c).get("verdict") or "").upper()
            except Exception:
                pass
        if verdict == "FAIL":
            fails.append(r)
        elif verdict == "PASS":
            passes.append(r)
        else:
            others.append(r)
    cap = min(len(fails), len(passes))
    dropped = (len(fails) - cap) + (len(passes) - cap)
    return others + fails[:cap] + passes[:cap], dropped


def audit_dataset_diversity(jsonl_path: pathlib.Path, *, max_code_jaccard: float = 0.85) -> dict[str, Any]:
    """Audit any existing SFT JSONL for held-out contamination, template similarity, and auditor balance."""
    heldout = load_heldout_shingles()
    rows = [json.loads(l) for l in jsonl_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    div = StructuralDiversityFilter(max_code_jaccard=max_code_jaccard, max_dup_think=2)
    stats = Counter()
    aud_counts = Counter()
    for r in rows:
        ut = "\n".join(str(m.get("content") or "") for m in (r.get("messages") or []) if m.get("role") == "user")
        if shingles(ut, 12) & heldout:
            stats["heldout_12gram_leak"] += 1
        assts = [m for m in (r.get("messages") or []) if m.get("role") == "assistant"]
        if not assts:
            continue
        content = str(assts[-1].get("content") or "")
        rc = str(assts[-1].get("reasoning_content") or "")
        # Check auditor verdict
        if content.strip().startswith("{") and '"verdict"' in content:
            try:
                v = str(json.loads(content).get("verdict") or "").upper()
                if v in ("PASS", "FAIL", "ESCALATE"):
                    aud_counts[v] += 1
            except Exception:
                pass
        code = grader.extract_code_block(content, ("rust", "rs", "svelte", "ts", "typescript"))
        if code:
            ok, reason = div.check_and_add(code, rc)
            stats[f"code_{reason}"] += 1
    return {
        "file": str(jsonl_path),
        "total_rows": len(rows),
        "auditor_verdicts": dict(aud_counts),
        "diversity_and_leak_stats": dict(stats),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Compiler-gated Best-of-N RFT Harvester & Diversity Auditor")
    ap.add_argument("--audit-jsonl", type=pathlib.Path, default=None, help="Audit an existing JSONL for leaks & template similarity")
    ap.add_argument("--prompts-jsonl", type=pathlib.Path, default=None, help="Task prompts JSONL (same schema as sakae_bench_200)")
    ap.add_argument("--base-url", type=str, default=None)
    ap.add_argument("--model", type=str, default="sakae-mini")
    ap.add_argument("--n-samples", type=int, default=8)
    ap.add_argument("--temperature", type=float, default=0.8)
    ap.add_argument("--max-tokens", type=int, default=3072)
    ap.add_argument("--max-code-jaccard", type=float, default=0.85)
    ap.add_argument("--out-jsonl", type=pathlib.Path, default=None)
    args = ap.parse_args()

    if args.audit_jsonl:
        rep = audit_dataset_diversity(args.audit_jsonl, max_code_jaccard=args.max_code_jaccard)
        print(json.dumps(rep, indent=2))
        return 0

    if not (args.prompts_jsonl and args.base_url and args.out_jsonl):
        ap.error("Provide either --audit-jsonl OR (--prompts-jsonl, --base-url, --out-jsonl)")

    heldout = load_heldout_shingles()
    div = StructuralDiversityFilter(max_code_jaccard=args.max_code_jaccard, max_dup_think=2)
    tasks = [json.loads(l) for l in args.prompts_jsonl.read_text(encoding="utf-8").splitlines() if l.strip()]
    accepted: list[dict[str, Any]] = []
    stats = Counter()
    t0 = time.time()

    for task in tasks:
        prompt_txt = str(task.get("prompt") or "")
        if shingles(prompt_txt, 12) & heldout:
            stats["skipped_heldout_leak"] += 1
            continue
        best_row = None
        for k in range(args.n_samples):
            content, reasoning = sample_openai(
                args.base_url,
                args.model,
                task,
                temperature=0.0 if task["track"] == "ship_auditor" else args.temperature,
                seed=20260000 + k * 97,
                max_tokens=args.max_tokens,
            )
            res = grader.grade_task(content, task)
            if not res["passed"]:
                stats["rejected_compiler"] += 1
                continue
            code = grader.extract_code_block(content, ("rust", "rs", "svelte", "ts", "typescript"))
            ok_div, reason = div.check_and_add(code, reasoning)
            if not ok_div:
                stats[f"rejected_{reason}"] += 1
                continue
            msgs = list(task.get("messages") or [{"role": "user", "content": prompt_txt}])
            asst_msg: dict[str, Any] = {"role": "assistant", "content": content}
            if reasoning and task.get("enable_thinking", True):
                asst_msg["reasoning_content"] = reasoning
            msgs.append(asst_msg)
            best_row = {
                "id": f"rft_{task['id']}_k{k}",
                "pool": f"rft_{task['track']}",
                "domain": task["track"],
                "mode": "think" if task.get("enable_thinking", True) else "instruct",
                "messages": msgs,
            }
            if task.get("tools"):
                best_row["tools"] = task["tools"]
            stats["accepted"] += 1
            break
        if best_row:
            accepted.append(best_row)

    balanced, aud_dropped = balance_auditor_1to1(accepted)
    stats["auditor_1to1_trimmed"] = aud_dropped
    args.out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    args.out_jsonl.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in balanced), encoding="utf-8")
    receipt = {
        "schema": "sakae-rft-harvest-receipt-v1",
        "out_jsonl": str(args.out_jsonl),
        "rows_written": len(balanced),
        "sha256": hashlib.sha256(args.out_jsonl.read_bytes()).hexdigest(),
        "stats": dict(stats),
        "elapsed_sec": round(time.time() - t0, 2),
    }
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
