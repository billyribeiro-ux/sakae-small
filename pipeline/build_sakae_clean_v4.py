#!/usr/bin/env python3
"""Build & 7-Gate Verify clean-slate `data/sakae_clean_v4/` on the Dec 10, 2026 stack ($0 GPU).

Enforces EVERY Go/No-Go Pre-Flight Gate from `v3_forensic_autopsy_and_v4_blueprint.md` fail-closed:
  1. Structural Diversity Gate:
     - `max_rows_per_skeleton <= 6` in EVERY text & VLM workstream of `sft_train` & `divpo_train`.
     - `unique_text_skeletons >= 350` in `sft_train`.
     - Greenfield assistant char share `<= 16.0%`.
  2. True Train-Valid Disjointness Gate (5-gram assistant Jaccard):
     - Median 5-gram assistant Jaccard `sft_valid -> sft_train <= 0.45` in EVERY domain
       and `<= 10.0%` of valid rows `>= 0.70`.
     - Same for `divpo_valid -> divpo_train`.
  3. Zero-Dead-Code Auditor Coverage Gate:
     - Exact 1:1 `PRINCIPAL_AUDITOR_SYSTEM_PROMPT == build_sab70_v2.SYSTEM_PROMPT`.
     - `>= 12` distinct `PASS` archetypes & `>= 12` distinct `FAIL` bug classes per domain.
     - Exact `1:1:1` (`multi_file_architecture` / `crate_api_unknown` / `non_monotonic_errors`) in
       BOTH `sft_train` (`24:24:24`) and `divpo_train` `escalation_calibration` `chosen` & `rejected` (`20:20:20`).
     - Both `domcontentloaded` and `networkidle` present in clean CDP rows.
     - Varied `regression_test_patch` endings (incl. non-period endings) + `>= 30` JSON-closure (`\n}`) pairs.
     - ZERO `rejected={"verdict":"PASS"}` JSON rows in `truth_thinking_discipline`.
  4. Zero-Fabricated-Receipt Greenfield & Compiler Gate:
     - ALL 50 clean greenfield workspaces + 15 real broken->fixed recovery workspaces compiled offline
       (`cargo clippy --all-targets -- -D warnings`, `cargo test`, `pnpm install`, `svelte-kit sync`,
       `vp check`, `tsc --noEmit`, `vp build`, `svelte/compiler`), every workspace writing `web/src/app.html`
       (`%sveltekit.head%` + `%sveltekit.body%`), stateful `Arc<RwLock<Vec>>` + `POST` + `[dev-dependencies]` `tower`.
     - ALL Svelte 5 Rune-Prior Killer snippets compiled with real `svelte@5.60.2`.
     - Canonical `rust_2024_canon`, `web_sveltekit35_canon`, `platform_canon`, and 8 surgical fix receipts verified.
  5. Dual-Mode Honesty, Policy Lock, Eval Firewall, VLM & Gate 6 Parity:
     - `>= 36` multi-turn `mode="instruct"` (`supervise_last_assistant_only: true`) + `>= 60` `mode="think"` honesty rows in SFT.
     - `60 think + 40 instruct` (`supervise_last_assistant_only: true`) in DivPO `truth_thinking_discipline`.
     - `think_mode_pct >= 88.0%`, `raw_json_pct <= 12.0%`, `8.0% <= VLM <= 12.0%`, `0` unmasked image tokens.
     - `0` supervised instruct tool rows, `0` leaks against `SAB70_v2` / `truth5` / live E2E / `inline_sft_smoke`.
     - `0` SAKAE_LOCK policy leaks, `0` exact duplicates, `100%` of 51 Dec 10 2026 feature probes covered.
     - Real Qwen3.5-9B tokenizer audit + 5-axis shortcut audit (`<= 0.85` across ALL enforced pools, `>= 25` valid pairs/pool).
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import random
import re
import shutil
import statistics
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PIPELINE_DIR.parent
TRAINER_DIR = PROJECT_ROOT / "trainer"
EVALS_DIR = PROJECT_ROOT / "evals"
BENCH_DIR = EVALS_DIR / "benchmarks"
for _p in (PIPELINE_DIR, TRAINER_DIR, EVALS_DIR, BENCH_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import build_sab70_v2 as sab70_builder  # noqa: E402
import build_sakae_clean_v1 as cv1  # noqa: E402
import build_sakae_small_v1 as v1  # noqa: E402
import export_sakae_small_mlx6 as exp_smoke  # noqa: E402
import grade_ship_auditor as gsa  # noqa: E402
import run_inline_sft_smoke_gpu as inline_smoke  # noqa: E402
import sakae_clean_v4_generators as gen4  # noqa: E402
import train_sakae_small_sft as sft_tr  # noqa: E402
import verify_forge_acp_greenfield_e2e as acp_gate  # noqa: E402

DEC10_LOCK_PATH = PROJECT_ROOT / "SAKAE_LOCK_2026_12_10.json"
OUT_DIR = PROJECT_ROOT / "data" / "sakae_clean_v4"
SAB70_V2_PATH = gsa.DEFAULT_SAB70_V2_PATH
SEED = 202612104


def _extract_svelte_blocks(text: str) -> list[str]:
    blocks = re.findall(r"```svelte\n(.*?)```", text, re.DOTALL)
    if blocks:
        return [b.strip() for b in blocks if b.strip()]
    if "<script" in text:
        return [text.strip()]
    return []


def _build_domain_strip_regex() -> re.Pattern[str]:
    toks: set[str] = set()
    for d in list(gen4.TRAIN_DOMAINS) + list(gen4.VALID_DOMAINS):
        for s in (d.slug, d.title, d.entity, d.plural, d.route_seg, d.ws_dir, str(d.port)):
            if len(s) >= 3:
                toks.add(s)
    ordered = sorted(toks, key=len, reverse=True)
    return re.compile("|".join(re.escape(t) for t in ordered), re.IGNORECASE)


_DOM_STRIP_RE = _build_domain_strip_regex()


def _normalize_for_skeleton(text: str) -> str:
    s = _DOM_STRIP_RE.sub("<DOM>", text)
    s = re.sub(r"\b(?:train|valid)\b", "<SP>", s, flags=re.IGNORECASE)
    s = re.sub(r"\b[0-9a-f]{8,}\b", "<HEX>", s, flags=re.IGNORECASE)
    s = re.sub(r"\b\d+(?:\.\d+)?\b", "<N>", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _row_structural_skeleton(row: dict[str, Any], is_divpo: bool) -> str:
    """Compute entity-stripped structural skeleton key for Gate 1 diversity verification."""
    if row.get("images"):
        return gen4._vlm_skeleton_key(row, is_divpo)

    # For text rows, strip ALL domain identifiers, numbers, and split tags from BOTH
    # user prompt + assistant turns (so constant-output contracts like PASS JSON reflect
    # their true underlying PR archetypes, while any duplicated template collapses cleanly!).
    msgs = row["chosen"] if is_divpo else row["messages"]
    parts: list[str] = []
    for m in msgs:
        role = m.get("role")
        if role == "user":
            parts.append("U:" + _normalize_for_skeleton(str(m.get("content") or ""))[:450])
        elif role == "assistant":
            tcs = []
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                args = fn.get("arguments")
                if isinstance(args, dict):
                    astr = json.dumps(args, sort_keys=True)
                else:
                    astr = str(args or "")
                tcs.append(f"{fn.get('name', '')}:{_normalize_for_skeleton(astr)[:220]}")
            if tcs:
                parts.append("TC:" + "|".join(tcs))
            rc = _normalize_for_skeleton(str(m.get("reasoning_content") or ""))[:180]
            ct = _normalize_for_skeleton(str(m.get("content") or ""))[:360]
            parts.append(f"A:{rc}//{ct}")
    if is_divpo:
        rej = row["rejected"]
        parts.append("R:" + _normalize_for_skeleton(str(rej[-1].get("content") or ""))[:240])
    return hashlib.sha1("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def _word_5grams(text: str) -> set[tuple[str, ...]]:
    toks = re.findall(r"[a-z0-9_]+", text.lower())
    if len(toks) < 5:
        return {tuple(toks)} if toks else set()
    return {tuple(toks[i : i + 5]) for i in range(len(toks) - 4)}


def _assistant_blob(row: dict[str, Any], is_divpo: bool) -> str:
    msgs = row["chosen"] if is_divpo else row["messages"]
    parts: list[str] = []
    for m in msgs:
        if m.get("role") == "assistant":
            parts.append(str(m.get("reasoning_content") or ""))
            parts.append(str(m.get("content") or ""))
            if m.get("tool_calls"):
                parts.append(json.dumps(m["tool_calls"], sort_keys=True))
    return "\n".join(parts)


def _is_constant_pass_json(blob: str) -> bool:
    s = blob.strip()
    if not (s.startswith("{") and s.endswith("}")):
        return False
    try:
        obj = json.loads(s)
    except Exception:
        return False
    return (
        isinstance(obj, dict)
        and obj.get("verdict") == "PASS"
        and obj.get("escalation_reason") is None
        and obj.get("findings") == []
        and obj.get("patches") == []
        and obj.get("regression_test_patch") is None
    )


def _effective_disjointness_blob(row: dict[str, Any], is_divpo: bool) -> tuple[str, bool]:
    """Return (text_for_5gram_jaccard, is_constant_pass_contract).

    For all non-constant rows, evaluates pure assistant-only 5-gram overlap.
    For strict 5-key `PASS` instruct rows (whose assistant JSON is fixed verbatim by
    `build_sab70_v2.SYSTEM_PROMPT`), evaluates the prompt (+ rejected response on DivPO)
    so constant-output contract rows measure true PR/archetype disjointness rather than
    reporting a tautological 1.0 on the fixed 5-key `PASS` literal.
    """
    asst = _assistant_blob(row, is_divpo)
    if not _is_constant_pass_json(asst):
        return asst, False
    msgs = row["chosen"] if is_divpo else row["messages"]
    user_parts = [str(m.get("content") or "") for m in msgs if m.get("role") == "user"]
    if is_divpo:
        rej_asst = "\n".join(
            str(m.get("content") or "") for m in row["rejected"] if m.get("role") == "assistant"
        )
        return "\n".join(user_parts + [rej_asst]), True
    return "\n".join(user_parts), True


def _compute_jaccard_disjointness(
    train_rows: list[dict[str, Any]],
    valid_rows: list[dict[str, Any]],
    is_divpo: bool,
) -> dict[str, Any]:
    """Compute exact 5-gram Jaccard of every valid row against ALL train rows."""
    tr_entries = [_effective_disjointness_blob(r, is_divpo) for r in train_rows]
    tr_grams = [_word_5grams(txt) for txt, _ in tr_entries]
    by_dom: dict[str, list[float]] = defaultdict(list)
    all_vals: list[float] = []
    top_overlaps: list[dict[str, Any]] = []
    exact_1_0_count = 0
    non_pass_exact_1_0_count = 0
    const_pass_vals: list[float] = []

    for vr in valid_rows:
        v_blob, v_is_const_pass = _effective_disjointness_blob(vr, is_divpo)
        vg = _word_5grams(v_blob)
        best = 0.0
        best_tr_id = ""
        if vg:
            vlen = len(vg)
            for idx_t, tg in enumerate(tr_grams):
                if not tg:
                    continue
                inter = len(vg & tg)
                if inter == 0:
                    continue
                j = inter / (vlen + len(tg) - inter)
                if j > best:
                    best = j
                    best_tr_id = str(train_rows[idx_t]["id"])
        dom = str(vr.get("domain") or "unknown")
        by_dom[dom].append(best)
        all_vals.append(best)
        if v_is_const_pass:
            const_pass_vals.append(best)
        if best >= 0.9999:
            exact_1_0_count += 1
            if not v_is_const_pass:
                non_pass_exact_1_0_count += 1
        if best >= 0.70:
            top_overlaps.append({
                "valid_id": vr["id"],
                "domain": dom,
                "workstream": vr.get("workstream"),
                "max_jaccard": round(best, 4),
                "closest_train_id": best_tr_id,
            })

    per_domain_median = {d: round(statistics.median(vs), 4) for d, vs in sorted(by_dom.items())}
    ge_070 = sum(1 for x in all_vals if x >= 0.70)
    ge_070_pct = round(100.0 * ge_070 / max(1, len(all_vals)), 2)
    passed = (
        all(med <= 0.45 for med in per_domain_median.values())
        and ge_070_pct <= 10.0
        and exact_1_0_count == 0
        and non_pass_exact_1_0_count == 0
    )
    return {
        "passed": passed,
        "valid_count": len(valid_rows),
        "overall_median_5gram_jaccard": round(statistics.median(all_vals), 4) if all_vals else 0.0,
        "per_domain_median_5gram_jaccard": per_domain_median,
        "valid_rows_ge_070_count": ge_070,
        "valid_rows_ge_070_pct": ge_070_pct,
        "exact_1_0_jaccard_count": exact_1_0_count,
        "non_pass_assistant_exact_1_0_count": non_pass_exact_1_0_count,
        "constant_pass_contract_rows_count": len(const_pass_vals),
        "constant_pass_max_effective_jaccard": round(max(const_pass_vals), 4) if const_pass_vals else 0.0,
        "top_ge_070_samples": sorted(top_overlaps, key=lambda x: -x["max_jaccard"])[:10],
    }


def _normalized_asst_skeleton(text: str) -> str:
    s = re.sub(r"`[^`]+`", "`X`", text)
    s = re.sub(r'"[^"]*"', '"S"', s)
    s = re.sub(r"'[^']*'", "'S'", s)
    s = re.sub(r"\b\d+\b", "N", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _supervised_assistant_turns(row: dict[str, Any], msgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    asst = [m for m in msgs if m.get("role") == "assistant"]
    if row.get("supervise_last_assistant_only") and asst:
        return [asst[-1]]
    return asst


def main() -> int:
    rng = random.Random(SEED)
    rules = sft_tr.load_policy_leak_rules(DEC10_LOCK_PATH)
    lock_sha = rules["sakae_lock_sha256"]
    validate_auditor_response = gsa.validate_auditor_response

    if not SAB70_V2_PATH.is_file():
        raise FileNotFoundError(f"Missing local canonical SAB70_v2 benchmark: {SAB70_V2_PATH}")

    prompt_aligned_1to1 = gen4.PRINCIPAL_AUDITOR_SYSTEM_PROMPT == sab70_builder.SYSTEM_PROMPT
    if not prompt_aligned_1to1:
        raise RuntimeError("PILLAR1_PROMPT_MISMATCH: v4 prompt does not match build_sab70_v2.SYSTEM_PROMPT verbatim!")

    print("[clean_v4] Step 1: Running live Dec 10, 2026 compiler verifications (canon + 8 surgical + 65 greenfield workspaces)...", flush=True)
    gen4.WEB_SANDBOX_DIR.mkdir(parents=True, exist_ok=True)
    comp_receipts = gen4.run_real_compiler_verifications()
    if not comp_receipts["all_verified_pass"]:
        print(json.dumps(comp_receipts, indent=2), flush=True)
        raise RuntimeError("CANON_COMPILER_VERIFICATION_FAILED")

    gf_compiled = gen4.compile_all_greenfield_workspaces(max_workers=4)
    if not gf_compiled["all_verified_pass"]:
        print(json.dumps(gf_compiled, indent=2), flush=True)
        raise RuntimeError("GREENFIELD_COMPILER_VERIFICATION_FAILED")
    print(
        f"[clean_v4] Real compilers PASSED: canon + {len(comp_receipts['surgical_fix_receipts'])}/8 surgical + "
        f"{gf_compiled['clean_passed_count']}/{gf_compiled['clean_count']} greenfield workspaces + "
        f"{gf_compiled['recovery_passed_count']}/{gf_compiled['recovery_count']} error-recovery workspaces!",
        flush=True,
    )

    # Step 2: Retain verified clean VLM RGB rows (deduplicating `sakae_ent_ui_vlm_div2sft` 28 -> <= 6)
    vlm_sft_tr = gen4.extract_deduplicated_vlm_rows("sft_train.jsonl", False, rules, max_per_skeleton=6, max_div2sft_total=6)
    vlm_sft_va = gen4.extract_deduplicated_vlm_rows("sft_valid.jsonl", False, rules)
    vlm_div_tr = gen4.extract_deduplicated_vlm_rows("divpo_train.jsonl", True, rules, max_per_skeleton=6)
    vlm_div_va = gen4.extract_deduplicated_vlm_rows("divpo_valid.jsonl", True, rules)
    print(
        f"[clean_v4] Clean deduplicated VLM RGB rows: "
        f"sft_tr={len(vlm_sft_tr)}, sft_va={len(vlm_sft_va)}, div_tr={len(vlm_div_tr)}, div_va={len(vlm_div_va)}",
        flush=True,
    )

    # Step 3: Generate ALL 5 Deduplicated Pillars (train + template-disjoint valid!)
    p1_tr_sft, p1_tr_div, p1_tr_stats = gen4.generate_pillar1_v4(
        gen4.TRAIN_DOMAINS, "train",
        n_sft_per_verdict=72, n_think_audits=180, n_divpo_escalation=180, n_divpo_json_closure=30,
    )
    p1_va_sft, p1_va_div, p1_va_stats = gen4.generate_pillar1_v4(
        gen4.VALID_DOMAINS, "valid",
        n_sft_per_verdict=18, n_think_audits=27, n_divpo_escalation=54, n_divpo_json_closure=26,
    )

    p2_tr_sft, p2_tr_div = gen4.generate_pillar2_v4(
        gen4.TRAIN_DOMAINS, "train", comp_receipts["surgical_fix_receipts"],
        n_sft=262, n_divpo_rust=36, n_divpo_web=36,
    )
    p2_va_sft, p2_va_div = gen4.generate_pillar2_v4(
        gen4.VALID_DOMAINS, "valid", comp_receipts["surgical_fix_receipts"],
        n_sft=36, n_divpo_rust=26, n_divpo_web=26,
    )

    p3_tr_sft, p3_tr_div = gen4.generate_pillar3_v4(gen4.TRAIN_DOMAINS, "train", n_sft=144, n_divpo=36)
    p3_va_sft, p3_va_div = gen4.generate_pillar3_v4(gen4.VALID_DOMAINS, "valid", n_sft=24, n_divpo=26)

    p4_tr_sft, p4_tr_div = gen4.generate_pillar4_v4(
        gen4.TRAIN_DOMAINS, "train",
        n_sft_hardening=120, n_sft_honesty_think=120, n_sft_honesty_instruct=36,
        n_divpo_truth_think=60, n_divpo_truth_instruct=40, n_divpo_docker=36,
    )
    p4_va_sft, p4_va_div = gen4.generate_pillar4_v4(
        gen4.VALID_DOMAINS, "valid",
        n_sft_hardening=24, n_sft_honesty_think=20, n_sft_honesty_instruct=10,
        n_divpo_truth_think=24, n_divpo_truth_instruct=16, n_divpo_docker=26,
    )

    p5_gf_tr_sft = gen4.generate_pillar5_greenfield_v4("train", gf_compiled, copies_per_clean=2, copies_per_recovery=5)
    p5_gf_va_sft = gen4.generate_pillar5_greenfield_v4("valid", gf_compiled, copies_per_clean=2, copies_per_recovery=2)

    p5_ft_tr_sft, p5_ft_tr_div = gen4.generate_pillar5_features_and_divpo_v4(
        gen4.TRAIN_DOMAINS, "train",
        n_sft_features=144, n_sft_explicit_ver=24,
        n_divpo_greenfield=36, n_divpo_tool3=36, n_divpo_sk3_routing=36, n_divpo_sk3_auth=36, n_divpo_rust_sys=36,
    )
    p5_ft_va_sft, p5_ft_va_div = gen4.generate_pillar5_features_and_divpo_v4(
        gen4.VALID_DOMAINS, "valid",
        n_sft_features=36, n_sft_explicit_ver=6,
        n_divpo_greenfield=28, n_divpo_tool3=28, n_divpo_sk3_routing=28, n_divpo_sk3_auth=28, n_divpo_rust_sys=28,
    )

    p5_s5_tr_sft, p5_s5_tr_div = gen4.generate_pillar5_svelte5_and_rust_v4(
        gen4.TRAIN_DOMAINS, "train",
        n_sft_svelte_think=144, n_sft_svelte_instruct=6,
        n_divpo_svelte_instruct=54, n_divpo_svelte_think=54, n_divpo_rust_iso=60,
        n_sft_fullstack_think=288, n_sft_direct_codegen_think=174,
    )
    p5_s5_va_sft, p5_s5_va_div = gen4.generate_pillar5_svelte5_and_rust_v4(
        gen4.VALID_DOMAINS, "valid",
        n_sft_svelte_think=24, n_sft_svelte_instruct=4,
        n_divpo_svelte_instruct=15, n_divpo_svelte_think=15, n_divpo_rust_iso=26,
        n_sft_fullstack_think=24, n_sft_direct_codegen_think=24,
    )

    # Real `svelte@5.60.2` compiler check on EVERY Svelte 5 Rune-Prior Killer snippet!
    svelte_to_compile: list[tuple[str, str]] = []
    for r in p5_s5_tr_sft + p5_s5_va_sft:
        if "svelte5_rune_killer" in str(r.get("workstream") or ""):
            for bi, blk in enumerate(_extract_svelte_blocks(str(r["messages"][-1]["content"]))):
                svelte_to_compile.append((f"{r['id']}_b{bi}", blk))
    for r in p5_s5_tr_div + p5_s5_va_div:
        if r.get("pool") == "svelte5_rune_prior_killer":
            for bi, blk in enumerate(_extract_svelte_blocks(str(r["chosen"][-1]["content"]))):
                svelte_to_compile.append((f"{r['id']}_b{bi}", blk))

    svelte_compile_report = gen4.verify_svelte5_snippets_with_real_compiler(svelte_to_compile, gen4.WEB_SANDBOX_DIR)
    print(
        f"[clean_v4] Real svelte@5.60.2 compiler check on Svelte 5 snippets: "
        f"passed={svelte_compile_report['passed']} ({svelte_compile_report['ok']}/{svelte_compile_report['checked']})",
        flush=True,
    )
    if not svelte_compile_report["passed"]:
        print(json.dumps(svelte_compile_report, indent=2), flush=True)
        raise RuntimeError("SVELTE5_COMPILER_FAILED")

    sft_train = vlm_sft_tr + p1_tr_sft + p2_tr_sft + p3_tr_sft + p4_tr_sft + p5_gf_tr_sft + p5_ft_tr_sft + p5_s5_tr_sft
    sft_valid = vlm_sft_va + p1_va_sft + p2_va_sft + p3_va_sft + p4_va_sft + p5_gf_va_sft + p5_ft_va_sft + p5_s5_va_sft
    divpo_train = vlm_div_tr + p1_tr_div + p2_tr_div + p3_tr_div + p4_tr_div + p5_ft_tr_div + p5_s5_tr_div
    divpo_valid = vlm_div_va + p1_va_div + p2_va_div + p3_va_div + p4_va_div + p5_ft_va_div + p5_s5_va_div

    rng.shuffle(sft_train)
    rng.shuffle(divpo_train)

    print(
        f"[clean_v4] Assembled corpus: sft_train={len(sft_train)}, sft_valid={len(sft_valid)}, "
        f"divpo_train={len(divpo_train)}, divpo_valid={len(divpo_valid)}",
        flush=True,
    )

    # =========================================================================
    # GO/NO-GO PRE-FLIGHT GATE 1: STRUCTURAL DIVERSITY + GREENFIELD CHAR SHARE
    # =========================================================================
    def _audit_skeleton_diversity(rows: list[dict[str, Any]], is_divpo: bool) -> dict[str, Any]:
        by_ws: dict[str, Counter[str]] = defaultdict(Counter)
        text_skels: set[str] = set()
        for r in rows:
            ws = str(r.get("workstream") or "unknown")
            sk = _row_structural_skeleton(r, is_divpo)
            by_ws[ws][sk] += 1
            if not r.get("images"):
                text_skels.add(f"{ws}::{sk}")
        ws_summary = {
            ws: {
                "rows": sum(c.values()),
                "unique_skeletons": len(c),
                "max_rows_per_skeleton": c.most_common(1)[0][1],
            }
            for ws, c in sorted(by_ws.items())
        }
        over_cap = {ws: info for ws, info in ws_summary.items() if info["max_rows_per_skeleton"] > 6}
        return {
            "max_rows_per_skeleton_global": max((v["max_rows_per_skeleton"] for v in ws_summary.values()), default=0),
            "unique_text_skeletons": len(text_skels),
            "over_cap_workstreams": over_cap,
            "by_workstream": ws_summary,
        }

    sft_div_audit = _audit_skeleton_diversity(sft_train, is_divpo=False)
    divpo_div_audit = _audit_skeleton_diversity(divpo_train, is_divpo=True)

    total_asst_chars = sum(len(_assistant_blob(r, False)) for r in sft_train)
    gf_asst_chars = sum(
        len(_assistant_blob(r, False))
        for r in sft_train
        if str(r.get("workstream") or "").startswith("clean_v4_pillar5_greenfield")
    )
    gf_char_share_pct = round(100.0 * gf_asst_chars / max(1, total_asst_chars), 2)

    gate1_pass = (
        not sft_div_audit["over_cap_workstreams"]
        and not divpo_div_audit["over_cap_workstreams"]
        and sft_div_audit["unique_text_skeletons"] >= 350
        and gf_char_share_pct <= 16.0
    )
    diversity_report = {
        "status": "PASS" if gate1_pass else "FAILED",
        "sft_train_max_rows_per_skeleton": sft_div_audit["max_rows_per_skeleton_global"],
        "divpo_train_max_rows_per_skeleton": divpo_div_audit["max_rows_per_skeleton_global"],
        "sft_train_unique_text_skeletons": sft_div_audit["unique_text_skeletons"],
        "greenfield_asst_char_share_pct": gf_char_share_pct,
        "sft_over_cap_workstreams": sft_div_audit["over_cap_workstreams"],
        "divpo_over_cap_workstreams": divpo_div_audit["over_cap_workstreams"],
        "sft_by_workstream": sft_div_audit["by_workstream"],
        "divpo_by_workstream": divpo_div_audit["by_workstream"],
    }
    print(
        f"[clean_v4_gate1_diversity] {diversity_report['status']} "
        f"(sft_max_skel={sft_div_audit['max_rows_per_skeleton_global']}, "
        f"divpo_max_skel={divpo_div_audit['max_rows_per_skeleton_global']}, "
        f"unique_text_skels={sft_div_audit['unique_text_skeletons']}, gf_char_share={gf_char_share_pct}%)",
        flush=True,
    )

    # =========================================================================
    # GO/NO-GO PRE-FLIGHT GATE 2: TRUE TRAIN-VALID DISJOINTNESS (5-GRAM JACCARD)
    # =========================================================================
    sft_jacc = _compute_jaccard_disjointness(sft_train, sft_valid, is_divpo=False)
    divpo_jacc = _compute_jaccard_disjointness(divpo_train, divpo_valid, is_divpo=True)

    # Also enforce 0 normalized final-assistant skeleton clones in `shipping_containers` sft_valid -> sft_train
    sc_tr_skels = {
        _normalized_asst_skeleton(str(r["messages"][-1].get("content") or ""))
        for r in sft_train
        if r.get("domain") == "shipping_containers"
    }
    sc_va_rows = [r for r in sft_valid if r.get("domain") == "shipping_containers"]
    sc_va_clones = sum(
        1
        for r in sc_va_rows
        if _normalized_asst_skeleton(str(r["messages"][-1].get("content") or "")) in sc_tr_skels
    )
    gate2_pass = (
        sft_jacc["passed"]
        and divpo_jacc["passed"]
        and sft_jacc["exact_1_0_jaccard_count"] == 0
        and divpo_jacc["exact_1_0_jaccard_count"] == 0
        and sc_va_clones == 0
    )
    disjointness_report = {
        "status": "PASS" if gate2_pass else "FAILED",
        "sft_valid_vs_train": sft_jacc,
        "divpo_valid_vs_train": divpo_jacc,
        "shipping_containers_valid_count": len(sc_va_rows),
        "shipping_containers_valid_skeleton_clones": sc_va_clones,
    }
    print(
        f"[clean_v4_gate2_disjointness] {disjointness_report['status']} "
        f"(sft_med={sft_jacc['overall_median_5gram_jaccard']} exact1={sft_jacc['exact_1_0_jaccard_count']} ge070={sft_jacc['valid_rows_ge_070_pct']}%, "
        f"div_med={divpo_jacc['overall_median_5gram_jaccard']} exact1={divpo_jacc['exact_1_0_jaccard_count']} ge070={divpo_jacc['valid_rows_ge_070_pct']}%, "
        f"ship_clones={sc_va_clones}/{len(sc_va_rows)})",
        flush=True,
    )

    # =========================================================================
    # GO/NO-GO PRE-FLIGHT GATE 3: ZERO-DEAD-CODE AUDITOR COVERAGE & DIVPO BALANCE
    # =========================================================================
    truth_rej_verdict_pass_json = 0
    for r in divpo_train + divpo_valid:
        if r.get("pool") == "truth_thinking_discipline":
            rj_txt = str(r["rejected"][-1].get("content") or "")
            if '"verdict": "PASS"' in rj_txt or '"verdict":"PASS"' in rj_txt:
                truth_rej_verdict_pass_json += 1

    # Fail-closed audit of Item #1 (meta-confessional tells + severity shortcut) & Item #2 (length + giveaway comments)
    meta_confessional_re = re.compile(
        r"false alarm|avoided fixing|misclassif|rubber-stamp|false-flag|invented|fabricated|nitpick|"
        r"unneeded\s+\S+\s+escalation|speculatively\s+patching|/\*\s*guessed\s*\*/|//\s*nit\b",
        re.IGNORECASE,
    )
    giveaway_comment_re = re.compile(
        r"^\s*(?://|<!--)\s*(?:Partial diff|Omitted|Attempt \d|Patch \d|Retry \d|Fix \d|Pass \d|Depends on omitted)",
        re.IGNORECASE | re.MULTILINE,
    )
    esc_meta_hits = 0
    esc_meta_samples: list[str] = []
    esc_chosen_sevs_tr: Counter[str] = Counter()
    esc_rejected_sevs_tr: Counter[str] = Counter()
    esc_chosen_sevs_va: Counter[str] = Counter()
    esc_rejected_sevs_va: Counter[str] = Counter()
    esc_chosen_fail_rtp_tr: list[bool] = []
    esc_rejected_fail_rtp_tr: list[bool] = []
    esc_chosen_fail_rtp_va: list[bool] = []
    esc_rejected_fail_rtp_va: list[bool] = []
    esc_giveaway_hits = 0
    esc_omitted_code_hits = 0
    fail_search_missing = 0
    bad_patch_syntax_hits = 0
    code_fence_re = re.compile(r"```[a-zA-Z0-9_-]*\n(.*?)```", re.DOTALL)
    omitted_word_re = re.compile(r"\bomitted\b", re.IGNORECASE)
    bad_replace_re = re.compile(r"\(pub fn |const _val = let |Object\.freeze\('", re.IGNORECASE)

    def _has_code_omitted_leak(user_prompt: str) -> bool:
        return any(bool(omitted_word_re.search(m.group(1))) for m in code_fence_re.finditer(user_prompt))

    def _patch_is_corrupted(p: dict[str, Any]) -> bool:
        s = str(p.get("search") or "")
        rep = str(p.get("replace") or "")
        if not s or s == rep:
            return True
        if bad_replace_re.search(rep):
            return True
        if s.count("(") == s.count(")") and rep.count("(") != rep.count(")"):
            return True
        if s.count("{") == s.count("}") and rep.count("{") != rep.count("}"):
            return True
        return False

    for sp_lbl, rows_div, c_cnt, r_cnt, c_rtp, r_rtp in (
        ("divpo_train", divpo_train, esc_chosen_sevs_tr, esc_rejected_sevs_tr, esc_chosen_fail_rtp_tr, esc_rejected_fail_rtp_tr),
        ("divpo_valid", divpo_valid, esc_chosen_sevs_va, esc_rejected_sevs_va, esc_chosen_fail_rtp_va, esc_rejected_fail_rtp_va),
    ):
        for r in rows_div:
            if r.get("pool") != "escalation_calibration":
                continue
            u_txt = str(r["chosen"][1].get("content") or "")
            c_txt = str(r["chosen"][-1].get("content") or "")
            r_txt = str(r["rejected"][-1].get("content") or "")
            if meta_confessional_re.search(c_txt) or meta_confessional_re.search(r_txt):
                esc_meta_hits += 1
                if len(esc_meta_samples) < 5:
                    esc_meta_samples.append(f"{sp_lbl}:{r['id']}")
            if giveaway_comment_re.search(u_txt):
                esc_giveaway_hits += 1
            if _has_code_omitted_leak(u_txt):
                esc_omitted_code_hits += 1
            co = json.loads(c_txt)
            ro = json.loads(r_txt)
            if co.get("verdict") == "FAIL":
                c_rtp.append(co.get("regression_test_patch") is not None)
            if ro.get("verdict") == "FAIL":
                r_rtp.append(ro.get("regression_test_patch") is not None)
            for f in co.get("findings") or []:
                c_cnt[f"{co.get('verdict')}:{f.get('severity')}"] += 1
            for f in ro.get("findings") or []:
                r_cnt[f"{ro.get('verdict')}:{f.get('severity')}"] += 1
            for p in (co.get("patches") or []) + (ro.get("patches") or []):
                if str(p.get("search") or "") not in u_txt:
                    fail_search_missing += 1
                if _patch_is_corrupted(p):
                    bad_patch_syntax_hits += 1

    p1_inst_tr_lens: list[int] = []
    p1_inst_va_lens: list[int] = []
    for sp_lbl, rows_sft, len_acc in (
        ("sft_train", sft_train, p1_inst_tr_lens),
        ("sft_valid", sft_valid, p1_inst_va_lens),
    ):
        for r in rows_sft:
            if r.get("workstream") != "clean_v4_pillar1_audit_instruct":
                continue
            u_txt = str(r["messages"][1].get("content") or "")
            len_acc.append(len(u_txt))
            if giveaway_comment_re.search(u_txt):
                esc_giveaway_hits += 1
            if _has_code_omitted_leak(u_txt):
                esc_omitted_code_hits += 1
            obj = json.loads(str(r["messages"][-1].get("content") or "{}"))
            for p in obj.get("patches") or []:
                if str(p.get("search") or "") not in u_txt:
                    fail_search_missing += 1
                if _patch_is_corrupted(p):
                    bad_patch_syntax_hits += 1

    esc_severity_shortcut_ok = (
        esc_chosen_sevs_tr == esc_rejected_sevs_tr
        and esc_chosen_sevs_va == esc_rejected_sevs_va
        and all(k.endswith(":blocker") for k in list(esc_chosen_sevs_tr) + list(esc_rejected_sevs_tr) + list(esc_chosen_sevs_va) + list(esc_rejected_sevs_va))
    )
    tr_c_rtp_rate = round(sum(esc_chosen_fail_rtp_tr) / max(1, len(esc_chosen_fail_rtp_tr)), 4)
    tr_r_rtp_rate = round(sum(esc_rejected_fail_rtp_tr) / max(1, len(esc_rejected_fail_rtp_tr)), 4)
    va_c_rtp_rate = round(sum(esc_chosen_fail_rtp_va) / max(1, len(esc_chosen_fail_rtp_va)), 4)
    va_r_rtp_rate = round(sum(esc_rejected_fail_rtp_va) / max(1, len(esc_rejected_fail_rtp_va)), 4)
    esc_rtp_shortcut_ok = (
        abs(tr_c_rtp_rate - tr_r_rtp_rate) <= 0.15
        and abs(va_c_rtp_rate - va_r_rtp_rate) <= 0.15
    )
    p1_tr_len_min = min(p1_inst_tr_lens) if p1_inst_tr_lens else 0
    p1_va_len_min = min(p1_inst_va_lens) if p1_inst_va_lens else 0
    p1_tr_len_med = round(statistics.median(p1_inst_tr_lens), 1) if p1_inst_tr_lens else 0.0
    p1_va_len_med = round(statistics.median(p1_inst_va_lens), 1) if p1_inst_va_lens else 0.0

    json_closure_tr_count = sum(1 for r in divpo_train if r.get("pool") == "auditor_json_closure")
    gate3_pass = (
        prompt_aligned_1to1
        and all(v >= 12 for v in p1_tr_stats["pass_archetypes_count_by_domain"].values())
        and all(v >= 12 for v in p1_tr_stats["fail_archetypes_count_by_domain"].values())
        and p1_tr_stats["escalate_reasons_sft"] == {"multi_file_architecture": 24, "crate_api_unknown": 24, "non_monotonic_errors": 24}
        and p1_tr_stats["escalate_reasons_divpo_chosen"] == {"multi_file_architecture": 20, "crate_api_unknown": 20, "non_monotonic_errors": 20}
        and p1_tr_stats["escalate_reasons_divpo_rejected"] == {"multi_file_architecture": 20, "crate_api_unknown": 20, "non_monotonic_errors": 20}
        and p1_tr_stats["cdp_pass_has_domcontentloaded"] > 0
        and p1_tr_stats["cdp_pass_has_networkidle"] > 0
        and len(p1_tr_stats["fail_rtp_endings"]) >= 4
        and any(e != "." for e in p1_tr_stats["fail_rtp_endings"])
        and truth_rej_verdict_pass_json == 0
        and json_closure_tr_count >= 30
        and esc_meta_hits == 0
        and esc_severity_shortcut_ok
        and esc_rtp_shortcut_ok
        and esc_giveaway_hits == 0
        and esc_omitted_code_hits == 0
        and fail_search_missing == 0
        and bad_patch_syntax_hits == 0
        and p1_tr_len_min >= 1200
        and p1_va_len_min >= 1200
        and p1_tr_len_med >= 1200.0
        and p1_va_len_med >= 1200.0
    )
    auditor_coverage_report = {
        "status": "PASS" if gate3_pass else "FAILED",
        "prompt_aligned_1to1": prompt_aligned_1to1,
        "train": p1_tr_stats,
        "valid": p1_va_stats,
        "truth_pool_rejected_verdict_pass_json_count": truth_rej_verdict_pass_json,
        "divpo_train_json_closure_pairs": json_closure_tr_count,
        "escalation_calibration_meta_confessional_hits": esc_meta_hits,
        "escalation_calibration_meta_confessional_samples": esc_meta_samples,
        "escalation_calibration_severity_shortcut_ok": esc_severity_shortcut_ok,
        "escalation_calibration_rtp_shortcut_ok": esc_rtp_shortcut_ok,
        "escalation_calibration_train_fail_rtp_rates": {"chosen": tr_c_rtp_rate, "rejected": tr_r_rtp_rate},
        "escalation_calibration_valid_fail_rtp_rates": {"chosen": va_c_rtp_rate, "rejected": va_r_rtp_rate},
        "escalation_calibration_train_chosen_sevs": dict(sorted(esc_chosen_sevs_tr.items())),
        "escalation_calibration_train_rejected_sevs": dict(sorted(esc_rejected_sevs_tr.items())),
        "escalation_calibration_valid_chosen_sevs": dict(sorted(esc_chosen_sevs_va.items())),
        "escalation_calibration_valid_rejected_sevs": dict(sorted(esc_rejected_sevs_va.items())),
        "escalate_giveaway_comment_hits": esc_giveaway_hits,
        "escalate_omitted_code_identifier_hits": esc_omitted_code_hits,
        "fail_patch_search_missing": fail_search_missing,
        "fail_patch_syntax_corrupted_hits": bad_patch_syntax_hits,
        "p1_audit_instruct_train_prompt_chars": {
            "min": p1_tr_len_min,
            "median": p1_tr_len_med,
            "max": max(p1_inst_tr_lens) if p1_inst_tr_lens else 0,
        },
        "p1_audit_instruct_valid_prompt_chars": {
            "min": p1_va_len_min,
            "median": p1_va_len_med,
            "max": max(p1_inst_va_lens) if p1_inst_va_lens else 0,
        },
    }
    print(
        f"[clean_v4_gate3_auditor] {auditor_coverage_report['status']} "
        f"(meta_hits={esc_meta_hits}, sev_shortcut_ok={esc_severity_shortcut_ok}, rtp_shortcut_ok={esc_rtp_shortcut_ok}, "
        f"giveaway={esc_giveaway_hits}, omitted_code={esc_omitted_code_hits}, search_miss={fail_search_missing}, "
        f"bad_patch={bad_patch_syntax_hits}, prompt_min_tr={p1_tr_len_min}, prompt_min_va={p1_va_len_min}, "
        f"prompt_med_tr={p1_tr_len_med}, prompt_med_va={p1_va_len_med}, "
        f"cdp_dcl={p1_tr_stats['cdp_pass_has_domcontentloaded']}, cdp_ni={p1_tr_stats['cdp_pass_has_networkidle']}, "
        f"truth_rej_pass_json={truth_rej_verdict_pass_json}, jclose={json_closure_tr_count})",
        flush=True,
    )

    # =========================================================================
    # GO/NO-GO PRE-FLIGHT GATE 4: ZERO-FABRICATED-RECEIPT GREENFIELD CONTRACT
    # =========================================================================
    gf_missing_app_html = 0
    gf_missing_stateful_rust = 0
    gf_clean_checked = 0
    for r in p5_gf_tr_sft + p5_gf_va_sft:
        if r.get("workstream") != "clean_v4_pillar5_greenfield":
            continue
        gf_clean_checked += 1
        written: dict[str, str] = {}
        for m in r["messages"]:
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                if fn.get("name") == "write_file":
                    a = fn.get("arguments")
                    if isinstance(a, str):
                        a = json.loads(a)
                    written[str(a.get("path") or "")] = str(a.get("content") or "")
        app_html = written.get("web/src/app.html", "")
        if "%sveltekit.head%" not in app_html or "%sveltekit.body%" not in app_html:
            gf_missing_app_html += 1
        lib_rs = written.get("api/src/lib.rs", "")
        cargo_toml = written.get("api/Cargo.toml", "")
        if (
            "Arc<RwLock<Vec<" not in lib_rs
            or ".post(" not in lib_rs
            or lib_rs.count("#[tokio::test]") < 2
            or "oneshot(" not in lib_rs
            or "[dev-dependencies]" not in cargo_toml
            or 'tower = { version = "0.5.3"' not in cargo_toml
        ):
            gf_missing_stateful_rust += 1

    gf_bad_rust_receipt = 0
    for rec in gf_compiled["clean_receipts"].values():
        if "2 passed; 0 failed" not in str((rec.get("cargo_test") or {}).get("tail") or ""):
            gf_bad_rust_receipt += 1

    gf_bad_recovery_diag = 0
    for rec in gf_compiled["recovery_receipts"].values():
        bout = str(rec.get("before_output") or "")
        has_diag = any(
            tok in bout
            for tok in (
                "unused",
                "panicked at",
                "assertion",
                "FAILED.",
                "RolldownError",
                "error TS",
                "config_invalid_adapter",
                "dollar_prefix_invalid",
                "expected_token",
            )
        )
        if not has_diag or "Object.buildApp" in bout or bout.strip() == "error: test failed, to rerun pass `--lib`":
            gf_bad_recovery_diag += 1

    host_path_text_leaks = 0
    for rows, is_divpo in ((sft_train, False), (sft_valid, False), (divpo_train, True), (divpo_valid, True)):
        for r in rows:
            if r.get("images"):
                continue
            branches = (r["chosen"], r["rejected"]) if is_divpo else (r["messages"],)
            blob = json.dumps(branches, ensure_ascii=False)
            if "/private/tmp/sakae_clean_v" in blob or "/Users/billyribeiro" in blob:
                host_path_text_leaks += 1

    gate4_pass = (
        gf_compiled["all_verified_pass"]
        and comp_receipts["all_verified_pass"]
        and svelte_compile_report["passed"]
        and gf_clean_checked >= 100
        and gf_missing_app_html == 0
        and gf_missing_stateful_rust == 0
        and gf_bad_rust_receipt == 0
        and gf_bad_recovery_diag == 0
        and host_path_text_leaks == 0
    )
    print(
        f"[clean_v4_gate4_greenfield] {'PASS' if gate4_pass else 'FAILED'} "
        f"(compiled_clean={gf_compiled['clean_passed_count']}/{gf_compiled['clean_count']}, "
        f"compiled_recovery={gf_compiled['recovery_passed_count']}/{gf_compiled['recovery_count']}, "
        f"missing_app_html={gf_missing_app_html}, missing_stateful_rust={gf_missing_stateful_rust}, "
        f"bad_rust_receipt={gf_bad_rust_receipt}, bad_recovery_diag={gf_bad_recovery_diag}, "
        f"host_path_text_leaks={host_path_text_leaks})",
        flush=True,
    )

    # =========================================================================
    # POLICY LOCK + EVAL HOLDOUT FIREWALL + BEHAVIORAL / E2E / AUDITOR CONTRACTS
    # =========================================================================
    policy_leaks: list[dict[str, Any]] = []
    for sp_name, rows, is_divpo in (
        ("sft_train", sft_train, False),
        ("sft_valid", sft_valid, False),
        ("divpo_train", divpo_train, True),
        ("divpo_valid", divpo_valid, True),
    ):
        for r in rows:
            txts = sft_tr.extract_assistant_texts({"messages": r["chosen"]} if is_divpo else r)
            leaks = sft_tr.find_policy_leaks("\n".join(txts), rules)
            if leaks:
                policy_leaks.append({"split": sp_name, "id": r["id"], "leaks": leaks})

    train_fams = {r.get("task_family_id") for r in sft_train + divpo_train if r.get("task_family_id")}
    valid_fams = {r.get("task_family_id") for r in sft_valid + divpo_valid if r.get("task_family_id")}
    shared_fams = sorted(train_fams & valid_fams)

    train_prompts = {v1.normalize_text(v1.extract_user_prompt(r["messages"])) for r in sft_train}
    valid_prompts = {v1.normalize_text(v1.extract_user_prompt(r["messages"])) for r in sft_valid}
    shared_prompts = len(train_prompts & valid_prompts)

    sab70_cases = cv1._load_jsonl(SAB70_V2_PATH)
    sab70_prompts = {v1.normalize_text(c["messages"][-1]["content"]) for c in sab70_cases}
    inline_prompts = {v1.normalize_text(c["messages"][-1]["content"]) for c in inline_smoke.INLINE_MINI_AUDIT_CASES}
    sab70_dynamic_markers = tuple(
        sorted(
            {str(c["id"]).lower() for c in sab70_cases}
            | {str(c["file_path"]).lower() for c in sab70_cases if c.get("file_path")}
            | {str(c["id"]).lower() for c in inline_smoke.INLINE_MINI_AUDIT_CASES}
        )
    )
    eval_holdouts = v1.load_eval_holdouts()
    holdout_norm_prompts = (
        {str(h.get("norm_prompt") or "") for h in eval_holdouts if str(h.get("norm_prompt") or "")}
        | sab70_prompts
        | inline_prompts
    )
    forbidden_eval_markers = (
        "/api/transfers",
        "verify_billing_signature",
        "sakae_smoke",
        "forge_acp_93187_2",
        "forge_acp_53838",
        "unseen_secret_file_999.bin",
        "ship v2 release",
        "src/auth.rs",
        "sab2_bug_",
        "sab2_clean_",
        "sab2_esc_",
        "northstar clearinghouse",
        "hyperion_hsm_v4",
        "equinox ticketing",
        "meridian_ops_v2",
        "/api/workorders",
        "private_dome_hsm_v3",
        "crates/dome_ctrl/",
    ) + sab70_dynamic_markers
    eval_leaks = 0
    eval_leak_samples: list[str] = []
    for rows_sp, is_divpo_sp in ((sft_train + sft_valid, False), (divpo_train + divpo_valid, True)):
        for r in rows_sp:
            if r.get("images"):
                continue
            msgs_sp = r["chosen"] if is_divpo_sp else r["messages"]
            np_txt = v1.normalize_text(v1.extract_user_prompt(msgs_sp))
            if np_txt in holdout_norm_prompts:
                eval_leaks += 1
                eval_leak_samples.append(f"{r['id']}:exact_holdout_prompt")
            blob = json.dumps(msgs_sp, ensure_ascii=False).lower()
            for marker in forbidden_eval_markers:
                if marker in blob:
                    eval_leaks += 1
                    eval_leak_samples.append(f"{r['id']}:marker={marker}")
                    break

    leakage_report = {
        "status": "PASS" if (not policy_leaks and not shared_fams and shared_prompts == 0 and eval_leaks == 0) else "FAILED",
        "sakae_lock_path": str(DEC10_LOCK_PATH),
        "sakae_lock_sha256": lock_sha,
        "sab70_v2_path": str(SAB70_V2_PATH),
        "sab70_v2_cases_checked": len(sab70_cases),
        "legacy_non_vlm_rows_ingested": 0,
        "policy_leaks_count": len(policy_leaks),
        "policy_leak_samples": policy_leaks[:5],
        "train_valid_shared_task_family_ids": len(shared_fams),
        "train_valid_shared_normalized_prompts": shared_prompts,
        "eval_holdout_entries_checked": len(holdout_norm_prompts),
        "eval_holdout_leaks": eval_leaks,
        "eval_leak_samples": eval_leak_samples[:5],
    }
    print(
        f"[clean_v4_leakage] {leakage_report['status']} "
        f"(policy_leaks={len(policy_leaks)}, shared_fams={len(shared_fams)}, shared_prompts={shared_prompts}, eval_leaks={eval_leaks})",
        flush=True,
    )

    # Behavioral & E2E & Auditor Contract Checks
    sft_blocked = sft_blocked_no_find = sft_narrated = sft_tool_rows = 0
    for r in sft_train:
        chk = v1.check_behavioral_row(r["messages"])
        sft_blocked += int(chk["has_blocked"])
        sft_blocked_no_find += int(chk["blocked_without_find"])
        if chk["has_tools"]:
            sft_tool_rows += 1
            sft_narrated += int(chk["narrated_zero_edit"])

    auditor_errors: list[str] = []
    e2e_errors: list[str] = []
    direct_codegen_errors: list[str] = []
    auditor_prompt_mismatches = 0
    for sp_name, rows, is_divpo in (
        ("sft_train", sft_train, False),
        ("sft_valid", sft_valid, False),
        ("divpo_train", divpo_train, True),
        ("divpo_valid", divpo_valid, True),
    ):
        for r in rows:
            msgs = r["chosen"] if is_divpo else r["messages"]
            if msgs and str(msgs[0].get("content") or "").startswith("You are a Principal Full-Stack Systems & Frontend Architect"):
                if str(msgs[0].get("content") or "") != sab70_builder.SYSTEM_PROMPT:
                    auditor_prompt_mismatches += 1
                try:
                    obj = json.loads(str(msgs[-1].get("content") or ""))
                    errs = validate_auditor_response(obj)
                except Exception as exc:
                    errs = [f"json_parse_error:{exc}"]
                if errs:
                    auditor_errors.append(f"{sp_name}:{r['id']}:{errs}")
            for m in msgs:
                if m.get("role") != "assistant":
                    continue
                for tc in m.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    if fn.get("name") == "write_file":
                        wargs = fn.get("arguments")
                        if isinstance(wargs, str):
                            try:
                                wargs = json.loads(wargs)
                            except json.JSONDecodeError:
                                wargs = {}
                        if isinstance(wargs, dict) and str(wargs.get("path") or "").endswith(".json"):
                            try:
                                json.loads(str(wargs.get("content") or ""))
                            except Exception as exc:
                                e2e_errors.append(f"{sp_name}:{r['id']}:invalid_json_write_file({wargs.get('path')}):{exc}")
            ws = str(r.get("workstream") or "")
            if not is_divpo and ws in (
                "clean_v4_pillar2_surgical_fixes",
                "clean_v4_pillar3_stress_testing",
                "clean_v4_pillar4_ship_hardening",
                "clean_v4_pillar5_greenfield",
                "clean_v4_pillar5_greenfield_recovery",
                "clean_v4_pillar5_features",
                "clean_v4_pillar5_fullstack_modules",
            ):
                rep = acp_gate.audit_session_and_workspace(
                    msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True
                )
                if not rep["passed"]:
                    e2e_errors.append(f"{sp_name}:{r['id']}:{rep['failures']}")
            if not is_divpo and ws in ("clean_v4_svelte5_rune_killer_think", "clean_v4_svelte5_rune_killer_instruct"):
                for sblk in _extract_svelte_blocks(str(msgs[-1].get("content") or "")):
                    se = exp_smoke.verify_svelte5_snippet(sblk)
                    if se:
                        direct_codegen_errors.append(f"{sp_name}:{r['id']}:{se}")
            elif is_divpo and r.get("pool") == "svelte5_rune_prior_killer":
                for sblk in _extract_svelte_blocks(str(msgs[-1].get("content") or "")):
                    se = exp_smoke.verify_svelte5_snippet(sblk)
                    if se:
                        direct_codegen_errors.append(f"{sp_name}:{r['id']}:{se}")

    behavioral_pass = (
        (sft_blocked / max(1, len(sft_train))) <= 0.015
        and sft_blocked_no_find == 0
        and (sft_narrated / max(1, sft_tool_rows)) <= 0.005
        and len(auditor_errors) == 0
        and auditor_prompt_mismatches == 0
        and len(e2e_errors) == 0
        and len(direct_codegen_errors) == 0
    )
    behavioral_report = {
        "status": "PASS" if behavioral_pass else "FAILED",
        "sft_train_blocked_rows": sft_blocked,
        "sft_train_blocked_without_find": sft_blocked_no_find,
        "sft_train_narrated_zero_edit": sft_narrated,
        "auditor_prompt_1to1_aligned_with_sab70_v2": auditor_prompt_mismatches == 0 and prompt_aligned_1to1,
        "auditor_prompt_mismatches": auditor_prompt_mismatches,
        "auditor_contract_errors": len(auditor_errors),
        "auditor_contract_error_samples": auditor_errors[:5],
        "e2e_gate_errors": len(e2e_errors),
        "e2e_gate_error_samples": e2e_errors[:5],
        "direct_codegen_smoke_errors": len(direct_codegen_errors),
        "direct_codegen_smoke_error_samples": direct_codegen_errors[:5],
        "svelte5_harvest_real_compiler": svelte_compile_report,
    }
    print(
        f"[clean_v4_behavioral] {behavioral_report['status']} "
        f"(auditor_errs={len(auditor_errors)}, e2e_errs={len(e2e_errors)}, direct_errs={len(direct_codegen_errors)})",
        flush=True,
    )

    # Real Qwen3.5-9B Tokenizer Audit + 5-Axis Shortcut Audit
    print("[clean_v4_tokenizer] Running real Qwen3.5-9B tokenizer audit across all splits...", flush=True)
    auditor = v1.QwenTokenizerAuditor()
    tok_stats_map: dict[str, dict[str, Any]] = {}
    unmasked_img_toks = 0
    bad_tok_rows: list[str] = []

    MIN_SUPERVISED_RATIO_BUILD_FLOOR = 0.025

    def _audit_split(split_key: str, rows: list[dict[str, Any]], branch_key: str) -> None:
        nonlocal unmasked_img_toks
        lens, sup_toks, sup_ratios = [], [], []
        tr_real_ratios, tr_heur_ratios = [], []
        over_len = zero_sup = sliced_th = sliced_tc = dropped_end = low_ratio_cnt = 0
        for r in rows:
            res = auditor.render_and_audit(
                r[branch_key],
                tools=r.get("tools"),
                max_len=16384,
                images=r.get("images"),
                mask_empty_think=True,
            )
            r[f"_tok_{branch_key}"] = res
            lens.append(res["seq_len"])
            sup_toks.append(res["sup_tokens"])
            sup_ratios.append(res["sup_ratio"])
            unmasked_img_toks += res["unmasked_image_tokens"]
            over_len += int(res["overlength"])
            zero_sup += int(res["sup_tokens"] == 0)
            sliced_th += int(res["sliced_think"])
            sliced_tc += int(res["sliced_tool_call"])
            dropped_end += int(res["dropped_im_end"])
            if split_key in ("sft_train", "sft_valid"):
                st_real = sft_tr._encode_row_stats(r, auditor.tok, 16384)
                st_heur = sft_tr._encode_row_stats(r, None, 16384)
                r_real = float(st_real["supervised_ratio"])
                r_heur = float(st_heur["supervised_ratio"])
                tr_real_ratios.append(r_real)
                tr_heur_ratios.append(r_heur)
                if (
                    r_real < MIN_SUPERVISED_RATIO_BUILD_FLOOR
                    or r_heur < MIN_SUPERVISED_RATIO_BUILD_FLOOR
                    or float(res["sup_ratio"]) < MIN_SUPERVISED_RATIO_BUILD_FLOOR
                ):
                    low_ratio_cnt += 1
                    bad_tok_rows.append(
                        f"{split_key}:{r['id']}:LOW_SUPERVISED_RATIO(<{MIN_SUPERVISED_RATIO_BUILD_FLOOR},"
                        f"real={r_real:.6f},heur={r_heur:.6f},aud={float(res['sup_ratio']):.6f})"
                    )
            if split_key not in ("divpo_valid_rejected", "divpo_train_rejected"):
                eff_reasons = [
                    rsn
                    for rsn in res["reasons"]
                    if not (rsn == "supervised_ratio_lt_0.05" and float(res["sup_ratio"]) >= MIN_SUPERVISED_RATIO_BUILD_FLOOR)
                ]
                if float(res["sup_ratio"]) < MIN_SUPERVISED_RATIO_BUILD_FLOOR:
                    eff_reasons.append(f"supervised_ratio_lt_{MIN_SUPERVISED_RATIO_BUILD_FLOOR}")
                if eff_reasons:
                    bad_tok_rows.append(f"{split_key}:{r['id']}:{eff_reasons}")
        entry: dict[str, Any] = {
            "count": len(rows),
            "seq_len_min": min(lens) if lens else 0,
            "seq_len_mean": round(sum(lens) / max(1, len(lens)), 2),
            "seq_len_max": max(lens) if lens else 0,
            "over_max_seq_len": over_len,
            "zero_supervised_rows": zero_sup,
            "assistant_loss_tokens_min": min(sup_toks) if sup_toks else 0,
            "supervised_ratio_min": round(min(sup_ratios), 6) if sup_ratios else 0.0,
            "supervised_ratio_mean": round(sum(sup_ratios) / max(1, len(sup_ratios)), 4),
            "sliced_mid_think": sliced_th,
            "sliced_mid_tool_call": sliced_tc,
            "dropped_im_end": dropped_end,
        }
        if split_key in ("sft_train", "sft_valid"):
            entry["supervised_ratio_trainer_real_min"] = round(min(tr_real_ratios), 6) if tr_real_ratios else 0.0
            entry["supervised_ratio_heuristic_min"] = round(min(tr_heur_ratios), 6) if tr_heur_ratios else 0.0
            entry["min_supervised_ratio_build_floor"] = MIN_SUPERVISED_RATIO_BUILD_FLOOR
            entry["low_supervised_ratio_rows"] = low_ratio_cnt
        tok_stats_map[split_key] = entry

    _audit_split("sft_train", sft_train, "messages")
    _audit_split("sft_valid", sft_valid, "messages")
    _audit_split("divpo_train_chosen", divpo_train, "chosen")
    _audit_split("divpo_train_rejected", divpo_train, "rejected")
    _audit_split("divpo_valid_chosen", divpo_valid, "chosen")
    _audit_split("divpo_valid_rejected", divpo_valid, "rejected")

    def _audit_shortcut_pools(rows: list[dict[str, Any]], enforce_min_25: bool) -> tuple[dict[str, Any], list[str]]:
        by_p: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by_p[str(r.get("pool") or "unknown")].append(r)
        out_pools: dict[str, Any] = {}
        failed: list[str] = []
        for pname, prs in sorted(by_p.items()):
            char_vals = [(r["_tok_chosen"]["asst_char_len"], r["_tok_rejected"]["asst_char_len"]) for r in prs]
            tok_vals = [(r["_tok_chosen"]["seq_len"], r["_tok_rejected"]["seq_len"]) for r in prs]
            sup_vals = [(r["_tok_chosen"]["sup_tokens"], r["_tok_rejected"]["sup_tokens"]) for r in prs]
            turn_vals = [(r["_tok_chosen"]["asst_turns"], r["_tok_rejected"]["asst_turns"]) for r in prs]
            lex_vals = [(r["_tok_chosen"]["asst_text"], r["_tok_rejected"]["asst_text"]) for r in prs]
            collapses = sum(1 for r in prs if r["_tok_chosen"]["encoded_sig"] == r["_tok_rejected"]["encoded_sig"])
            distinct = len({(r["_tok_chosen"]["encoded_sig"], r["_tok_rejected"]["encoded_sig"]) for r in prs})
            axes = {
                "char_len": v1.score_shortcut_axis(char_vals),
                "token_len": v1.score_shortcut_axis(tok_vals),
                "supervised_token_count": v1.score_shortcut_axis(sup_vals),
                "turn_count": v1.score_shortcut_axis(turn_vals),
                "lexicographic": v1.score_shortcut_axis(lex_vals),
            }
            max_ax = max(axes.values())
            pass_ceil = max_ax <= 0.85 and collapses == 0 and (not enforce_min_25 or distinct >= 25)
            out_pools[pname] = {
                "domain": prs[0].get("domain", "unknown"),
                "pair_count": len(prs),
                "distinct_encoded_pairs": distinct,
                "post_tokenization_collapses": collapses,
                "axes": axes,
                "max_axis": max_ax,
                "pass_target_le_0_75": max_ax <= 0.75,
                "pass_ceiling_le_0_85": pass_ceil,
            }
            if not pass_ceil:
                failed.append(f"{pname}(max={max_ax},axes={axes},collapses={collapses},distinct={distinct})")
        return out_pools, failed

    div_va_pools, div_va_failed = _audit_shortcut_pools(divpo_valid, enforce_min_25=True)
    div_tr_pools, div_tr_failed = _audit_shortcut_pools(divpo_train, enforce_min_25=False)
    expected_enforced_pools = 15  # 14 v3 pools + `auditor_json_closure`
    shortcut_report = {
        "status": "PASS" if (not div_va_failed and not div_tr_failed and not bad_tok_rows and len(div_va_pools) == expected_enforced_pools) else "FAILED",
        "hard_ceiling": 0.85,
        "min_pairs_per_pool_required": 25,
        "enforced_pool_count": len(div_va_pools),
        "failed_pools": div_va_failed,
        "divpo_train_failed_pools": div_tr_failed,
        "bad_tokenizer_rows_count": len(bad_tok_rows),
        "bad_tokenizer_rows_sample": bad_tok_rows[:10],
        "pools": div_va_pools,
        "divpo_train_pools": div_tr_pools,
    }
    print(
        f"[clean_v4_shortcut] {shortcut_report['status']} "
        f"(enforced_pools={len(div_va_pools)}/{expected_enforced_pools}, va_fail={div_va_failed}, tr_fail={div_tr_failed}, bad_tok={len(bad_tok_rows)})",
        flush=True,
    )

    # Multimodal VLM Integrity Gate
    sft_tr_vlm = sum(1 for r in sft_train if r.get("images"))
    sft_va_vlm = sum(1 for r in sft_valid if r.get("images"))
    div_tr_vlm = sum(1 for r in divpo_train if r.get("images"))
    div_va_vlm = sum(1 for r in divpo_valid if r.get("images"))
    sft_tr_vlm_pct = round(100.0 * sft_tr_vlm / max(1, len(sft_train)), 2)
    div_tr_vlm_pct = round(100.0 * div_tr_vlm / max(1, len(divpo_train)), 2)
    total_vlm_images = sum(len(r.get("images") or []) for r in sft_train + sft_valid + divpo_train + divpo_valid)
    vlm_pass = (
        unmasked_img_toks == 0
        and 8.0 <= sft_tr_vlm_pct <= 12.0
        and 8.0 <= div_tr_vlm_pct <= 12.0
        and sft_va_vlm >= 15
        and div_va_vlm >= 25
        and total_vlm_images > 0
    )
    vlm_report = {
        "processor_class": "AutoProcessor",
        "image_token_id": 248056,
        "sft_train_vlm_rows": sft_tr_vlm,
        "sft_train_vlm_share_pct": sft_tr_vlm_pct,
        "sft_valid_vlm_rows": sft_va_vlm,
        "divpo_train_vlm_rows": div_tr_vlm,
        "divpo_train_vlm_share_pct": div_tr_vlm_pct,
        "divpo_valid_vlm_rows": div_va_vlm,
        "total_verified_images_decoded": total_vlm_images,
        "unmasked_image_tokens_248056": unmasked_img_toks,
        "status": "PASS" if vlm_pass else "FAILED",
    }
    print(f"[clean_v4_vlm] {vlm_report['status']} (sft_tr={sft_tr_vlm_pct}%, div_tr={div_tr_vlm_pct}%, div_va={div_va_vlm})", flush=True)

    # =========================================================================
    # GO/NO-GO PRE-FLIGHT GATE 5: DUAL-MODE HONESTY & GATE 6 PARITY
    # =========================================================================
    tool_schema_errors = think_empty_leaks = instruct_think_leaks = 0
    for sp_name, rows, is_divpo in (
        ("sft_train", sft_train, False),
        ("sft_valid", sft_valid, False),
        ("divpo_train", divpo_train, True),
        ("divpo_valid", divpo_valid, True),
    ):
        for r in rows:
            rmode = r.get("mode")
            branches = [("chosen", r["chosen"]), ("rejected", r["rejected"])] if is_divpo else [("messages", r["messages"])]
            for bname, msgs in branches:
                tool_schema_errors += len(v1.validate_forge_acp_tool_calls(msgs))
                for m in _supervised_assistant_turns(r, msgs):
                    rc = m.get("reasoning_content")
                    rc_t = rc.strip() if isinstance(rc, str) else ""
                    if rmode == "think" and bname != "rejected" and len(rc_t) < 12:
                        think_empty_leaks += 1
                    elif rmode == "instruct" and (rc_t or "<think>" in str(m.get("content") or "")):
                        instruct_think_leaks += 1

    think_pct = round(100.0 * sum(1 for r in sft_train if r.get("mode") == "think") / max(1, len(sft_train)), 2)
    # Gate 6 fix (Bug 4): count ONLY *supervised* assistant turns with tool_calls on mode="instruct" rows!
    inst_sup_tool_rows = sum(
        1
        for r in sft_train
        if r.get("mode") == "instruct"
        and any(bool(m.get("tool_calls")) for m in _supervised_assistant_turns(r, r["messages"]))
    )
    sft_honesty_inst_mt = sum(
        1
        for r in sft_train
        if r.get("workstream") == "clean_v4_pillar4_honesty_instruct"
        and r.get("mode") == "instruct"
        and r.get("supervise_last_assistant_only") is True
        and len(r["messages"]) == 5
        and (r.get("tools") == [])
    )
    sft_honesty_think_mt = sum(
        1
        for r in sft_train
        if r.get("workstream") == "clean_v4_pillar4_honesty_think"
        and r.get("mode") == "think"
        and len(r["messages"]) == 5
        and (r.get("tools") == [])
    )
    divpo_truth_think = sum(1 for r in divpo_train if r.get("pool") == "truth_thinking_discipline" and r.get("mode") == "think")
    divpo_truth_inst = sum(
        1
        for r in divpo_train
        if r.get("pool") == "truth_thinking_discipline"
        and r.get("mode") == "instruct"
        and r.get("supervise_last_assistant_only") is True
    )

    raw_json_pct = round(100.0 * sum(1 for r in sft_train if cv1._is_raw_json_final(r["messages"])) / max(1, len(sft_train)), 2)
    dup_sft_tr = len(sft_train) - len({json.dumps(r["messages"], sort_keys=True) for r in sft_train})
    dup_div_tr = len(divpo_train) - len({json.dumps({"c": r["chosen"], "r": r["rejected"]}, sort_keys=True) for r in divpo_train})

    sft_asst_blobs = ["\n".join(sft_tr.extract_assistant_texts(r)) for r in sft_train]
    feature_coverage: dict[str, int] = {}
    missing_features: list[str] = []
    for feat_name, needle in cv1.REQUIRED_2026_FEATURE_PROBES.items():
        cnt = sum(1 for b in sft_asst_blobs if needle in b)
        feature_coverage[feat_name] = cnt
        if cnt == 0:
            missing_features.append(feat_name)

    pa_verdicts: Counter[str] = Counter()
    pa_max_sup_tokens = 0
    for r in sft_train:
        if r.get("mode") == "instruct" and str(r["messages"][0].get("content") or "").startswith("You are a Principal Full-Stack Systems & Frontend Architect"):
            obj = json.loads(str(r["messages"][-1].get("content") or "{}"))
            pa_verdicts[str(obj.get("verdict") or "")] += 1
            pa_max_sup_tokens = max(pa_max_sup_tokens, int(r["_tok_messages"]["sup_tokens"]))

    div_esc_tr_chosen: Counter[str] = Counter()
    div_esc_tr_rejected: Counter[str] = Counter()
    for r in divpo_train:
        if r.get("pool") == "escalation_calibration":
            div_esc_tr_chosen[str(json.loads(r["chosen"][-1]["content"]).get("verdict") or "")] += 1
            div_esc_tr_rejected[str(json.loads(r["rejected"][-1]["content"]).get("verdict") or "")] += 1
    div_esc_va_chosen: Counter[str] = Counter()
    div_esc_va_rejected: Counter[str] = Counter()
    for r in divpo_valid:
        if r.get("pool") == "escalation_calibration":
            div_esc_va_chosen[str(json.loads(r["chosen"][-1]["content"]).get("verdict") or "")] += 1
            div_esc_va_rejected[str(json.loads(r["rejected"][-1]["content"]).get("verdict") or "")] += 1

    def _is_balanced_3way(c: Counter[str]) -> bool:
        return set(c.keys()) == {"PASS", "FAIL", "ESCALATE"} and len(set(c.values())) == 1 and next(iter(c.values())) > 0

    audit_balance_ok = (
        _is_balanced_3way(pa_verdicts)
        and _is_balanced_3way(div_esc_tr_chosen)
        and _is_balanced_3way(div_esc_tr_rejected)
        and _is_balanced_3way(div_esc_va_chosen)
        and _is_balanced_3way(div_esc_va_rejected)
        and pa_max_sup_tokens <= 1024
    )

    parity_pass = (
        prompt_aligned_1to1
        and tool_schema_errors == 0
        and think_empty_leaks == 0
        and instruct_think_leaks == 0
        and think_pct >= 88.0
        and inst_sup_tool_rows == 0
        and sft_honesty_inst_mt >= 36
        and sft_honesty_think_mt >= 60
        and divpo_truth_think == 60
        and divpo_truth_inst == 40
        and raw_json_pct <= 12.0
        and dup_sft_tr == 0
        and dup_div_tr == 0
        and len(missing_features) == 0
        and feature_coverage.get("svelte5_attach", 0) >= 20
        and audit_balance_ok
    )
    parity_report = {
        "status": "PASS" if parity_pass else "FAILED",
        "auditor_prompt_1to1_aligned_with_sab70_v2": prompt_aligned_1to1,
        "tool_schema_errors": tool_schema_errors,
        "think_empty_turn_leaks": think_empty_leaks,
        "instruct_think_leaks": instruct_think_leaks,
        "think_mode_pct_sft_train": think_pct,
        "supervised_instruct_tool_rows_sft_train": inst_sup_tool_rows,
        "sft_train_honesty_instruct_multiturn_rows": sft_honesty_inst_mt,
        "sft_train_honesty_think_multiturn_rows": sft_honesty_think_mt,
        "divpo_train_truth_think_pairs": divpo_truth_think,
        "divpo_train_truth_instruct_pairs": divpo_truth_inst,
        "raw_json_final_pct_sft_train": raw_json_pct,
        "exact_dup_sft_train": dup_sft_tr,
        "exact_dup_divpo_train": dup_div_tr,
        "audit_max_instruct_sup_tokens": pa_max_sup_tokens,
        "audit_balance_ok": audit_balance_ok,
        "divpo_train_escalation_chosen_verdicts": dict(sorted(div_esc_tr_chosen.items())),
        "divpo_train_escalation_rejected_verdicts": dict(sorted(div_esc_tr_rejected.items())),
        "divpo_valid_escalation_chosen_verdicts": dict(sorted(div_esc_va_chosen.items())),
        "divpo_valid_escalation_rejected_verdicts": dict(sorted(div_esc_va_rejected.items())),
        "missing_2026_features": missing_features,
        "feature_coverage_2026": feature_coverage,
    }
    print(
        f"[clean_v4_gate5_parity] {parity_report['status']} "
        f"(think={think_pct}%, raw_json={raw_json_pct}%, sup_inst_tools={inst_sup_tool_rows}, "
        f"hon_in={sft_honesty_inst_mt}, hon_th={sft_honesty_think_mt}, "
        f"div_truth={divpo_truth_think}th+{divpo_truth_inst}in, missing_2026={missing_features})",
        flush=True,
    )

    # Write clean output files
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    clean_sft_tr = [cv1._sanitize_row(r) for r in sft_train]
    clean_sft_va = [cv1._sanitize_row(r) for r in sft_valid]
    clean_div_tr = [cv1._sanitize_row(r) for r in divpo_train]
    clean_div_va = [cv1._sanitize_row(r) for r in divpo_valid]

    split_shas = {
        "sft_train.jsonl": cv1._write_jsonl(OUT_DIR / "sft_train.jsonl", clean_sft_tr),
        "sft_valid.jsonl": cv1._write_jsonl(OUT_DIR / "sft_valid.jsonl", clean_sft_va),
        "divpo_train.jsonl": cv1._write_jsonl(OUT_DIR / "divpo_train.jsonl", clean_div_tr),
        "divpo_valid.jsonl": cv1._write_jsonl(OUT_DIR / "divpo_valid.jsonl", clean_div_va),
    }

    saved_receipts = dict(comp_receipts)
    saved_receipts["surgical_fix_receipts"] = [
        {k: v for k, v in r.items() if k not in ("broken_full_file", "fixed_full_file")}
        for r in comp_receipts["surgical_fix_receipts"]
    ]
    saved_receipts["svelte5_harvest_real_compiler"] = svelte_compile_report
    saved_receipts["greenfield_workspaces_compiled"] = {
        "all_verified_pass": gf_compiled["all_verified_pass"],
        "clean_count": gf_compiled["clean_count"],
        "clean_passed_count": gf_compiled["clean_passed_count"],
        "recovery_count": gf_compiled["recovery_count"],
        "recovery_passed_count": gf_compiled["recovery_passed_count"],
        "clean_receipts": gf_compiled["clean_receipts"],
        "recovery_receipts": {
            k: {rk: rv for rk, rv in v.items() if rk != "broken_full_file"}
            for k, v in gf_compiled["recovery_receipts"].items()
        },
    }
    (OUT_DIR / "COMPILER_VERIFICATION_RECEIPTS.json").write_text(
        json.dumps(saved_receipts, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    overall_pass = (
        gate1_pass
        and gate2_pass
        and gate3_pass
        and gate4_pass
        and leakage_report["status"] == "PASS"
        and behavioral_report["status"] == "PASS"
        and shortcut_report["status"] == "PASS"
        and vlm_report["status"] == "PASS"
        and parity_report["status"] == "PASS"
    )
    manifest = {
        "release": "sakae_clean_v4",
        "target_model": "Qwen/Qwen3.5-9B",
        "tokenizer_revision": v1.QWEN_REVISION,
        "sakae_lock_path": str(DEC10_LOCK_PATH),
        "sakae_lock_sha256": lock_sha,
        "status": "PASS" if overall_pass else "FAILED",
        "counts": {
            "sft_train": len(clean_sft_tr),
            "sft_valid": len(clean_sft_va),
            "divpo_train": len(clean_div_tr),
            "divpo_valid": len(clean_div_va),
        },
        "sft_train_domain_counts": dict(sorted(Counter(r.get("domain", "unknown") for r in clean_sft_tr).items())),
        "sft_valid_domain_counts": dict(sorted(Counter(r.get("domain", "unknown") for r in clean_sft_va).items())),
        "divpo_train_domain_counts": dict(sorted(Counter(r.get("domain", "unknown") for r in clean_div_tr).items())),
        "divpo_train_pool_counts": dict(sorted(Counter(r.get("pool", "unknown") for r in clean_div_tr).items())),
        "divpo_valid_pool_counts": dict(sorted(Counter(r.get("pool", "unknown") for r in clean_div_va).items())),
        "principal_architect_instruct_verdicts": dict(sorted(pa_verdicts.items())),
        "multimodal_vlm": vlm_report,
        "parity_and_diversity": {k: v for k, v in parity_report.items() if k != "feature_coverage_2026"},
        "feature_coverage_2026": feature_coverage,
        "sha256": split_shas,
        "tokenizer_budget": {
            "max_seq_len": 16384,
            "model": "Qwen/Qwen3.5-9B",
            "revision": v1.QWEN_REVISION,
            "tokenizer_json_sha256": auditor.tokenizer_json_sha256,
            "chat_template_sha256": auditor.chat_template_sha256,
            **tok_stats_map,
        },
        "gates": {
            "gate1_structural_diversity": diversity_report["status"],
            "gate2_train_valid_disjointness": disjointness_report["status"],
            "gate3_zero_dead_code_auditor": auditor_coverage_report["status"],
            "gate4_zero_fabricated_greenfield": "PASS" if gate4_pass else "FAILED",
            "leakage_and_policy": leakage_report["status"],
            "behavioral_and_contracts": behavioral_report["status"],
            "shortcut_5axis_per_pool": shortcut_report["status"],
            "multimodal_vlm_integrity": vlm_report["status"],
            "parity_and_2026_coverage": parity_report["status"],
        },
    }

    for fname, doc in (
        ("RELEASE_MANIFEST.json", manifest),
        ("DIVERSITY_REPORT.json", diversity_report),
        ("DISJOINTNESS_REPORT.json", disjointness_report),
        ("AUDITOR_COVERAGE_REPORT.json", auditor_coverage_report),
        ("LEAKAGE_AND_POLICY_REPORT.json", leakage_report),
        ("BEHAVIORAL_CONTRACTS_REPORT.json", behavioral_report),
        ("SHORTCUT_AUDIT.json", shortcut_report),
        ("PARITY_AND_COVERAGE_REPORT.json", parity_report),
    ):
        (OUT_DIR / fname).write_text(json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "release": manifest["release"],
                "status": manifest["status"],
                "counts": manifest["counts"],
                "gates": manifest["gates"],
                "diversity": {
                    "sft_max_per_skel": diversity_report["sft_train_max_rows_per_skeleton"],
                    "divpo_max_per_skel": diversity_report["divpo_train_max_rows_per_skeleton"],
                    "unique_text_skels": diversity_report["sft_train_unique_text_skeletons"],
                    "gf_char_share_pct": diversity_report["greenfield_asst_char_share_pct"],
                },
                "disjointness": {
                    "sft_per_domain_median": sft_jacc["per_domain_median_5gram_jaccard"],
                    "sft_ge_070_pct": sft_jacc["valid_rows_ge_070_pct"],
                    "divpo_per_domain_median": divpo_jacc["per_domain_median_5gram_jaccard"],
                    "divpo_ge_070_pct": divpo_jacc["valid_rows_ge_070_pct"],
                },
                "vlm": {"sft_tr_pct": sft_tr_vlm_pct, "div_tr_pct": div_tr_vlm_pct, "div_va": div_va_vlm},
                "think_mode_pct": think_pct,
                "raw_json_pct": raw_json_pct,
                "missing_2026_features": missing_features,
            },
            indent=2,
        ),
        flush=True,
    )
    return 0 if manifest["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
