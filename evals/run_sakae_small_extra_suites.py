#!/usr/bin/env python3
"""Run the 3 real unabridged extra benchmark suites for Sakae Small (9B VLM):
  1. SAB70 Patch-to-Green local sandbox grader (`grade_sab70_local.py`)
  2. `eval_44` (22 holdout + 22 principal traps) via local `mlx_lm` (min_p=0.0) + `grade_44_eval.py`
  3. `arena_briefs_20` via local `mlx_lm` (min_p=0.0) + `visual_kinematics_verifier.verify_candidate`

Every suite writes raw JSONL transcripts and a deterministic summary JSON with
zero placeholder/hardcoded metrics and SAKAE_LOCK.json policy violation scanning.
"""
from __future__ import annotations

import argparse
import gc
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

FORGE_27B_ROOT = Path("/Users/billyribeiro/forge-27b-v1")
FORGE_GRADERS_DIR = FORGE_27B_ROOT / "v1" / "evals" / "graders"
EVAL_44_BUNDLE_PATH = FORGE_27B_ROOT / "v1" / "evals" / "benchmarks" / "eval_44_bundle_v2.jsonl"

FORGE_DESIGN_ROOT = Path("/Users/billyribeiro/forge-design-27b")
FORGE_DESIGN_EVALS = FORGE_DESIGN_ROOT / "evals"
FORGE_DESIGN_VERIFIERS = FORGE_DESIGN_ROOT / "verifiers"
ARENA_BRIEFS_20_PATH = FORGE_DESIGN_EVALS / "arena_briefs_20.jsonl"

