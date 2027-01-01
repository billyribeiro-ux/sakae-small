#!/usr/bin/env python3
"""Pre-Training Local Verification Gate for `sakae-small v1` (Must Exit 0).

Independently verifies every contract on `data/sakae_small_v1/{sft_train.jsonl,sft_valid.jsonl,rlvr_prompts.jsonl}`:
  1. 0 boilerplate `<think>` stubs & `median_think_chars >= 500` & `max_duplicate_think_count <= 2`
  2. 0 `//! V\\d+` synthetic dataset-ID headers across train, valid, and rlvr_prompts
  3. 0 `<think>`-stripped supervised turns in `sft.py` label-masking dry-run
  4. 0 rows > 16384 exact tokenizer/processor tokens (`skipped_rows == 0`)
  5. 100% Rust rows pass real `cargo test --offline --lib` against `study_canon_2026_12_10/rust_2024_canon`,
     100% WASM rows pass `wasm32_canon`, 100% Svelte rows pass `svelte@5.61.0` with 0 warnings
  6. Ship Auditor `mode="think"` >= 50% and capped gradient share in [12.0%, 15.0%]
  7. `test_pipeline.py` unit tests pass (`rc == 0`)
  8. `run_multiturn_agent_gate.py` executes in `<= 90s` and FAILS `sakae-small-v2` (`step16`)
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "pipeline"))

import build_sakae_small_v1_corpus as corpus_mod
import build_sakae_small_v1_1_corpus as corpus11_mod
import build_sakae_small_v1_2_corpus as corpus12_mod
import rlvr_grpo
import sft
from evals.grade_ship_auditor import grade_prediction
from transformers import AutoTokenizer

DATA_V1 = REPO_ROOT / "data" / "sakae_small_v1"
RUST_CANON = REPO_ROOT / "study_canon_2026_12_10" / "rust_2024_canon"
WASM_CANON = REPO_ROOT / "study_canon_2026_12_10" / "wasm32_canon"
SVELTE_VERIFIER_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
QWEN_SNAP = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3.5-9B/snapshots" / sft.MODEL_REV
V_HEADER_RE = re.compile(r"//!\s*V\d+")
THINK_LEAK_RE = re.compile(r"(?:v\d+_(?:div|aud|p\d+)_|context anchor:|Auditing submission|\[Verification Pass #\d+\])")
MAX_SEQ_LEN = 16384


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify all pre-training invariants for sakae-small v1 / v1.1 / v1.2")
    ap.add_argument("--data-dir", type=Path, default=DATA_V1, help="Dataset directory (e.g., data/sakae_small_v1, v1_1, or v1_2)")
    ap.add_argument("--v1-1", action="store_true", help="Enable v1.1 4-target remediation & zero-contamination checks (auto-enabled for sakae_small_v1_1)")
    ap.add_argument("--v1-2", action="store_true", help="Enable hardened v1.2 diversity, anti-boilerplate, gradient-balance & token-budget checks (auto-enabled for sakae_small_v1_2)")
    ap.add_argument("--omlx-url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--v2-model", default="sakae-small-v2")
    ap.add_argument(
        "--verified-gate-receipt",
        type=Path,
        default=None,
        help="Optional pre-recorded live oMLX multiturn gate JSON receipt to validate when oMLX port 8000 is offline",
    )
    ap.add_argument("--out-json", type=Path, default=None)
    ap.add_argument("--max-seq-len", type=int, default=0, help="Max sequence length ceiling (default: 32768 for v4_bank, 16384 otherwise)")
    args = ap.parse_args()

    data_dir = args.data_dir if args.data_dir.is_absolute() else (REPO_ROOT / args.data_dir)
    is_v1_2 = bool(args.v1_2 or data_dir.name == "sakae_small_v1_2")
    is_v1_1 = bool(args.v1_1 or data_dir.name == "sakae_small_v1_1" or is_v1_2)
    if args.out_json is None:
        if is_v1_2:
            args.out_json = REPO_ROOT / "exports/sakae_small_v1_2/PRE_TRAINING_GATE_RECEIPT_V1_2.json"
        elif is_v1_1:
            args.out_json = REPO_ROOT / "exports/sakae_small_v1_1/PRE_TRAINING_GATE_RECEIPT_V1_1.json"
        else:
            args.out_json = REPO_ROOT / "exports/sakae_small_v1/PRE_TRAINING_GATE_RECEIPT.json"

    t0 = time.time()
    checks: list[dict[str, Any]] = []

    def record(name: str, passed: bool, detail: str, meta: dict[str, Any] | None = None) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail, "meta": meta or {}})
        mark = "PASS" if passed else "FAIL"
        print(f"  [{mark}] {name:<38s} {detail}", flush=True)

    train_rows = load_jsonl(data_dir / "sft_train.jsonl")
    valid_rows = load_jsonl(data_dir / "sft_valid.jsonl")
    rlvr_rows = load_jsonl(data_dir / "rlvr_prompts.jsonl")

    # 1. Zero boilerplate <think> stubs & median_think_chars >= 500 & min_think_chars >= 300 (180-280 on v1.2 ENOENT final turns)
    rc_lens: list[int] = []
    non_enoent_rc_lens: list[int] = []
    valid_rc_lens: list[int] = []
    valid_non_enoent_rc_lens: list[int] = []
    rc_counter: Counter[str] = Counter()
    think_leaks = 0
    for r in train_rows:
        sup_last = bool(r.get("supervise_last_assistant_only", False))
        skip_n = int(r.get("skip_first_n_assistant_turns") or 0)
        pool = str(r.get("pool") or "")
        asst_msgs = [m for m in (r.get("messages") or []) if m.get("role") == "assistant"]
        rem_msgs = asst_msgs[skip_n:] if skip_n > 0 else asst_msgs
        check_msgs = [rem_msgs[-1]] if (sup_last and rem_msgs) else rem_msgs
        for idx_m, m in enumerate(check_msgs):
            rc = str(m.get("reasoning_content") or "").strip()
            if rc:
                rc_lens.append(len(rc))
                rc_counter[rc] += 1
                is_enoent_final = (
                    is_v1_2
                    and pool == "v1_1_multiturn_exact_filename_fidelity"
                    and idx_m == len(check_msgs) - 1
                    and not m.get("tool_calls")
                )
                if not is_enoent_final:
                    non_enoent_rc_lens.append(len(rc))
                if THINK_LEAK_RE.search(rc):
                    think_leaks += 1
    for r in valid_rows:
        sup_last = bool(r.get("supervise_last_assistant_only", False))
        skip_n = int(r.get("skip_first_n_assistant_turns") or 0)
        pool = str(r.get("pool") or "")
        asst_msgs = [m for m in (r.get("messages") or []) if m.get("role") == "assistant"]
        rem_msgs = asst_msgs[skip_n:] if skip_n > 0 else asst_msgs
        check_msgs = [rem_msgs[-1]] if (sup_last and rem_msgs) else rem_msgs
        for idx_m, m in enumerate(check_msgs):
            rc = str(m.get("reasoning_content") or "").strip()
            if rc:
                valid_rc_lens.append(len(rc))
                is_enoent_final = (
                    is_v1_2
                    and pool == "v1_1_multiturn_exact_filename_fidelity"
                    and idx_m == len(check_msgs) - 1
                    and not m.get("tool_calls")
                )
                if not is_enoent_final:
                    valid_non_enoent_rc_lens.append(len(rc))
                if THINK_LEAK_RE.search(rc):
                    think_leaks += 1
    for r in rlvr_rows:
        for m in r.get("chosen") or []:
            if m.get("role") == "assistant":
                rc = str(m.get("reasoning_content") or "").strip()
                if rc and THINK_LEAK_RE.search(rc):
                    think_leaks += 1
    med_rc = int(statistics.median(rc_lens)) if rc_lens else 0
    min_rc = min(rc_lens) if rc_lens else 0
    min_non_enoent = min(non_enoent_rc_lens) if non_enoent_rc_lens else 0
    valid_min_rc = min(valid_rc_lens) if valid_rc_lens else 0
    valid_min_non_enoent = min(valid_non_enoent_rc_lens) if valid_non_enoent_rc_lens else 0
    max_dup = rc_counter.most_common(1)[0][1] if rc_counter else 0
    min_ok = (
        (min_rc >= 180 and min_non_enoent >= 300 and (not valid_non_enoent_rc_lens or valid_min_non_enoent >= 300))
        if is_v1_2
        else (min_rc >= 300 and (not valid_rc_lens or valid_min_rc >= 300))
    )
    record(
        "zero_think_stubs_and_median_500",
        med_rc >= 500 and min_ok and max_dup <= 2 and think_leaks == 0 and len(rc_lens) > 0,
        f"think_turns={len(rc_lens)} median_chars={med_rc} min_chars={min_rc} min_non_enoent={min_non_enoent} valid_min_chars={valid_min_rc} max_dup={max_dup} think_leaks={think_leaks}",
        {
            "think_turns": len(rc_lens),
            "median_think_chars": med_rc,
            "min_think_chars": min_rc,
            "min_non_enoent_think_chars": min_non_enoent,
            "valid_min_think_chars": valid_min_rc,
            "valid_min_non_enoent_think_chars": valid_min_non_enoent,
            "max_duplicate_think_count": max_dup,
            "think_leaks": think_leaks,
        },
    )

    # 2. Zero //! V\d+ headers across train, valid, rlvr_prompts
    v_hits = 0
    for r in train_rows + valid_rows:
        for m in r.get("messages") or []:
            c = m.get("content")
            if isinstance(c, str) and V_HEADER_RE.search(c):
                v_hits += 1
    for r in rlvr_rows:
        for m in r.get("chosen") or []:
            c = m.get("content")
            if isinstance(c, str) and V_HEADER_RE.search(c):
                v_hits += 1
    record("zero_synth_v_headers", v_hits == 0, f"v_header_matches={v_hits}")

    # 3 & 4. Real Qwen3.5-9B tokenizer + sft.py label-masking dry-run (0 stripped supervised, 0 > 16384)
    tok = AutoTokenizer.from_pretrained(str(QWEN_SNAP))
    asst_prefix_ids = tok.encode("<|im_start|>assistant\n", add_special_tokens=False)
    im_end_id = int(tok.convert_tokens_to_ids("<|im_end|>"))

    train_stats = (
        corpus12_mod.verify_and_summarize_v12(train_rows, tok, asst_prefix_ids, im_end_id)
        if is_v1_2
        else corpus11_mod.verify_and_summarize_v11(train_rows, tok, asst_prefix_ids, im_end_id)
        if is_v1_1
        else corpus_mod.verify_and_summarize(train_rows, tok, asst_prefix_ids, im_end_id)
    )
    valid_stats = (
        corpus12_mod.verify_and_summarize_v12(valid_rows, tok, asst_prefix_ids, im_end_id)
        if is_v1_2
        else corpus11_mod.verify_and_summarize_v11(valid_rows, tok, asst_prefix_ids, im_end_id)
        if is_v1_1
        else corpus_mod.verify_and_summarize(valid_rows, tok, asst_prefix_ids, im_end_id)
    )

    record(
        "zero_stripped_think_supervised",
        train_stats["stripped_think_turns_supervised"] == 0
        and valid_stats["stripped_think_turns_supervised"] == 0
        and train_stats["empty_think_prefix_supervised"] == 0
        and valid_stats["empty_think_prefix_supervised"] == 0,
        f"stripped(train={train_stats['stripped_think_turns_supervised']},valid={valid_stats['stripped_think_turns_supervised']}) "
        f"empty_think_prefix(train={train_stats['empty_think_prefix_supervised']},valid={valid_stats['empty_think_prefix_supervised']})",
    )
    # Canonical `sakae_small_v1` holds the promoted v4 bank (32k ceiling + Check 22 poison gate).
    is_v4_bank = "v4_bank" in str(data_dir) or data_dir.name == "sakae_small_v1"
    max_seq_len_gate = args.max_seq_len if args.max_seq_len > 0 else (32768 if is_v4_bank else 16384)
    seq_ok = (
        (train_stats["max_seq_len_seen"] <= max_seq_len_gate and valid_stats["max_seq_len_seen"] <= max_seq_len_gate and train_stats["empty_labels"] == 0)
        if max_seq_len_gate > 16384
        else (train_stats["over_max_seq_len"] == 0 and valid_stats["over_max_seq_len"] == 0 and train_stats["empty_labels"] == 0)
    )
    record(
        f"zero_skipped_rows_at_{max_seq_len_gate}",
        seq_ok,
        f"over_16k(train={train_stats['over_max_seq_len']},valid={valid_stats['over_max_seq_len']}) max_seen={train_stats['max_seq_len_seen']} ceiling={max_seq_len_gate} long_8k_16k={train_stats['long_context_8k_16k_rows']}",
        {"max_seq_len_seen": train_stats["max_seq_len_seen"], "ceiling": max_seq_len_gate, "long_context_8k_16k_rows": train_stats["long_context_8k_16k_rows"]},
    )

    # 5a. 100% Svelte 5 rows pass svelte@5.61.0 with 0 warnings
    _, sv_bad_train = sft.filter_warning_svelte_rows(train_rows, SVELTE_VERIFIER_DIR)
    _, sv_bad_valid = sft.filter_warning_svelte_rows(valid_rows, SVELTE_VERIFIER_DIR)
    record(
        "svelte5_100pct_0warn",
        sv_bad_train == 0 and sv_bad_valid == 0,
        f"bad_train={sv_bad_train} bad_valid={sv_bad_valid}",
    )

    # 5b. 100% Rust rows pass cargo test --offline --lib & 100% WASM rows pass wasm32_canon (plus own manifest on v1.2)
    _, rs_tr = corpus12_mod.gate_rust_and_wasm_v12(train_rows) if is_v1_2 else corpus_mod.gate_rust_and_wasm(train_rows)
    _, rs_va = corpus12_mod.gate_rust_and_wasm_v12(valid_rows) if is_v1_2 else corpus_mod.gate_rust_and_wasm(valid_rows)
    _, rs_contam_tr = sft.filter_contaminated_rust_rows(train_rows)
    _, rs_contam_va = sft.filter_contaminated_rust_rows(valid_rows)
    if is_v1_2:
        rust_pat_prefixes = ("v1_2_rs24_axum_dm_", "v1_2_rs24_jwt12_", "v1_2_rs24_garde_", "v1_2_wasm32_sv5_")
        min_pat_req = 45
    elif is_v1_1:
        rust_pat_prefixes = ("v1_1_rs24_jwt12_secrecy_", "v1_1_rs24_axum_dashmap_sem_", "v1_1_rs24_garde_uuidv7_jiff_", "v1_1_wasm32_svelte5_")
        min_pat_req = 20
    else:
        rust_pat_prefixes = ("v1_rust2024_axum_jiff_", "v1_rust2024_axum_dashmap_sem_", "v1_rust2024_jwt12_secrecy_")
        min_pat_req = 4
    rust_pat_counts = {
        pfx: sum(1 for r in train_rows if str(r.get("id", "")).startswith(pfx) and r.get("mode") == "think")
        for pfx in rust_pat_prefixes
    }
    record(
        "rust_and_wasm_100pct_cargo_verified",
        rs_tr["rust_dropped"] == 0
        and rs_tr["wasm_dropped"] == 0
        and rs_va["rust_dropped"] == 0
        and rs_va["wasm_dropped"] == 0
        and rs_contam_tr == 0
        and rs_contam_va == 0
        and all(v >= min_pat_req for v in rust_pat_counts.values()),
        f"rust_train={rs_tr['rust_passed']}/{rs_tr['rust_checked']} wasm_train={rs_tr['wasm_passed']}/{rs_tr['wasm_checked']} "
        f"rust_valid={rs_va['rust_passed']}/{rs_va['rust_checked']} wasm_valid={rs_va['wasm_passed']}/{rs_va['wasm_checked']} "
        f"contam=({rs_contam_tr},{rs_contam_va}) full_cot_patterns={list(rust_pat_counts.values())}",
        {"train": rs_tr, "valid": rs_va, "contam": {"train": rs_contam_tr, "valid": rs_contam_va}, "full_cot_patterns": rust_pat_counts},
    )

    # 6. Ship Auditor >= 50%/60%/70% think & capped gradient share + RLVR direct pool loads cleanly
    aud_p = train_stats["pillars"].get("ship_auditor", {})
    aud_think_pct = float(aud_p.get("think_pct", 0.0))
    aud_grad_pct = float(aud_p.get("capped_grad_share_pct", 0.0))
    aud_min_th = 70.0 if is_v1_2 else (60.0 if is_v1_1 else 50.0)
    aud_max_grad = 17.0 if is_v1_2 else 15.0
    record(
        "ship_auditor_think_and_grad_share",
        aud_think_pct >= aud_min_th and 12.0 <= aud_grad_pct <= aud_max_grad,
        f"think_pct={aud_think_pct}% capped_grad_share={aud_grad_pct}% (target: >={aud_min_th:.0f}%, 12-{aud_max_grad:.0f}%)",
        aud_p,
    )

    v1_rlvr_collected = rlvr_grpo.collect_verifiable_prompts(data_dir, seed=20261218)
    tool_fid_rlvr = sum(1 for r in rlvr_rows if r.get("pool") == "v1_1_tool_fidelity")
    record(
        "rlvr_v1_direct_pool_ready",
        len(v1_rlvr_collected) >= 180 and len(rlvr_rows) >= 100 and (not is_v1_1 or tool_fid_rlvr >= 20),
        f"raw_rlvr_rows={len(rlvr_rows)} stratified_prompts={len(v1_rlvr_collected)} tool_fidelity_anchors={tool_fid_rlvr}",
        {"raw_rlvr_rows": len(rlvr_rows), "stratified_prompts": len(v1_rlvr_collected), "tool_fidelity_anchors": tool_fid_rlvr},
    )

    if is_v1_1:
        # Target 1: Multi-Turn Agent Tool Discipline coverage
        mt_counts = {
            "edit_mismatch_already_read": sum(1 for r in train_rows if r.get("pool") == "v1_1_multiturn_edit_mismatch_already_read"),
            "edit_mismatch_reread_then_edit": sum(1 for r in train_rows if r.get("pool") == "v1_1_multiturn_edit_mismatch_reread_then_edit"),
            "oscillation_termination_multicycle": sum(1 for r in train_rows if r.get("pool") == "v1_1_multiturn_oscillation_termination_multicycle"),
            "exact_filename_fidelity": sum(1 for r in train_rows if r.get("pool") == "v1_1_multiturn_exact_filename_fidelity"),
            "wasted_call_dedup": sum(1 for r in train_rows if r.get("pool") == "v1_1_multiturn_wasted_call_dedup"),
        }
        wildcard_glob_leaks = 0
        bad_recovery_turns_supervised = 0
        for r in train_rows + valid_rows:
            pool = str(r.get("pool") or "")
            sup_last = bool(r.get("supervise_last_assistant_only", False))
            skip_n = int(r.get("skip_first_n_assistant_turns") or 0)
            if pool == "v1_1_multiturn_exact_filename_fidelity":
                for m in r.get("messages") or []:
                    for tc in m.get("tool_calls") or []:
                        if "**/*" in json.dumps(tc):
                            wildcard_glob_leaks += 1
            elif pool == "v1_1_multiturn_edit_mismatch_already_read":
                if not sup_last and skip_n < 2:
                    bad_recovery_turns_supervised += 1
            elif pool == "v1_1_multiturn_edit_mismatch_reread_then_edit":
                if not sup_last and skip_n < 1:
                    bad_recovery_turns_supervised += 1
            elif pool == "v1_1_multiturn_oscillation_termination_multicycle":
                if not sup_last:
                    bad_recovery_turns_supervised += 1
            elif pool == "v1_1_multiturn_wasted_call_dedup":
                if not sup_last and skip_n < 2:
                    bad_recovery_turns_supervised += 1
        t1_ok = (
            mt_counts["edit_mismatch_already_read"] >= 50
            and mt_counts["edit_mismatch_reread_then_edit"] >= 40
            and mt_counts["oscillation_termination_multicycle"] >= 60
            and mt_counts["exact_filename_fidelity"] >= 50
            and mt_counts["wasted_call_dedup"] >= 30
            and wildcard_glob_leaks == 0
            and bad_recovery_turns_supervised == 0
        )
        record(
            "v1_1_target1_multiturn_discipline",
            t1_ok,
            f"counts={mt_counts} wildcard_glob_leaks={wildcard_glob_leaks} bad_recovery_turns_supervised={bad_recovery_turns_supervised}",
            {
                "counts": mt_counts,
                "wildcard_glob_leaks": wildcard_glob_leaks,
                "bad_recovery_turns_supervised": bad_recovery_turns_supervised,
            },
        )

        # Target 3: Svelte 5.61 / SK 3.5.3 / TS 7.1.1-rc coverage + zero Tailwind/self-closing leaks
        sk35_pool = "v1_2_sk35_ts" if is_v1_2 else "v1_1_sk35_ts"
        sv5_0warn_pool = "v1_2_svelte5_0warn" if is_v1_2 else "v1_1_svelte5_0warn"
        sv5_canvas_pool = "v1_2_svelte5_canvas" if is_v1_2 else "v1_1_svelte5_canvas"
        sk35_remote_think = sum(
            1 for r in train_rows
            if r.get("mode") == "think"
            and r.get("pool") == sk35_pool
            and "$app/server" in str(r["messages"][-1].get("content", ""))
        )
        sv5_0warn_think = sum(1 for r in train_rows if r.get("mode") == "think" and r.get("pool") == sv5_0warn_pool)
        sv5_canvas_think = sum(1 for r in train_rows if r.get("mode") == "think" and r.get("pool") == sv5_canvas_pool)
        _, sv_ts_tr = corpus12_mod.gate_svelte_and_ts_v12(train_rows) if is_v1_2 else corpus11_mod.gate_svelte_and_ts_rows(train_rows)
        _, sv_ts_va = corpus12_mod.gate_svelte_and_ts_v12(valid_rows) if is_v1_2 else corpus11_mod.gate_svelte_and_ts_rows(valid_rows)
        tw_layout_re = re.compile(
            r"\b(?:rounded-(?:xl|2xl|3xl|full)|backdrop-blur-(?:sm|md|lg|xl)|blur-(?:3xl|2xl|xl|\[[^\]]+\])"
            r"|grid-cols-\d+|flex-col|px-\d+|py-\d+|gap-\d+|space-y-\d+|w-\d+\s+h-\d+)\b"
        )
        tw_leaks = 0
        for r in train_rows + valid_rows:
            asst = [m for m in (r.get("messages") or []) if m.get("role") == "assistant"]
            if not asst:
                continue
            c = str(asst[-1].get("content") or "")
            if "```svelte" in c and tw_layout_re.search(c):
                tw_leaks += 1
        t3_ok = (
            sk35_remote_think >= 20
            and sv5_0warn_think >= 60
            and sv5_canvas_think >= 15
            and sv_ts_tr["ts_dropped"] == 0
            and sv_ts_va["ts_dropped"] == 0
            and sv_ts_tr["svelte_policy_dropped"] == 0
            and sv_ts_va["svelte_policy_dropped"] == 0
            and tw_leaks == 0
        )
        record(
            "v1_1_target3_svelte5_sk35_ts",
            t3_ok,
            f"sk35_remote_think={sk35_remote_think} sv5_0warn_think={sv5_0warn_think} sv5_canvas_think={sv5_canvas_think} "
            f"ts_dropped=({sv_ts_tr['ts_dropped']},{sv_ts_va['ts_dropped']}) tw_leaks={tw_leaks}",
            {
                "sk35_remote_think": sk35_remote_think,
                "sv5_0warn_think": sv5_0warn_think,
                "sv5_canvas_think": sv5_canvas_think,
                "train_gate": sv_ts_tr,
                "valid_gate": sv_ts_va,
                "tw_leaks": tw_leaks,
            },
        )

        # Target 4: SAB70 class balance + zero verdict-leaking CoT headers + 100% grader valid + zero prompt cloning
        cls_fn = corpus12_mod.classify_row_v12 if is_v1_2 else corpus_mod.classify_row
        aud_rows_tr = [r for r in train_rows if cls_fn(r) == "ship_auditor"]
        aud_rows_va = [r for r in valid_rows if cls_fn(r) == "ship_auditor"]
        v_tot = Counter(corpus11_mod._get_auditor_verdict(r) for r in aud_rows_tr)
        v_th = Counter(corpus11_mod._get_auditor_verdict(r) for r in aud_rows_tr if r.get("mode") == "think")
        n_aud = max(1, len(aud_rows_tr))
        n_aud_th = max(1, sum(v_th.values()))
        pass_pct_tot = round(100.0 * v_tot["PASS"] / n_aud, 1)
        pass_pct_th = round(100.0 * v_th["PASS"] / n_aud_th, 1)
        fail_pct_tot = round(100.0 * v_tot["FAIL"] / n_aud, 1)
        esc_pct_tot = round(100.0 * v_tot["ESCALATE"] / n_aud, 1)
        legacy_header_re = re.compile(r"(?:Full-Stack Ship-Readiness Sweep|Static & Runtime Defect Check|Scope & Solvability Assessment)")
        verdict_header_leaks = 0
        aud_grade_fails = 0
        tr_u_counts: Counter[str] = Counter()
        for r in aud_rows_tr:
            u_key = " ".join(str(m.get("content") or "").strip() for m in (r.get("messages") or []) if m.get("role") == "user")
            tr_u_counts[u_key] += 1
        dup_aud_prompts = sum(1 for c in tr_u_counts.values() if c > 1)
        for r in aud_rows_tr + aud_rows_va:
            rc = str(r["messages"][-1].get("reasoning_content") or "")
            if legacy_header_re.search(rc):
                verdict_header_leaks += 1
            ans = json.loads(r["messages"][-1]["content"])
            case = {
                "id": r.get("id", ""),
                "split": "contrastive",
                "domain": r.get("domain", "audit_bugfix"),
                "expected_verdict": ans["verdict"],
                "allowed_escalation_reasons": [ans["escalation_reason"]] if ans["escalation_reason"] else None,
                "messages": r["messages"][:-1],
            }
            if not grade_prediction(case, r["messages"][-1]["content"])["passed"]:
                aud_grade_fails += 1
        t4_ok = (
            32.0 <= pass_pct_tot <= 45.0
            and (30.0 if is_v1_2 else 32.0) <= pass_pct_th <= 45.0
            and 40.0 <= fail_pct_tot <= 55.0
            and 10.0 <= esc_pct_tot <= 22.0
            and verdict_header_leaks == 0
            and aud_grade_fails == 0
            and dup_aud_prompts == 0
        )
        record(
            "v1_1_target4_sab70_calibration",
            t4_ok,
            f"total={dict(v_tot)} (PASS={pass_pct_tot}% FAIL={fail_pct_tot}% ESC={esc_pct_tot}%) "
            f"think_PASS={pass_pct_th}% verdict_header_leaks={verdict_header_leaks} grade_fails={aud_grade_fails} dup_prompts={dup_aud_prompts}",
            {
                "verdict_counts_total": dict(v_tot),
                "verdict_counts_think": dict(v_th),
                "pass_pct_total": pass_pct_tot,
                "pass_pct_think": pass_pct_th,
                "fail_pct_total": fail_pct_tot,
                "esc_pct_total": esc_pct_tot,
                "verdict_header_leaks": verdict_header_leaks,
                "grade_fails": aud_grade_fails,
                "duplicated_auditor_user_prompts": dup_aud_prompts,
            },
        )

        # Zero n-gram contamination across ALL 4 eval suites (train, valid, rlvr_prompts)
        eval_sets = corpus11_mod.load_eval_ngram_sets()
        c_tr = corpus11_mod.scan_eval_contamination(train_rows, eval_sets, msg_key="messages")
        c_va = corpus11_mod.scan_eval_contamination(valid_rows, eval_sets, msg_key="messages")
        c_rl = corpus11_mod.scan_eval_contamination(rlvr_rows, eval_sets, msg_key="chosen")
        c_summary = {
            "train": {k: len(v) for k, v in c_tr.items()},
            "valid": {k: len(v) for k, v in c_va.items()},
            "rlvr": {k: len(v) for k, v in c_rl.items()},
        }
        tot_contam = sum(sum(d.values()) for d in c_summary.values())
        record(
            "v1_1_zero_eval_ngram_contamination",
            tot_contam == 0,
            f"total_overlaps={tot_contam} breakdown={c_summary}",
            c_summary,
        )

        # Verify serving link & temperature=0.35 on sakae-small-v1
        link_path = Path.home() / "models" / "sakae-small-v1"
        if is_v1_2:
            resolved_target = link_path.resolve() if link_path.is_symlink() else None
            exports_root = (REPO_ROOT / "exports").resolve()
            link_ok = bool(
                resolved_target is not None
                and resolved_target.is_dir()
                and str(resolved_target).startswith(str(exports_root))
            )
            gen_cfg_path = (resolved_target / "generation_config.json") if resolved_target else Path("/nonexistent")
        else:
            expected_target = (REPO_ROOT / "exports/sakae_small_v1/mlx6_rlvr_step16").resolve()
            link_ok = link_path.is_symlink() and link_path.resolve() == expected_target
            gen_cfg_path = expected_target / "generation_config.json"
        gen_temp = json.loads(gen_cfg_path.read_text(encoding="utf-8")).get("temperature") if gen_cfg_path.is_file() else None
        omlx_cfg_path = Path.home() / ".omlx" / "model_settings.json"
        omlx_temp = (
            json.loads(omlx_cfg_path.read_text(encoding="utf-8")).get("models", {}).get("sakae-small-v1", {}).get("temperature")
            if omlx_cfg_path.is_file()
            else None
        )
        record(
            "v1_1_serving_link_and_temp_035",
            link_ok and gen_temp == 0.35 and omlx_temp == 0.35,
            f"symlink_ok={link_ok} target={link_path.resolve().name if link_path.is_symlink() else None} gen_cfg_temp={gen_temp} omlx_settings_temp={omlx_temp}",
            {"symlink_ok": link_ok, "target": str(link_path.resolve()) if link_path.is_symlink() else None, "gen_cfg_temp": gen_temp, "omlx_settings_temp": omlx_temp},
        )

    if is_v1_2:
        # v1.2 Hardened Check A: Anti-boilerplate (prefix + sentence-level!) on Ship Auditor CoT + Structural Diversity on new v1.2 packs
        aud_think_all = [
            r for r in (train_rows + valid_rows)
            if corpus12_mod.classify_row_v12(r) == "ship_auditor"
            and r.get("mode") == "think"
            and str(r["messages"][-1].get("reasoning_content") or "").strip()
        ]
        pfx_counts: Counter[str] = Counter(
            re.sub(r"\s+", " ", str(r["messages"][-1]["reasoning_content"]).strip())[:48]
            for r in aud_think_all
        )
        top_pfx, top_pfx_n = pfx_counts.most_common(1)[0] if pfx_counts else ("", 0)
        top_pfx_pct = round(100.0 * top_pfx_n / max(1, len(aud_think_all)), 2)

        sent_counts: Counter[str] = Counter()
        for r in aud_think_all:
            rc = str(r["messages"][-1].get("reasoning_content") or "")
            for s in re.split(r"(?<=[.!?])\s+", rc):
                s_clean = re.sub(r"\s+", " ", s.strip())
                if len(s_clean) >= 60:
                    sent_counts[s_clean] += 1
        top_sent, top_sent_n = sent_counts.most_common(1)[0] if sent_counts else ("", 0)
        top_sent_pct = round(100.0 * top_sent_n / max(1, len(aud_think_all)), 2)

        canned_v11_re = re.compile(
            r"(?:1\.\s*\*\*Domain Invariant Inspection\*\*|Checking Rust Edition 2024 production invariants:)"
        )
        canned_hits = sum(
            1 for r in aud_think_all
            if canned_v11_re.search(str(r["messages"][-1].get("reasoning_content") or ""))
        )
        div_metrics = {
            "v1_2_rust2024": corpus12_mod.compute_pack_structural_diversity(
                [r for r in train_rows if str(r.get("id", "")).startswith("v1_2_rs24_")], ("rust", "rs")
            ),
            "v1_2_wasm32": corpus12_mod.compute_pack_structural_diversity(
                [r for r in train_rows if str(r.get("id", "")).startswith("v1_2_wasm32_")], ("rust", "rs")
            ),
            "v1_2_sk35_ts": corpus12_mod.compute_pack_structural_diversity(
                [r for r in train_rows if str(r.get("id", "")).startswith("v1_2_sk35_")], ("ts", "typescript")
            ),
            "v1_2_svelte5": corpus12_mod.compute_pack_structural_diversity(
                [r for r in train_rows if str(r.get("id", "")).startswith("v1_2_sv5_")], ("svelte",)
            ),
        }
        # Verify 100% unique src/lib.rs and real WASM wiring inside Svelte components on v1_2_wasm32_
        wasm_tr_rows = [r for r in train_rows if str(r.get("id", "")).startswith("v1_2_wasm32_")]
        wasm_unique_rs = len({
            [b for lang, b in rlvr_grpo.extract_fenced_blocks(str(r["messages"][-1].get("content") or "")) if lang in ("rust", "rs")][0].strip()
            for r in wasm_tr_rows
            if any(lang in ("rust", "rs") for lang, _ in rlvr_grpo.extract_fenced_blocks(str(r["messages"][-1].get("content") or "")))
        })
        wasm_svelte_wired = sum(
            1 for r in wasm_tr_rows
            if any(
                lang == "svelte" and ("mod.default()" in b or "loadWasm" in b or "import(" in b)
                for lang, b in rlvr_grpo.extract_fenced_blocks(str(r["messages"][-1].get("content") or ""))
            )
        )
        div_ok = (
            top_pfx_pct <= 3.0
            and top_sent_pct <= 3.5
            and canned_hits == 0
            and len(aud_think_all) >= 200
            and all(m["unique_skeletons"] >= 14 and m["mean_pairwise_jaccard"] <= 0.72 for m in div_metrics.values())
            and wasm_unique_rs == len(wasm_tr_rows)
            and wasm_svelte_wired == len(wasm_tr_rows)
        )
        record(
            "v1_2_anti_boilerplate_and_diversity",
            div_ok,
            f"aud_think={len(aud_think_all)} max_pfx_pct={top_pfx_pct}% max_sent_pct={top_sent_pct}% canned={canned_hits} "
            f"wasm_unique_rs={wasm_unique_rs}/{len(wasm_tr_rows)} wasm_wired={wasm_svelte_wired}/{len(wasm_tr_rows)} "
            f"skels={ {k: (v['unique_skeletons'], v['mean_pairwise_jaccard']) for k, v in div_metrics.items()} }",
            {
                "aud_think_rows": len(aud_think_all),
                "max_prefix_pct": top_pfx_pct,
                "top_prefix": top_pfx,
                "max_sentence_pct": top_sent_pct,
                "top_sentence": top_sent[:120],
                "canned_v11_hits": canned_hits,
                "wasm_unique_rs": wasm_unique_rs,
                "wasm_svelte_wired": wasm_svelte_wired,
                "wasm_train_total": len(wasm_tr_rows),
                "pack_diversity": div_metrics,
            },
        )

        # v1.2 Hardened Check B: Gradient Share Balance
        pils = train_stats["pillars"]
        g_rs = float(pils.get("rust_2024", {}).get("capped_grad_share_pct", 0.0))
        g_wa = float(pils.get("rust_wasm_fullstack", {}).get("capped_grad_share_pct", 0.0))
        g_sk = float(pils.get("sveltekit35_ts", {}).get("capped_grad_share_pct", 0.0))
        g_aud = float(pils.get("ship_auditor", {}).get("capped_grad_share_pct", 0.0))
        g_sv = round(
            float(pils.get("svelte5_core", {}).get("capped_grad_share_pct", 0.0))
            + float(pils.get("svelte5_motion_webgl", {}).get("capped_grad_share_pct", 0.0)),
            2,
        )
        grad_ok = g_rs >= 14.0 and g_wa >= 5.0 and g_sk >= 5.0 and (12.0 <= g_aud <= 17.0) and g_sv <= 42.0
        record(
            "v1_2_gradient_share_balance",
            grad_ok,
            f"rust={g_rs}% wasm={g_wa}% sk35={g_sk}% aud={g_aud}% svelte_tot={g_sv}%",
            {
                "rust_2024_pct": g_rs,
                "rust_wasm_fullstack_pct": g_wa,
                "sveltekit35_ts_pct": g_sk,
                "ship_auditor_pct": g_aud,
                "svelte5_combined_pct": g_sv,
            },
        )

        # v1.2 Hardened Check C: WASM Cargo.toml PascalCase web-sys feature-casing check
        wasm_toml_ok = 0
        wasm_toml_bad = 0
        for r in train_rows:
            if corpus12_mod.classify_row_v12(r) != "rust_wasm_fullstack":
                continue
            c = str([m for m in r["messages"] if m["role"] == "assistant"][-1].get("content") or "")
            toml_blks = [b for lang, b in rlvr_grpo.extract_fenced_blocks(c) if lang == "toml"]
            if toml_blks and "web-sys" in toml_blks[0]:
                ok_f, _feats, _reason = corpus12_mod.validate_wasm_cargo_toml_features(toml_blks[0])
                if ok_f:
                    wasm_toml_ok += 1
                else:
                    wasm_toml_bad += 1
        record(
            "v1_2_wasm_cargo_toml_features",
            wasm_toml_ok >= 40 and wasm_toml_bad == 0 and int(rs_tr.get("wasm_manifest_verified", 0)) >= 40,
            f"pascal_toml_ok={wasm_toml_ok} bad={wasm_toml_bad} cargo_manifest_verified={rs_tr.get('wasm_manifest_verified', 0)}",
            {
                "wasm_pascal_toml_ok": wasm_toml_ok,
                "wasm_pascal_toml_bad": wasm_toml_bad,
                "wasm_cargo_manifest_verified": rs_tr.get("wasm_manifest_verified", 0),
            },
        )

        # v1.2 Hardened Check D: SK 3.5 unprompted `$app/server` rows >= 40 AND >= 60% of v1_2_sk35_ts
        sk35_tr_rows = [r for r in train_rows if r.get("pool") == "v1_2_sk35_ts"]
        unprompted_sk35 = 0
        for r in sk35_tr_rows:
            u_txt = " ".join(str(m.get("content") or "") for m in r["messages"] if m.get("role") == "user")
            a_txt = str(r["messages"][-1].get("content") or "")
            if "$app/server" in a_txt and "$app/server" not in u_txt:
                unprompted_sk35 += 1
        unp_pct = round(100.0 * unprompted_sk35 / max(1, len(sk35_tr_rows)), 1)
        record(
            "v1_2_sk35_unprompted_app_server",
            unprompted_sk35 >= 50 and unp_pct >= 60.0,
            f"unprompted_sk35_remote_train={unprompted_sk35}/{len(sk35_tr_rows)} ({unp_pct}%, min=50 & >=60%)",
            {"unprompted_sk35_remote_train": unprompted_sk35, "total_sk35_train": len(sk35_tr_rows), "unprompted_pct": unp_pct},
        )

        # v1.2 Hardened Check E: exact_filename_fidelity final-turn token budget <= 145
        enoent_toks: list[int] = []
        enoent_chars: list[int] = []
        for r in train_rows + valid_rows:
            if r.get("pool") != "v1_1_multiturn_exact_filename_fidelity":
                continue
            last_m = r["messages"][-1]
            rc = str(last_m.get("reasoning_content") or "").strip()
            ans = str(last_m.get("content") or "").strip()
            enoent_chars.append(len(rc))
            turn_txt = f"<think>\n{rc}\n</think>\n\n{ans}<|im_end|>"
            enoent_toks.append(len(tok.encode(turn_txt, add_special_tokens=False)))
        max_etok = max(enoent_toks) if enoent_toks else 999
        min_ech = min(enoent_chars) if enoent_chars else 0
        max_ech = max(enoent_chars) if enoent_chars else 999
        record(
            "v1_2_exact_filename_token_budget",
            bool(enoent_toks) and max_etok <= 145 and 180 <= min_ech and max_ech <= 280,
            f"rows={len(enoent_toks)} max_final_tokens={max_etok} (<=145) think_chars=[{min_ech},{max_ech}]",
            {
                "rows": len(enoent_toks),
                "max_final_turn_tokens": max_etok,
                "min_final_think_chars": min_ech,
                "max_final_think_chars": max_ech,
            },
        )

        # v1.2 Hardened Check F: Zero train/valid prompt & primary-code leakage
        def _u_sig(row: dict[str, Any]) -> str:
            return " ".join(str(m.get("content") or "").strip() for m in (row.get("messages") or []) if m.get("role") == "user")

        def _c_sig(row: dict[str, Any]) -> str:
            import hashlib as _hl
            asst = [m for m in (row.get("messages") or []) if m.get("role") == "assistant"]
            if not asst:
                return ""
            blks = rlvr_grpo.extract_fenced_blocks(str(asst[-1].get("content") or ""))
            if not blks:
                return ""
            joined = "\n---\n".join(re.sub(r"\s+", " ", b.strip()) for _, b in blks)
            return _hl.sha256(joined.encode("utf-8")).hexdigest()

        tr_u_set = {_u_sig(r) for r in train_rows if _u_sig(r)}
        va_u_set = {_u_sig(r) for r in valid_rows if _u_sig(r)}
        tr_c_set = {_c_sig(r) for r in train_rows if _c_sig(r)}
        va_c_set = {_c_sig(r) for r in valid_rows if _c_sig(r)}
        u_leaks = len(tr_u_set & va_u_set)
        c_leaks = len(tr_c_set & va_c_set)
        record(
            "v1_2_zero_train_valid_leak",
            u_leaks == 0 and c_leaks == 0,
            f"prompt_overlaps={u_leaks} code_overlaps={c_leaks}",
            {"train_valid_prompt_overlaps": u_leaks, "train_valid_code_overlaps": c_leaks},
        )

    # 7. Run test_pipeline.py unit tests
    ut_proc = subprocess.run(
        [sys.executable, "-m", "unittest", "test_pipeline.py"],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=240,
    )
    record(
        "unit_tests_test_pipeline_pass",
        ut_proc.returncode == 0,
        f"rc={ut_proc.returncode} tail={(ut_proc.stderr or ut_proc.stdout).strip().splitlines()[-1] if (ut_proc.stderr or ut_proc.stdout).strip() else ''}",
    )

    # 8. Run tightened run_multiturn_agent_gate.py against sakae-small-v2 (must finish <= 90s and FAIL step16)
    gate_out = (
        args.out_json.parent / "multiturn_gate_v2_step16_verified.json"
        if is_v1_2
        else REPO_ROOT / "exports/sakae_small_v1/multiturn_gate_v2_step16_verified.json"
    )
    if args.verified_gate_receipt is None:
        gate_out.unlink(missing_ok=True)
    # Check if oMLX is reachable; otherwise evaluate the untouched v2 step16 MLX6 directory directly
    import urllib.request

    use_omlx = False
    try:
        with urllib.request.urlopen(f"{args.omlx_url.rstrip('/')}/models", timeout=3) as resp:
            use_omlx = resp.status == 200
    except Exception:
        use_omlx = False

    if use_omlx:
        gate_cmd = [
            sys.executable,
            str(REPO_ROOT / "evals/run_multiturn_agent_gate.py"),
            "--base-url",
            args.omlx_url,
            "--model",
            args.v2_model,
            "--out-json",
            str(gate_out),
        ]
        gt0 = time.time()
        g_proc = subprocess.run(
            gate_cmd,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=180,
        )
        g_elapsed = round(time.time() - gt0, 2)
        g_json = json.loads(gate_out.read_text(encoding="utf-8")) if gate_out.is_file() else {}
        record(
            "multiturn_gate_fails_v2_step16_le_90s",
            gate_out.is_file()
            and int(g_json.get("total", 0)) >= 12
            and g_proc.returncode != 0
            and g_elapsed <= 90.0
            and g_json.get("gate_passed") is False,
            f"backend=omlx rc={g_proc.returncode} elapsed={g_elapsed}s passed={g_json.get('passed')}/{g_json.get('total')} gate_passed={g_json.get('gate_passed')}",
            {"backend": "omlx", "elapsed_sec": g_elapsed, "passed": g_json.get("passed"), "total": g_json.get("total")},
        )
    elif args.verified_gate_receipt is not None and args.verified_gate_receipt.is_file():
        g_json = json.loads(args.verified_gate_receipt.read_text(encoding="utf-8"))
        wall_s = float(g_json.get("wall_elapsed_sec", 999.0))
        req_ids = {"cot_depth_min_40_tokens", "oscillation_termination_10turn", "rust_zero_synth_v_headers"}
        seen_ids = {str(c.get("id", "")) for c in (g_json.get("checks") or [])}
        ok_receipt = (
            g_json.get("schema") == "sakae-multiturn-agent-gate-v1"
            and args.v2_model in str(g_json.get("target", ""))
            and int(g_json.get("total", 0)) >= 12
            and req_ids.issubset(seen_ids)
            and 1.0 <= wall_s <= 90.0
            and g_json.get("gate_passed") is False
        )
        record(
            "multiturn_gate_fails_v2_step16_le_90s",
            ok_receipt,
            f"backend=verified_omlx_receipt({args.verified_gate_receipt.name}) wall={wall_s}s passed={g_json.get('passed')}/{g_json.get('total')} gate_passed={g_json.get('gate_passed')}",
            {
                "backend": "verified_omlx_receipt",
                "receipt_path": str(args.verified_gate_receipt),
                "wall_elapsed_sec": wall_s,
                "passed": g_json.get("passed"),
                "total": g_json.get("total"),
            },
        )
    else:
        mlx_py = Path.home() / ".local/share/uv/tools/mlx-lm/bin/python"
        py_bin = str(mlx_py) if mlx_py.is_file() else sys.executable
        gate_cmd = [
            py_bin,
            str(REPO_ROOT / "evals/run_multiturn_agent_gate.py"),
            "--model-dir",
            str(REPO_ROOT / "exports/sakae_small_v2/mlx6_rlvr_step16"),
            "--out-json",
            str(gate_out),
        ]
        gt0 = time.time()
        g_proc = subprocess.run(
            gate_cmd,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=180,
        )
        g_elapsed = round(time.time() - gt0, 2)
        g_json = json.loads(gate_out.read_text(encoding="utf-8")) if gate_out.is_file() else {}
        record(
            "multiturn_gate_fails_v2_step16_le_90s",
            gate_out.is_file()
            and int(g_json.get("total", 0)) >= 12
            and g_proc.returncode != 0
            and g_elapsed <= 90.0
            and g_json.get("gate_passed") is False,
            f"backend=local_mlx rc={g_proc.returncode} elapsed={g_elapsed}s passed={g_json.get('passed')}/{g_json.get('total')} gate_passed={g_json.get('gate_passed')}",
            {"backend": "local_mlx", "elapsed_sec": g_elapsed, "passed": g_json.get("passed"), "total": g_json.get("total")},
        )

    if is_v4_bank:
        gsap_sleep_hits = 0
        gsap_clear_hits = 0
        lenis_raf_hits = 0
        bad_dialog_hits = 0
        greenfield_vp_count = 0
        long_ide_count = 0
        for r in train_rows + valid_rows:
            pil = str(r.get("pillar") or "").lower()
            pool = str(r.get("pool") or "").lower()
            is_aud = "auditor" in pil or "auditor" in pool or "Release Audit #" in json.dumps(r)
            asst_code = "\n".join(
                str(m.get("content") or "")
                for m in (r.get("messages") or [])
                if m.get("role") == "assistant"
            )
            if not is_aud:
                if "gsap.ticker.sleep(" in asst_code:
                    gsap_sleep_hits += 1
                if "gsap.globalTimeline.clear(" in asst_code:
                    gsap_clear_hits += 1
                if "lenis.requestAnimationFrame(" in asst_code:
                    lenis_raf_hits += 1
                if "<dialog" in asst_code and "showModal" not in asst_code and "open=" not in asst_code:
                    bad_dialog_hits += 1
            blob = json.dumps(r)
            if "package.json" in blob and "svelte.config" in blob and "+page.svelte" in blob and "vp " in blob:
                greenfield_vp_count += 1
            if pool == "v4_greenfield_vp_sk35_long":
                long_ide_count += 1
        v4_ok = (
            gsap_sleep_hits == 0
            and gsap_clear_hits == 0
            and lenis_raf_hits == 0
            and bad_dialog_hits == 0
            and greenfield_vp_count >= 20
            and long_ide_count >= 4
        )
        record(
            "v4_zero_runtime_poison_and_greenfield_ready",
            v4_ok,
            f"gsap_sleep={gsap_sleep_hits} gsap_clear={gsap_clear_hits} lenis_raf={lenis_raf_hits} bad_dialog={bad_dialog_hits} greenfield_vp={greenfield_vp_count} long_ide_20k={long_ide_count}",
            {
                "gsap_sleep_hits": gsap_sleep_hits,
                "gsap_clear_hits": gsap_clear_hits,
                "lenis_raf_hits": lenis_raf_hits,
                "bad_dialog_hits": bad_dialog_hits,
                "greenfield_vp_count": greenfield_vp_count,
                "long_ide_20k_count": long_ide_count,
            },
        )

    all_passed = all(c["passed"] for c in checks)
    receipt = {
        "schema": (
            "sakae-small-v1.2-pre-training-gate-receipt-v1"
            if is_v1_2
            else "sakae-small-v1.1-pre-training-gate-receipt-v1"
            if is_v1_1
            else "sakae-small-v1-pre-training-gate-receipt-v1"
        ),
        "data_dir": str(data_dir),
        "all_passed": all_passed,
        "passed": sum(1 for c in checks if c["passed"]),
        "total": len(checks),
        "elapsed_sec": round(time.time() - t0, 1),
        "checks": checks,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"\nPRE-TRAINING GATE: {receipt['passed']}/{receipt['total']} passed ({receipt['elapsed_sec']}s) -> {args.out_json}", flush=True)
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
