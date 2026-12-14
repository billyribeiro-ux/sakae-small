#!/usr/bin/env python3
"""Real 1-step compiler/clippy/grader feedback pass@2 evaluator for SAB70.

Takes an Attempt-1 `sab70_predictions.jsonl` and its real `sab70_patch_to_green_report.json`
from `grade_sab70_local.py`, feeds back the exact compiler/clippy/tsc/oxlint/vitest/patch-apply
error output to the MLX6 model (min_p=0.0, deterministic sampler) for failed `seeded_bugs`
cases, writes `sab70_predictions_pass2.jsonl`, and re-grades with `grade_sab70_local.py`.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

EVALS_DIR = Path(__file__).resolve().parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

import grade_ship_auditor  # noqa: E402

SAB70_PATH = grade_ship_auditor.DEFAULT_SAB70_V2_PATH
GRADER_PATH = EVALS_DIR / "grade_ship_auditor.py"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", type=Path, required=True)
    ap.add_argument("--attempt1-predictions", type=Path, required=True)
    ap.add_argument("--attempt1-report", type=Path, default=None)
    ap.add_argument("--benchmark", type=Path, default=SAB70_PATH)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--max-tokens", type=int, default=2048)
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    cases = {
        row["id"]: row
        for row in (json.loads(ln) for ln in args.benchmark.read_text(encoding="utf-8").splitlines() if ln.strip())
    }
    preds = [
        json.loads(ln)
        for ln in args.attempt1_predictions.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    details_by_id: dict[str, dict[str, Any]] = {}
    if args.attempt1_report and args.attempt1_report.is_file():
        rep = json.loads(args.attempt1_report.read_text(encoding="utf-8"))
        raw_details = rep.get("details") or (rep.get("ship_auditor_bench_v1") or {}).get("details") or []
        details_by_id = {d["id"]: d for d in raw_details}
    else:
        for p in preds:
            details_by_id[p["id"]] = p

    # Identify seeded_bugs that failed Attempt 1
    retry_ids: list[str] = []
    for p in preds:
        rid = p["id"]
        d = details_by_id.get(rid)
        if not d or d.get("split") != "seeded_bugs":
            continue
        if d.get("passed") or d.get("pass_at_1"):
            continue
        retry_ids.append(rid)

    print(f"[pass@2] {len(retry_ids)} failed seeded_bugs to retry with 1-step grader feedback", flush=True)

    import mlx_lm
    from mlx_lm.sample_utils import make_sampler

    model, tokenizer = mlx_lm.load(str(args.model_dir))
    sampler = make_sampler(temp=0.0, top_p=1.0, min_p=0.0)

    out_preds: list[dict[str, Any]] = []
    t0 = time.time()
    retried = 0
    for p in preds:
        rid = p["id"]
        raw1 = p.get("raw_output") or (p.get("attempts")[0] if p.get("attempts") else "")
        if rid not in retry_ids:
            out_preds.append({"id": rid, "raw_output": raw1, "finish_reason": p.get("finish_reason", "stop"), "attempts": [raw1]})
            continue
        d = details_by_id[rid]
        errs = d.get("contract_errors") or []
        if not errs and d.get("attempts"):
            errs = (d["attempts"][0] or {}).get("errors") or []
        if not errs:
            verdict = d.get("verdict")
            errs = [f"Attempt 1 output failed verification (verdict={verdict!r}); ensure valid 5-key JSON and verbatim SEARCH/REPLACE patches targeting ONLY files in the prompt."]
        err_blob = "\n".join(str(e) for e in errs)[:3200]

        case = cases[rid]
        msgs = list(case["messages"]) + [
            {"role": "assistant", "content": raw1},
            {
                "role": "user",
                "content": (
                    "Your Attempt 1 response failed automated verification with the following exact error:\n\n"
                    f"```\n{err_blob}\n```\n\n"
                    "Re-audit carefully and fix the exact root cause shown above. Emit ONLY a single raw 5-key JSON object "
                    "(verdict, escalation_reason, findings, patches, regression_test_patch) "
                    "with NO markdown fences and NO prose. If verdict is FAIL, every patch must target ONLY a file shown in the "
                    "original prompt using an exact verbatim search block copied character-for-character from "
                    "the prompt, with zero .unwrap()/.expect( in Rust and zero unused imports or syntax errors."
                ),
            },
        ]
        prompt = tokenizer.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        raw2 = mlx_lm.generate(model, tokenizer, prompt=prompt, max_tokens=args.max_tokens, sampler=sampler, verbose=False)
        n_gen_toks = len(tokenizer.encode(raw2, add_special_tokens=False))
        fr2 = "length" if n_gen_toks >= args.max_tokens else "stop"
        out_preds.append({"id": rid, "raw_output": raw2, "finish_reason": fr2, "attempts": [raw1, raw2]})
        retried += 1
        if retried % 5 == 0 or retried == len(retry_ids):
            print(f"[pass@2] Generated {retried}/{len(retry_ids)} retries ({time.time() - t0:.1f}s)", flush=True)

    p2_preds_path = args.out_dir / "sab70_predictions_pass2.jsonl"
    p2_preds_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in out_preds) + "\n", encoding="utf-8")

    p2_report_path = args.out_dir / "sab70_pass2_report.json"
    cmd = [
        sys.executable,
        str(GRADER_PATH),
        "--benchmark",
        str(args.benchmark),
        "--predictions",
        str(p2_preds_path),
        "--out-json",
        str(p2_report_path),
    ]
    print("[pass@2] Grading 2-attempt predictions with grade_ship_auditor.py ...", flush=True)
    proc = subprocess.run(cmd, capture_output=True, text=True)
    (args.out_dir / "sab70_pass2_grader.stdout.log").write_text(proc.stdout, encoding="utf-8")
    (args.out_dir / "sab70_pass2_grader.stderr.log").write_text(proc.stderr, encoding="utf-8")
    if not p2_report_path.is_file():
        raise RuntimeError(f"grade_ship_auditor.py failed rc={proc.returncode}: {proc.stderr[-800:]}")
    rep2 = json.loads(p2_report_path.read_text(encoding="utf-8"))
    sab2 = {k: v for k, v in rep2.items() if k != "details"}
    print(json.dumps({"model_dir": str(args.model_dir), "pass2_summary": sab2}, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