for _p in (str(FORGE_DESIGN_EVALS), str(FORGE_DESIGN_VERIFIERS), str(FORGE_GRADERS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    import generate_dataset as gd  # noqa: E402
    from design_promotion_gate_v2 import (  # noqa: E402
        load_sakae_policy_lock,
        scan_outputs_against_sakae_lock,
    )
    from run_promotion_suite import SYSTEM_PROMPT as ARENA_SYSTEM_PROMPT, extract_files  # noqa: E402
    from visual_kinematics_verifier import verify_candidate  # noqa: E402
except ImportError:
    gd = None  # type: ignore[assignment]
    load_sakae_policy_lock = None  # type: ignore[assignment]
    scan_outputs_against_sakae_lock = None  # type: ignore[assignment]
    ARENA_SYSTEM_PROMPT = ""
    extract_files = None  # type: ignore[assignment]
    verify_candidate = None  # type: ignore[assignment]


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _load_mlx(model_dir: Path):
    import mlx.core as mx
    from mlx_lm import load as mlx_load

    model, tokenizer = mlx_load(str(model_dir))
    return mx, model, tokenizer


def _make_presence_penalty_processor(penalty: float):
    """Apply OpenAI-style presence penalty matching sakae_small_config.json."""
    import mlx.core as mx

    seen: set[int] = set()

    def _processor(tokens, logits):
        if tokens is not None and len(tokens) > 0:
            seen.add(int(tokens[-1].item()))
        if seen and penalty > 0.0:
            idx = mx.array(list(seen), dtype=mx.int32)
            logits = logits.at[:, idx].add(-penalty)
        return logits

    return _processor


def _generate_one(
    model,
    tokenizer,
    messages: list[dict[str, Any]],
    *,
    max_tokens: int,
    enable_thinking: bool,
) -> tuple[str, int, str]:
    from mlx_lm import generate as mlx_generate
    from mlx_lm.sample_utils import make_logits_processors, make_sampler

    prompt = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=enable_thinking,
    )
    if enable_thinking:
        sampler = make_sampler(temp=1.0, top_p=0.95, top_k=20, min_p=0.0)
        lp = make_logits_processors(repetition_penalty=1.0)
    else:
        # Locked instruct profile (trainer/sakae_small_config.json):
        # temp=0.7, top_p=0.8, top_k=20, min_p=0.0, presence_penalty=1.5, repetition_penalty=1.0
        sampler = make_sampler(temp=0.7, top_p=0.8, top_k=20, min_p=0.0)
        lp = list(make_logits_processors(repetition_penalty=1.0)) + [
            _make_presence_penalty_processor(1.5)
        ]

    out = mlx_generate(
        model,
        tokenizer,
        prompt=prompt,
        max_tokens=max_tokens,
        sampler=sampler,
        logits_processors=lp,
        verbose=False,
    )
    tok_count = len(tokenizer.encode(out))
    finish_reason = "length" if tok_count >= max_tokens - 2 else "stop"
    return out, tok_count, finish_reason


def _pct_to_frac(val: Any) -> float:
    f = float(val or 0.0)
    return round(f / 100.0, 4) if f > 1.0 else round(f, 4)


def run_sab70_patch_to_green(sab70_predictions: Path, out_dir: Path, workers: int) -> dict[str, Any]:
    out_json = out_dir / "sab70_patch_to_green_report.json"
    cmd = [
        sys.executable,
        str(FORGE_GRADERS_DIR / "grade_sab70_local.py"),
        "--predictions",
        str(sab70_predictions),
        "--out",
        str(out_json),
        "--workers",
        str(workers),
    ]
    print("[extra] Running grade_sab70_local.py ...", flush=True)
    p = subprocess.run(cmd, capture_output=True, text=True)
    (out_dir / "sab70_patch_to_green.stdout.log").write_text(p.stdout, encoding="utf-8")
    (out_dir / "sab70_patch_to_green.stderr.log").write_text(p.stderr, encoding="utf-8")
    if not out_json.is_file():
        raise RuntimeError(f"grade_sab70_local.py failed rc={p.returncode}: {p.stderr[-800:]}")
    rep = json.loads(out_json.read_text(encoding="utf-8"))
    sab = rep["ship_auditor_bench_v1"]

    return {
        "rc": p.returncode,
        "report_path": str(out_json),
        "blocker_tpr": _pct_to_frac(sab.get("blocker_catch_rate_tpr", sab.get("blocker_tpr", 0.0))),
        "patch_to_green_pass_at_1": _pct_to_frac(sab.get("patch_to_green_pass_at_1", 0.0)),
        "clean_pr_fpr": _pct_to_frac(sab.get("clean_pr_fpr", 0.0)),
        "escalation_precision": _pct_to_frac(sab.get("escalation_precision", 0.0)),
        "escalation_recall": _pct_to_frac(sab.get("escalation_recall", 0.0)),
    }


def load_eval_44_bundle(bundle_path: Path = EVAL_44_BUNDLE_PATH) -> list[dict[str, Any]]:
    """Load the canonical pre-built eval_44_bundle_v2.jsonl (contains full manifest, docs, and output_rule)."""
    rows = _load_jsonl(bundle_path)
    if len(rows) != 44:
        raise ValueError(f"Expected 44 rows in {bundle_path}, found {len(rows)}")
    for idx, row in enumerate(rows):
        msgs = row.get("messages")
        if not isinstance(msgs, list) or len(msgs) < 2:
            raise ValueError(f"Row {idx} ({row.get('id')}) in {bundle_path} missing canonical messages list")
    return rows


def run_eval_44(
    model_dir: Path,
    out_dir: Path,
    candidate_name: str,
    max_tokens: int,
    *,
    enable_thinking: bool = False,
    bundle_path: Path = EVAL_44_BUNDLE_PATH,
) -> dict[str, Any]:
    mx, model, tokenizer = _load_mlx(model_dir)
    policy_lock = load_sakae_policy_lock()
    all_items = load_eval_44_bundle(bundle_path)

    comp_path = out_dir / "eval_44_completions.jsonl"
    rows_out: list[dict[str, Any]] = []
    policy_leaks = 0
    fin_lengths = 0
    t0 = time.perf_counter()
    eff_max_tokens = max(max_tokens, 6144 if enable_thinking else 4096)

    for idx, item in enumerate(all_items, 1):
        pid = str(item["id"])
        msgs = list(item["messages"])
        raw_out, n_toks, fin = _generate_one(
            model, tokenizer, msgs, max_tokens=eff_max_tokens, enable_thinking=enable_thinking
        )
        if fin == "length":
            fin_lengths += 1
        viols = scan_outputs_against_sakae_lock([raw_out], policy_lock)
        policy_leaks += len(viols)
        rows_out.append({
            "id": pid,
            "raw_output": raw_out,
            "completion_tokens": n_toks,
            "finish_reason": fin,
            "policy_violations": viols,
        })
        if idx % 10 == 0 or idx == len(all_items):
            print(f"[eval_44] {idx}/{len(all_items)} generated ({time.perf_counter()-t0:.1f}s)", flush=True)

    comp_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows_out) + "\n",
        encoding="utf-8",
    )
    del model, tokenizer
    gc.collect()
    mx.clear_cache()

    rep_path = out_dir / "eval_44_report.json"
    p = subprocess.run(
        [
            sys.executable,
            str(FORGE_GRADERS_DIR / "grade_44_eval.py"),
            "--name",
            candidate_name,
            "--input",
            str(comp_path),
            "--out",
            str(rep_path),
        ],
        capture_output=True,
        text=True,
    )
    (out_dir / "eval_44_grade.stdout.log").write_text(p.stdout, encoding="utf-8")
    (out_dir / "eval_44_grade.stderr.log").write_text(p.stderr, encoding="utf-8")
    if not rep_path.is_file():
        raise RuntimeError(f"grade_44_eval.py failed rc={p.returncode}: {p.stderr[-800:]}")
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    passed = int(rep.get("holdout_pass", 0)) + int(rep.get("traps_overall", 0))
    summary = {
        "eval_44_passed": passed,
        "holdout_22_passed": int(rep.get("holdout_pass", 0)),
        "traps_22_passed": int(rep.get("traps_overall", 0)),
        "eval_44_total": len(all_items),
        "eval_44_policy_leaks": policy_leaks,
        "fin_length_count": fin_lengths,
        "fin_length_rate": round(fin_lengths / max(len(all_items), 1), 4),
        "enable_thinking": enable_thinking,
        "bundle_path": str(bundle_path),
        "completions_path": str(comp_path),
        "report_path": str(rep_path),
    }
    (out_dir / "eval_44_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def run_arena_briefs_20(model_dir: Path, out_dir: Path, max_tokens: int) -> dict[str, Any]:
    mx, model, tokenizer = _load_mlx(model_dir)
    policy_lock = load_sakae_policy_lock()
    items = _load_jsonl(ARENA_BRIEFS_20_PATH)

    comp_path = out_dir / "arena_briefs_20_completions.jsonl"
    rows_out: list[dict[str, Any]] = []
    passed = 0
    policy_leaks = 0
    fin_lengths = 0
    t0 = time.perf_counter()

    # Generate all 20 first, then free MLX VRAM before running Node/Playwright verifier
    gen_records: list[tuple[dict[str, Any], str, int, str, list[str]]] = []
    for idx, item in enumerate(items, 1):
        pid = str(item.get("id", f"arena_briefs_20_{idx}"))
        prompt_txt = str(item["prompt"])
        msgs = [
            {"role": "system", "content": ARENA_SYSTEM_PROMPT},
            {"role": "user", "content": prompt_txt},
        ]
        raw_out, n_toks, fin = _generate_one(
            model, tokenizer, msgs, max_tokens=max_tokens, enable_thinking=False
        )
        if fin == "length":
            fin_lengths += 1
        viols = scan_outputs_against_sakae_lock([raw_out], policy_lock)
        policy_leaks += len(viols)
        gen_records.append((item, raw_out, n_toks, fin, viols))
        if idx % 5 == 0 or idx == len(items):
            print(f"[arena_briefs_20] {idx}/{len(items)} generated ({time.perf_counter()-t0:.1f}s)", flush=True)

    del model, tokenizer
    gc.collect()
    mx.clear_cache()

    for idx, (item, raw_out, n_toks, fin, viols) in enumerate(gen_records, 1):
        pid = str(item.get("id", f"arena_briefs_20_{idx}"))
        files = extract_files(raw_out)
        if "src/App.svelte" in files:
            art_dir = out_dir / "arena_renders" / pid
            v_res = verify_candidate(
                files,
                aesthetic_world=item.get("aesthetic_world"),
                motion_tier=str(item.get("tier", "T1")),
                save_artifacts_dir=str(art_dir),
            )
            ok = bool(v_res.get("passed")) and not viols
        else:
            v_res = {"passed": False, "error": "missing src/App.svelte fenced block"}
            ok = False
        if ok:
            passed += 1
        rows_out.append({
            "id": pid,
            "passed": ok,
            "completion_tokens": n_toks,
            "finish_reason": fin,
            "policy_violations": viols,
            "verify": v_res,
            "raw_output": raw_out,
        })
        print(f"[arena_briefs_20] graded {idx}/{len(gen_records)} {pid} passed={ok}", flush=True)

    comp_path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows_out) + "\n",
        encoding="utf-8",
    )
    summary = {
        "arena_briefs_20_passed": passed,
        "arena_briefs_20_total": len(items),
        "arena_briefs_20_policy_leaks": policy_leaks,
        "fin_length_count": fin_lengths,
        "fin_length_rate": round(fin_lengths / max(len(items), 1), 4),
        "completions_path": str(comp_path),
    }
    (out_dir / "arena_briefs_20_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def compute_combined_fin_length_rate(jsonl_paths: list[Path]) -> dict[str, Any]:
    """Programmatically recompute combined finish_reason=='length' rate across all raw JSONL transcripts."""
    total = 0
    lengths = 0
    per_file: dict[str, dict[str, int]] = {}
    for path in jsonl_paths:
        rows = _load_jsonl(path)
        n_tot = len(rows)
        n_len = sum(1 for r in rows if r.get("finish_reason") == "length")
        per_file[path.name] = {"total": n_tot, "length": n_len}
        total += n_tot
        lengths += n_len
    return {
        "total": total,
        "length": lengths,
        "fin_length_rate": round(lengths / max(total, 1), 4),
        "per_file": per_file,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--name", default="candidate")
    ap.add_argument("--sab70-predictions", type=Path, default=None)
    ap.add_argument("--suite", choices=("all", "sab70_grade", "eval_44", "arena_briefs_20"), default="all")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--max-tokens", type=int, default=4096)
    ap.add_argument("--eval44-thinking", action="store_true", help="Run eval_44 with enable_thinking=True (default False)")
    ap.add_argument("--eval44-bundle", type=Path, default=EVAL_44_BUNDLE_PATH)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {"name": args.name, "model_dir": str(args.model_dir)}

    if args.suite in ("all", "sab70_grade"):
        pred = args.sab70_predictions or (args.out_dir / "sab70_predictions.jsonl")
        summary["sab70_grade"] = run_sab70_patch_to_green(pred, args.out_dir, args.workers)
    if args.suite in ("all", "eval_44"):
        summary["eval_44"] = run_eval_44(
            args.model_dir,
            args.out_dir,
            args.name,
            args.max_tokens,
            enable_thinking=args.eval44_thinking,
            bundle_path=args.eval44_bundle,
        )
    if args.suite in ("all", "arena_briefs_20"):
        summary["arena_briefs_20"] = run_arena_briefs_20(args.model_dir, args.out_dir, args.max_tokens)

    out_sum = args.out_dir / "extra_suites_summary.json"
    out_sum.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
