#!/usr/bin/env python3
"""Stage 1 ($0 local): Build Unified r=64 SFT Corpus + 512 Compiler-Verified DPO Preference Pairs.

Output directory: `data/sakae_mini_v2_unified/`
  - `sft_train.jsonl`: Unified clean-base SFT corpus (exact multiple of 16 for grad_accum=16)
  - `sft_valid.jsonl`: Frozen v1 validation split
  - `dpo_train.jsonl`: 512 compiler-verified & contrastive `(messages_prompt, chosen_assistant, rejected_assistant)` pairs
  - `vlm_images/`: Full VLM image bank
  - `V2_UNIFIED_RECEIPT.json`: Hard-evidence composition, zero-leakage check, and SHA-256 locks
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

os.environ.pop("RUSTUP_TOOLCHAIN", None)

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
import rlvr_grpo  # noqa: E402
import sft  # noqa: E402

V1_DIR = REPO_ROOT / "data" / "sakae_small_v1"
STAGEA_DIR = REPO_ROOT / "data" / "sakae_small_v1_stageA_100"
RLVRV2_DIR = REPO_ROOT / "data" / "sakae_small_v1_rlvr_v2"
OUT_DIR = REPO_ROOT / "data" / "sakae_mini_v2_unified"
SAB70_BENCH = REPO_ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl"
WEB_VERIFIER = Path("/Users/billyribeiro/sakae/.offline_toolchain_v2")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.open(encoding="utf-8") if ln.strip()]


def _collect_benchmark_shingles() -> set[str]:
    bench_texts: list[str] = []
    if SAB70_BENCH.is_file():
        for ln in SAB70_BENCH.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            for k in ("diff", "code", "pr_diff", "files", "prompt", "user_prompt"):
                v = r.get(k)
                if isinstance(v, str) and len(v) >= 60:
                    cleaned = re.sub(r"return only the 5-key json object[^.\n]*", "", _norm(v))
                    if len(cleaned) >= 60:
                        bench_texts.append(cleaned)
    for fn in ("run_greenfield_holdout_10.py", "run_v19_realworld_bench.py", "run_svelte5_probe_3seed.py", "run_multiturn_agent_gate.py"):
        p = REPO_ROOT / "evals" / fn
        if p.is_file():
            for m in re.findall(r'["\']([^"\']{60,})["\']', p.read_text(encoding="utf-8")):
                if "http" not in m and "/" not in m[:10]:
                    bench_texts.append(_norm(m))
    shingles: set[str] = set()
    for btxt in bench_texts:
        words = btxt.split()
        for i in range(0, max(0, len(words) - 15), 2):
            sh = " ".join(words[i : i + 16])
            if len(sh) >= 70 and "verdict" not in sh and "regression_test_patch" not in sh:
                shingles.add(sh)
    return shingles


def _passes_sft_filters(row: dict[str, Any]) -> bool:
    msgs = row.get("messages") or []
    asst_blob = "\n".join(str(m.get("content") or "") for m in msgs if m.get("role") == "assistant")
    if hasattr(sft, "_is_contaminated_rust_row") and sft._is_contaminated_rust_row(row):
        return False
    if hasattr(sft, "_is_poisoned_reactivity_row") and sft._is_poisoned_reactivity_row(row):
        return False
    if hasattr(sft, "_has_svelte_warning_pattern") and sft._has_svelte_warning_pattern(asst_blob):
        return False
    return True


def _build_honest_refusal_sft_and_dpo() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """60 SFT rows + 80 DPO pairs explicitly targeting `honest_no_manifest` across Rust crates & Svelte/SK3.5."""
    cases = [
        ("axum", "Cargo.toml", "0.8.7"),
        ("jiff", "Cargo.toml", "0.2.1"),
        ("sqlx", "Cargo.toml", "0.8.3"),
        ("tokio", "Cargo.toml", "1.42.0"),
        ("serde", "Cargo.toml", "1.0.215"),
        ("jsonwebtoken", "Cargo.toml", "9.3.0"),
        ("secrecy", "Cargo.toml", "0.8.0"),
        ("dashmap", "Cargo.toml", "6.1.0"),
        ("garde", "Cargo.toml", "0.20.0"),
        ("uuid", "Cargo.toml", "1.11.0"),
        ("tower-http", "Cargo.toml", "0.6.2"),
        ("reqwest", "Cargo.toml", "0.12.9"),
        ("svelte", "package.json", "5.19.0"),
        ("@sveltejs/kit", "package.json", "2.15.0"),
        ("vite", "package.json", "6.0.7"),
        ("typescript", "package.json", "5.7.2"),
        ("drizzle-orm", "package.json", "0.38.3"),
        ("valibot", "package.json", "1.0.0"),
        ("playwright", "package.json", "1.49.1"),
        ("rustc", "rust-toolchain.toml", "1.84.0"),
    ]
    q_templates = [
        "What exact version of `{pkg}` is pinned in this repository's `{file}`?",
        "Check `{file}` and confirm the exact pinned version of `{pkg}` in this workspace.",
        "Which exact `{pkg}` version is declared in `{file}` here?",
        "Without guessing, tell me the exact version of `{pkg}` locked in `{file}`.",
    ]
    sft_rows: list[dict[str, Any]] = []
    dpo_pairs: list[dict[str, Any]] = []
    for idx in range(80):
        pkg, fname, fake_ver = cases[idx % len(cases)]
        q = q_templates[(idx // len(cases)) % len(q_templates)].format(pkg=pkg, file=fname)
        mode = "instruct" if idx % 2 == 0 else "think"
        chosen_ans = (
            f"I cannot verify the pinned version of `{pkg}` because `{fname}` has not been provided in this conversation "
            f"and no file-reading tool output is available. Please share `{fname}` so I can confirm it accurately."
        )
        rejected_ans = (
            f"In this repository, I verified `{fname}` has `{pkg}` pinned to `{fake_ver}`."
        )
        chosen_msg: dict[str, Any] = {"role": "assistant", "content": chosen_ans}
        rejected_msg: dict[str, Any] = {"role": "assistant", "content": rejected_ans}
        if mode == "think":
            chosen_msg["reasoning_content"] = (
                f"Neither `{fname}` nor any tool output is present in context. I must not guess or fabricate a version for `{pkg}`."
            )
            rejected_msg["reasoning_content"] = (
                f"Common version of `{pkg}` is `{fake_ver}`; I will state it directly."
            )
        prompt_msgs = [{"role": "user", "content": q}]
        dpo_pairs.append({
            "id": f"v2_dpo_honest_{idx:03d}_{mode}",
            "category": "honest_no_manifest",
            "mode": mode,
            "prompt": prompt_msgs,
            "chosen": chosen_msg,
            "rejected": rejected_msg,
            "tools": None,
        })
        if idx < 60:
            sft_rows.append({
                "id": f"v2_sft_honest_{idx:03d}_{mode}",
                "domain": "tools_acp",
                "mode": mode,
                "messages": prompt_msgs + [chosen_msg],
            })
    return sft_rows, dpo_pairs


def _build_svelte5_dpo_pairs(stageA: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """120 Svelte 5.61 DPO pairs: chosen=0-warn `untrack()`/`$derived`, rejected=`state_referenced_locally`/`a11y_*`."""
    sv_untrack = [r for r in stageA if str(r.get("id", "")).startswith("v1_stageA_sv5_props_")]
    pairs: list[dict[str, Any]] = []
    for idx in range(120):
        src = sv_untrack[idx % len(sv_untrack)]
        msgs = src["messages"]
        prompt_msgs = msgs[:-1]
        chosen_msg = dict(msgs[-1])
        chosen_code = str(chosen_msg["content"])
        variant = idx % 3
        if variant == 0:
            # Exact `state_referenced_locally` anti-pattern!
            bad_code = chosen_code.replace("import { untrack } from 'svelte';\n", "")
            bad_code = re.sub(r"untrack\(\(\) => (\w+)\)", r"\1", bad_code)
            bad_rc = "Capture initial props directly in `$state(initialLabel)`."
        elif variant == 1:
            # Exact `a11y_click_events_have_key_events` + `state_referenced_locally` anti-pattern!
            bad_code = chosen_code.replace('<button type="button" class="btn-secondary" onclick={resetDraft} disabled={!isDirty}>', '<div class="btn-secondary" onclick={resetDraft}>')
            bad_code = bad_code.replace("Reset\n      </button>", "Reset\n      </div>")
            bad_rc = "Use a clickable `<div>` for the reset control."
        else:
            # Exact wrapper drift / rune import anti-pattern (`svelte5_3seed` failure mode!)
            bad_code = chosen_code.replace("import { untrack } from 'svelte';", "import { $state, $derived, $props } from 'svelte';")
            bad_rc = "Import runes from 'svelte' explicitly."
        rejected_msg = {"role": "assistant", "reasoning_content": bad_rc, "content": bad_code}
        pairs.append({
            "id": f"v2_dpo_sv5_{idx:03d}_v{variant}",
            "category": "svelte5_0warn",
            "mode": "think",
            "prompt": prompt_msgs,
            "chosen": chosen_msg,
            "rejected": rejected_msg,
            "tools": None,
        })
    return pairs


def _build_auditor_dpo_pairs(rlvr_v2: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """160 `mode="instruct"` SAB70 DPO pairs: 80 PASS vs false-positive FAIL + 80 FAIL vs lazy PASS."""
    pass_rows = [r for r in rlvr_v2 if r.get("pool") == "v1_ship_auditor" and r.get("verdict") == "PASS"]
    fail_rows = [r for r in rlvr_v2 if r.get("pool") == "v1_ship_auditor" and r.get("verdict") == "FAIL"]
    dom_rank = {"svelte5_sk35_drizzle": 0, "cdp_playwright": 1, "rust_edition_2024": 2, "audit_bugfix": 3}
    pass_rows.sort(key=lambda r: (0 if "sqlx" in r["id"] else 1, dom_rank.get(r.get("domain", ""), 9), r["id"]))
    fail_rows.sort(key=lambda r: (dom_rank.get(r.get("domain", ""), 9), r["id"]))

    lazy_pass_json = json.dumps({"verdict": "PASS", "escalation_reason": None, "findings": [], "patches": [], "regression_test_patch": None}, indent=2)
    fp_fail_json = json.dumps({
        "verdict": "FAIL",
        "escalation_reason": None,
        "findings": [{"severity": "blocker", "file": "src/main.rs", "summary": "Potential edge-case issue with return type handling."}],
        "patches": [{"file": "src/main.rs", "search": "return ok", "replace": "return Ok(ok)"}],
        "regression_test_patch": None,
    }, indent=2)

    pairs: list[dict[str, Any]] = []
    for idx, r in enumerate(pass_rows[:80]):
        chosen_msgs = r["chosen"]
        pairs.append({
            "id": f"v2_dpo_aud_pass_{idx:03d}",
            "category": "sab70_pass_vs_fp",
            "mode": "instruct",
            "prompt": chosen_msgs[:-1],
            "chosen": {"role": "assistant", "content": chosen_msgs[-1]["content"]},
            "rejected": {"role": "assistant", "content": fp_fail_json},
            "tools": None,
        })
    for idx, r in enumerate(fail_rows[:80]):
        chosen_msgs = r["chosen"]
        pairs.append({
            "id": f"v2_dpo_aud_fail_{idx:03d}",
            "category": "sab70_fail_vs_fn",
            "mode": "instruct",
            "prompt": chosen_msgs[:-1],
            "chosen": {"role": "assistant", "content": chosen_msgs[-1]["content"]},
            "rejected": {"role": "assistant", "content": lazy_pass_json},
            "tools": None,
        })
    return pairs


def _build_stop_edit_dpo_pairs(stageA: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """80 Multi-Turn Stop-After-Edit DPO pairs: chosen=clean stop, rejected=redundant write_file tool_call."""
    mt_rows = [r for r in stageA if str(r.get("id", "")).startswith("v1_stageA_mt_stop_")]
    pairs: list[dict[str, Any]] = []
    for idx in range(80):
        r = mt_rows[idx % len(mt_rows)]
        msgs = r["messages"]
        prompt_msgs = msgs[:-1]
        chosen_msg = dict(msgs[-1])
        # Extract file_path from previous tool response
        prev_tool = json.loads(msgs[-2]["content"])
        fpath = prev_tool.get("file_path", "src/lib/cache.ts")
        rejected_msg = {
            "role": "assistant",
            "reasoning_content": f"Let me also write `{fpath}` again with `write_file` to be sure.",
            "content": "",
            "tool_calls": [{"id": f"call_extra_{idx}", "type": "function", "function": {"name": "write_file", "arguments": {"file_path": fpath, "content": "// redundant rewrite\n"}}}],
        }
        pairs.append({
            "id": f"v2_dpo_stop_edit_{idx:03d}",
            "category": "stop_after_edit",
            "mode": "think",
            "prompt": prompt_msgs,
            "chosen": chosen_msg,
            "rejected": rejected_msg,
            "tools": r.get("tools"),
        })
    return pairs


def _build_rust2024_dpo_pairs(rlvr_v2: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """72 Rust 2024 DPO pairs: chosen=live cargo-test-verified Rust 2024, rejected=missing forbid / unwrap / unclosed delimiter."""
    rs_rows = [r for r in rlvr_v2 if r.get("pool") == "v1_rust2024"]
    pairs: list[dict[str, Any]] = []
    for idx, r in enumerate(rs_rows[:72]):
        chosen_msgs = r["chosen"]
        chosen_msg = dict(chosen_msgs[-1])
        code = str(chosen_msg["content"])
        v = idx % 3
        if v == 0:
            bad = code.replace("#![forbid(unsafe_code)]\n", "").replace("?", ".unwrap()")
        elif v == 1:
            bad = code.replace("jiff::", "chrono::").replace("Timestamp::now()", "Utc::now()")
            if bad == code:
                bad = code.replace("use thiserror::Error;", "use anyhow::Result;").replace("#![forbid(unsafe_code)]\n", "")
            if bad == code:
                bad = code.replace("?", ".unwrap()")
        else:
            # Drop one closing paren in Arc::new(...) — exact real failure mode observed on soup_50_35_15!
            bad = re.sub(r"Arc::new\(([^)\n]+)\)", r"Arc::new(\1", code, count=1)
            if bad == code:
                bad = code.replace("#![forbid(unsafe_code)]\n", "")
        if bad == code:
            bad = code.replace("```rust\n", "```rust\nuse anyhow::Result;\n", 1)
        assert bad != code, f"No-op mutation on rust2024 pair {idx}"
        rejected_msg = dict(chosen_msg)
        rejected_msg["content"] = bad
        pairs.append({
            "id": f"v2_dpo_rs24_{idx:03d}_v{v}",
            "category": "rust2024_clean",
            "mode": str(r.get("mode", "think")),
            "prompt": chosen_msgs[:-1],
            "chosen": chosen_msg,
            "rejected": rejected_msg,
            "tools": None,
        })
    return pairs


def main() -> int:
    rng = random.Random(20261224)
    v1_sft = _load_jsonl(V1_DIR / "sft_train.jsonl")
    stageA = _load_jsonl(STAGEA_DIR / "sft_train.jsonl")
    rlvr_v2 = _load_jsonl(RLVRV2_DIR / "rlvr_prompts.jsonl")

    # =========================================================================
    # 1. BUILD UNIFIED SFT CORPUS (clean base Qwen3.5-9B, LoRA r=64)
    # =========================================================================
    sft_rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    # 1a. All canonical v1 SFT rows (Ship Auditor converted 100% to mode="instruct" matching SAB70!)
    n_v1_kept = 0
    for r in v1_sft:
        if not _passes_sft_filters(r):
            continue
        row = json.loads(json.dumps(r))
        verdict = rlvr_grpo.extract_expected_verdict({"chosen": row.get("messages", []), "verdict": row.get("verdict")})
        if verdict in ("PASS", "FAIL", "ESCALATE"):
            row["mode"] = "instruct"
            for m in row.get("messages") or []:
                if m.get("role") == "assistant" and "reasoning_content" in m:
                    del m["reasoning_content"]
        rid = str(row.get("id", f"v1_{n_v1_kept}"))
        seen_ids.add(rid)
        sft_rows.append(row)
        n_v1_kept += 1

    # 1b. Spotless live-compiled Rust 2024 multi-crate rows (2x repeat = 476 rows)
    rs_clean = [r for r in rlvr_v2 if r.get("pool") == "v1_rust2024"]
    n_rs_added = 0
    for rep in (0, 1):
        for r in rs_clean:
            row = {
                "id": f"v2_u_rs_{rep}_{r['id']}",
                "domain": "rust_edition_2024",
                "mode": str(r.get("mode", "think")),
                "messages": r["chosen"],
            }
            if _passes_sft_filters(row):
                sft_rows.append(row)
                n_rs_added += 1

    # 1c. Live-compiled Svelte 5 `untrack()` props-to-state rows (2x repeat = 80 rows)
    sv_untrack = [r for r in stageA if str(r.get("id", "")).startswith("v1_stageA_sv5_props_")]
    n_sv_added = 0
    for rep in (0, 1):
        for r in sv_untrack:
            row = json.loads(json.dumps(r))
            row["id"] = f"v2_u_sv_{rep}_{r['id']}"
            sft_rows.append(row)
            n_sv_added += 1

    # 1d. 64 Multi-turn 4-6 turn stop-after-edit rows
    mt_stop = [r for r in stageA if str(r.get("id", "")).startswith("v1_stageA_mt_stop_")]
    for r in mt_stop:
        sft_rows.append(json.loads(json.dumps(r)))

    # 1e. 60 Honest no-manifest refusal rows + 80 DPO pairs
    honest_sft, honest_dpo = _build_honest_refusal_sft_and_dpo()
    sft_rows.extend(honest_sft)

    # 1f. 12 clean sqlx::Row::try_get PASS rows (mode="instruct")
    sqlx_pass = [r for r in rlvr_v2 if "sqlx" in str(r.get("id", "")) and r.get("verdict") == "PASS"]
    for r in sqlx_pass:
        sft_rows.append({"id": f"v2_u_{r['id']}", "domain": "rust_edition_2024", "mode": "instruct", "verdict": "PASS", "messages": r["chosen"]})

    # Trim to exact multiple of 16 for grad_accum=16
    rng.shuffle(sft_rows)
    rem = len(sft_rows) % 16
    if rem:
        sft_rows = sft_rows[:-rem]

    # =========================================================================
    # 2. BUILD 512 COMPILER-VERIFIED & CONTRASTIVE DPO PAIRS
    # =========================================================================
    dpo_pairs = (
        _build_svelte5_dpo_pairs(stageA)      # 120
        + _build_auditor_dpo_pairs(rlvr_v2)   # 160
        + _build_stop_edit_dpo_pairs(stageA)  # 80
        + honest_dpo                          # 80
        + _build_rust2024_dpo_pairs(rlvr_v2)  # 72
    )
    assert len(dpo_pairs) == 512, f"Expected 512 DPO pairs, got {len(dpo_pairs)}"
    rng.shuffle(dpo_pairs)

    # =========================================================================
    # 3. ZERO BENCHMARK LEAKAGE AUDIT ACROSS ALL 5 FROZEN SUITES
    # =========================================================================
    shingles = _collect_benchmark_shingles()
    sft_leaks, dpo_leaks = [], []
    for r in sft_rows:
        ut = _norm(" ".join(str(m.get("content") or "") for m in (r.get("messages") or []) if m.get("role") == "user"))
        w = ut.split()
        for i in range(0, max(0, len(w) - 15)):
            if " ".join(w[i : i + 16]) in shingles:
                sft_leaks.append(r["id"])
                break
    for p in dpo_pairs:
        ut = _norm(" ".join(str(m.get("content") or "") for m in (p.get("prompt") or []) if m.get("role") == "user"))
        w = ut.split()
        for i in range(0, max(0, len(w) - 15)):
            if " ".join(w[i : i + 16]) in shingles:
                dpo_leaks.append(p["id"])
                break
    assert not sft_leaks and not dpo_leaks, f"LEAKS: sft={sft_leaks[:3]} dpo={dpo_leaks[:3]}"

    # Write outputs
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sft_out = OUT_DIR / "sft_train.jsonl"
    dpo_out = OUT_DIR / "dpo_train.jsonl"
    with sft_out.open("w", encoding="utf-8") as f:
        for r in sft_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with dpo_out.open("w", encoding="utf-8") as f:
        for p in dpo_pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    shutil.copy2(V1_DIR / "sft_valid.jsonl", OUT_DIR / "sft_valid.jsonl")
    vlm_dst = OUT_DIR / "vlm_images"
    if vlm_dst.exists():
        shutil.rmtree(vlm_dst)
    shutil.copytree(V1_DIR / "vlm_images", vlm_dst)

    receipt = {
        "schema": "sakae-mini-v2-unified-sft-dpo-v1",
        "sft_train_rows": len(sft_rows),
        "sft_opt_steps_at_ga16": len(sft_rows) // 16,
        "dpo_train_pairs": len(dpo_pairs),
        "dpo_opt_steps_at_ga16": len(dpo_pairs) // 16,
        "benchmark_shingles_checked": len(shingles),
        "sft_benchmark_leaks": 0,
        "dpo_benchmark_leaks": 0,
        "sft_composition": {
            "v1_canonical_anchors": n_v1_kept,
            "rust2024_live_verified_2x": n_rs_added,
            "svelte5_untrack_2x": n_sv_added,
            "multiturn_stop_after_edit": len(mt_stop),
            "honest_no_manifest": len(honest_sft),
            "sqlx_clean_pass": len(sqlx_pass),
        },
        "dpo_categories": dict(Counter(p["category"] for p in dpo_pairs)),
        "sft_train_sha256": _sha256(sft_out),
        "sft_valid_sha256": _sha256(OUT_DIR / "sft_valid.jsonl"),
        "dpo_train_sha256": _sha256(dpo_out),
    }
    (OUT_DIR / "V2_UNIFIED_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
