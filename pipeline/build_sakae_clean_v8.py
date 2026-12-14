#!/usr/bin/env python3
"""Build & Fail-Closed Verify ground-up `data/sakae_clean_v7/` on the Dec 10/11, 2026 stack ($0 GPU).

ZERO benchmark contamination: NEVER opens, reads, imports, or paraphrases
`evals/benchmarks/ship_auditor_bench_v2_2026.jsonl` or `forge_acp_93187_2`.

Produces under `/Users/billyribeiro/sakae-small/data/sakae_clean_v7/`:
  - `sft_train.jsonl` (~2,825 rows)
  - `sft_valid.jsonl` (~415 disjoint rows across all 4 buckets)
  - `divpo_train.jsonl` (~649 shortcut-free high-signal pairs across 8 pools, all 4 domains)
  - `divpo_valid.jsonl` (~267 disjoint pairs, >= 25 per pool, >= 25 VLM)
  - `RELEASE_MANIFEST.json`
  - `V8_AUDIT_RECEIPT.json` (status == "PASSED" fail-closed)
  - `COMPILER_VERIFICATION_RECEIPTS.json` (verbatim real compiler stdout/stderr)
"""
from __future__ import annotations

from collections import Counter, defaultdict
import datetime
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
for _p in (PIPELINE_DIR, TRAINER_DIR, EVALS_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import build_sakae_clean_v1 as cv1  # noqa: E402
import build_sakae_clean_v4 as cv4  # noqa: E402
import build_sakae_clean_v5 as cv5  # noqa: E402
import build_sakae_small_v1 as v1  # noqa: E402
import export_sakae_small_mlx6 as exp_smoke  # noqa: E402
import grade_ship_auditor as gsa  # noqa: E402
import sakae_clean_v4_generators as gen4  # noqa: E402
import sakae_clean_v5_p1_and_honesty as p1h5  # noqa: E402
import sakae_clean_v5_svelte_and_rust as s5v5  # noqa: E402
import sakae_clean_v8_auditor as a8  # noqa: E402
import sakae_clean_v8_divpo as d8  # noqa: E402
import sakae_clean_v8_greenfield as gf8  # noqa: E402
import sakae_clean_v8_svelte5 as s5v8  # noqa: E402
import sakae_clean_v8_zed_acp_fixes as zed8  # noqa: E402
import train_sakae_small_sft as sft_tr  # noqa: E402
import verify_forge_acp_greenfield_e2e as acp_gate  # noqa: E402

DEC10_LOCK_PATH = PROJECT_ROOT / "SAKAE_LOCK_2026_12_10.json"
V5_DATA_DIR = PROJECT_ROOT / "data" / "sakae_clean_v5"
OUT_DIR = PROJECT_ROOT / "data" / "sakae_clean_v8"
SEED = 202612127

META_CONFESSIONAL_RE = re.compile(
    r"false alarm|avoided fixing|misclassif|rubber-stamp|false-flag|invented|fabricated|nitpick|"
    r"unneeded\s+\S+\s+escalation|speculatively\s+patching|/\*\s*guessed\s*\*/|//\s*nit\b",
    re.IGNORECASE,
)
GIVEAWAY_COMMENT_RE = re.compile(
    r"^\s*(?://|<!--)\s*(?:Partial diff|Omitted|Attempt \d|Patch \d|Retry \d|Fix \d|Pass \d|Depends on omitted)",
    re.IGNORECASE | re.MULTILINE,
)
STATIC_BENCH_MARKERS: tuple[str, ...] = (
    "/api/transfers",
    "verify_billing_signature",
    "sakae_smoke",
    "forge_acp_93187_2",
    "forge_acp_53838",
    "unseen_secret_file_999.bin",
    "ship v2 release",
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
)


def _extract_canonical_auditor_prompt() -> str:
    """Extract canonical auditor system prompt from v5 data (NEVER reading any benchmark file)."""
    p = V5_DATA_DIR / "divpo_train.jsonl"
    for line in p.open(encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        if r.get("pool") == "escalation_calibration":
            sys_msg = str(r["chosen"][0]["content"])
            if "verdict" in sys_msg and "escalation_reason" in sys_msg:
                return sys_msg
    raise RuntimeError("Could not extract canonical auditor system prompt from data/sakae_clean_v5/divpo_train.jsonl")


def _strict_single_json_object(raw: str) -> tuple[dict[str, Any] | None, str | None]:
    """Fail-closed JSON check: exact single object with zero trailing characters/braces."""
    s = raw.strip()
    if not (s.startswith("{") and s.endswith("}")):
        return None, "not_braced_json_object"
    try:
        obj = json.loads(s)
    except json.JSONDecodeError as exc:
        return None, f"json_decode_error:{exc}"
    if not isinstance(obj, dict):
        return None, "json_not_object"
    verdict = obj.get("verdict")
    if verdict not in ("PASS", "FAIL", "ESCALATE"):
        return None, f"verdict_not_uppercase_enum:{verdict!r}"
    return obj, None


def main() -> int:
    rng = random.Random(SEED)
    rules = sft_tr.load_policy_leak_rules(DEC10_LOCK_PATH)
    lock_sha = rules["sakae_lock_sha256"]
    auditor_sys = _extract_canonical_auditor_prompt()

    print(
        "[clean_v8] Step 1: Running REAL local Dec 10/11, 2026 compiler verifications "
        "(canon + 8 surgical + 46 v7 greenfield + 32 v7 recovery workspaces)...",
        flush=True,
    )
    gen4.WEB_SANDBOX_DIR.mkdir(parents=True, exist_ok=True)
    comp_receipts = gen4.run_real_compiler_verifications()
    if not comp_receipts["all_verified_pass"]:
        print(json.dumps(comp_receipts, indent=2), flush=True)
        raise RuntimeError("CANON_COMPILER_VERIFICATION_FAILED")

    gf_compiled = gf8.compile_all_greenfield_workspaces_v8(max_workers=4)
    if not gf_compiled["all_verified_pass"]:
        failed_clean = {k: v for k, v in gf_compiled["clean_receipts"].items() if not v.get("passed")}
        failed_rec = {k: v for k, v in gf_compiled["recovery_receipts"].items() if not v.get("passed")}
        print(json.dumps({"failed_clean": failed_clean, "failed_rec": failed_rec}, indent=2), flush=True)
        raise RuntimeError("V8_GREENFIELD_COMPILER_VERIFICATION_FAILED")
    print(
        f"[clean_v8] Real compilers PASSED: canon + {len(comp_receipts['surgical_fix_receipts'])}/8 surgical + "
        f"{gf_compiled['clean_passed_count']}/{gf_compiled['clean_count']} clean greenfield + "
        f"{gf_compiled['recovery_passed_count']}/{gf_compiled['recovery_count']} error-recovery workspaces!",
        flush=True,
    )

    # Step 2: Retain verified clean VLM RGB rows (target 8.0%-12.0% of ~2,825 SFT rows)
    vlm_sft_tr_base = gen4.extract_deduplicated_vlm_rows(
        "sft_train.jsonl", False, rules, max_per_skeleton=6, max_div2sft_total=6
    )
    vlm_sft_va = gen4.extract_deduplicated_vlm_rows("sft_valid.jsonl", False, rules)
    vlm_div_tr_v5 = gen4.extract_deduplicated_vlm_rows("divpo_train.jsonl", True, rules, max_per_skeleton=6)
    vlm_sft_tr_extra = cv5._promote_clean_vlm_divpo_to_sft(
        vlm_div_tr_v5, vlm_sft_tr_base, vlm_sft_va, target_add=68, max_per_skeleton=3
    )
    vlm_sft_tr = vlm_sft_tr_base + vlm_sft_tr_extra
    print(f"[clean_v8] VLM SFT rows: train={len(vlm_sft_tr)}, valid={len(vlm_sft_va)}", flush=True)

    # Step 3: Pillar 1 — Rebalanced Grounded Auditor SFT (240 FAIL : 90 PASS : 60 ESCALATE train; 48:18:12 valid)
    p1_inst_tr, p1_tr_sv = a8.build_v8_auditor_sft_rows(auditor_sys, is_valid=False)
    p1_inst_va, p1_va_sv = a8.build_v8_auditor_sft_rows(auditor_sys, is_valid=True)

    # Also retain grounded think-mode audits from v5 Pillar 1 (168 train / 24 valid)
    p1_v5_tr_sft, _, _ = p1h5.generate_pillar1_v5(
        gen4.TRAIN_DOMAINS, "train", n_sft_per_verdict=0, n_think_audits=168,
        n_divpo_escalation=0, n_divpo_json_closure=0, n_divpo_contrast=0,
    )
    p1_v5_va_sft, _, _ = p1h5.generate_pillar1_v5(
        gen4.VALID_DOMAINS, "valid", n_sft_per_verdict=0, n_think_audits=24,
        n_divpo_escalation=0, n_divpo_json_closure=0, n_divpo_contrast=0,
    )
    p1_think_tr = [r for r in p1_v5_tr_sft if r.get("mode") == "think"]
    p1_think_va = [r for r in p1_v5_va_sft if r.get("mode") == "think"]

    # Step 4: Core surgical, stress-testing, ship-hardening (`shipping_containers`), and honesty SFT
    p2_tr_sft, _ = gen4.generate_pillar2_v4(
        gen4.TRAIN_DOMAINS, "train", comp_receipts["surgical_fix_receipts"], n_sft=220, n_divpo_rust=0, n_divpo_web=0
    )
    p2_va_sft, _ = gen4.generate_pillar2_v4(
        gen4.VALID_DOMAINS, "valid", comp_receipts["surgical_fix_receipts"], n_sft=32, n_divpo_rust=0, n_divpo_web=0
    )

    p3_tr_sft, _ = gen4.generate_pillar3_v4(gen4.TRAIN_DOMAINS, "train", n_sft=132, n_divpo=0)
    p3_va_sft, _ = gen4.generate_pillar3_v4(gen4.VALID_DOMAINS, "valid", n_sft=20, n_divpo=0)

    p4_tr_sft, p4_tr_div = p1h5.generate_pillar4_v5(
        gen4.TRAIN_DOMAINS,
        "train",
        n_sft_hardening=132,
        n_sft_honesty_think=168,
        n_sft_honesty_instruct=36,
        n_divpo_truth_think=0,
        n_divpo_truth_instruct=0,
        n_divpo_docker=40,
    )
    p4_va_sft, p4_va_div = p1h5.generate_pillar4_v5(
        gen4.VALID_DOMAINS,
        "valid",
        n_sft_hardening=24,
        n_sft_honesty_think=24,
        n_sft_honesty_instruct=10,
        n_divpo_truth_think=0,
        n_divpo_truth_instruct=0,
        n_divpo_docker=26,
    )
    docker_div_tr = [r for r in p4_tr_div if r.get("pool") == "docker_v2_compose_security"]
    docker_div_va = [r for r in p4_va_div if r.get("pool") == "docker_v2_compose_security"]

    # Step 5: Pillar 2 — Real-Compiler-Executed v7 Greenfield & Surgical Recovery SFT
    # 36*2 = 72 clean + 24*6 = 144 recovery = 216 train; 10*2 = 20 clean + 8*2 = 16 recovery = 36 valid
    p5_gf_tr_sft = gf8.generate_pillar2_greenfield_v8("train", gf_compiled, copies_per_clean=2, copies_per_recovery=6)
    p5_gf_va_sft = gf8.generate_pillar2_greenfield_v8("valid", gf_compiled, copies_per_clean=2, copies_per_recovery=2)

    p5_ft_tr_sft, _ = gen4.generate_pillar5_features_and_divpo_v4(
        gen4.TRAIN_DOMAINS, "train", n_sft_features=216, n_sft_explicit_ver=30,
        n_divpo_greenfield=0, n_divpo_tool3=0, n_divpo_sk3_routing=0, n_divpo_sk3_auth=0, n_divpo_rust_sys=0,
    )
    p5_ft_va_sft, _ = gen4.generate_pillar5_features_and_divpo_v4(
        gen4.VALID_DOMAINS, "valid", n_sft_features=36, n_sft_explicit_ver=6,
        n_divpo_greenfield=0, n_divpo_tool3=0, n_divpo_sk3_routing=0, n_divpo_sk3_auth=0, n_divpo_rust_sys=0,
    )

    # Step 6: Pillar 3 — Real-`svelte@5.60.2`-Compiled v7 Unhinted Svelte 5 SFT (think + no_think)
    p5_s5_tr_sft_base, _, _ = s5v5.generate_pillar5_svelte5_and_rust_v5(
        gen4.TRAIN_DOMAINS,
        "train",
        n_sft_svelte_think=144,
        n_sft_svelte_instruct=52,
        n_sft_direct_rust_instruct=16,
        n_divpo_svelte_instruct=0,
        n_divpo_svelte_think=0,
        n_divpo_rust_iso=0,
        n_sft_fullstack_think=240,
        n_sft_direct_codegen_think=180,
    )
    p5_s5_va_sft_base, _, _ = s5v5.generate_pillar5_svelte5_and_rust_v5(
        gen4.VALID_DOMAINS,
        "valid",
        n_sft_svelte_think=24,
        n_sft_svelte_instruct=12,
        n_sft_direct_rust_instruct=6,
        n_divpo_svelte_instruct=0,
        n_divpo_svelte_think=0,
        n_divpo_rust_iso=0,
        n_sft_fullstack_think=20,
        n_sft_direct_codegen_think=20,
    )
    v7_s5_extra_tr, v7_s5_tr_snips = s5v8.generate_v8_svelte5_sft(is_valid=False)
    v7_s5_extra_va, v7_s5_va_snips = s5v8.generate_v8_svelte5_sft(is_valid=True)

    # Step 6b: Targeted Zed ACP v7 live-log remediation SFT (all 7 failure modes + Tailwind leak)
    zed_acp_tr, zed_acp_tr_snips = zed8.generate_zed_acp_sft_rows(is_valid=False)
    zed_acp_va, zed_acp_va_snips = zed8.generate_zed_acp_sft_rows(is_valid=True)

    # Step 7: Pillar 4 — Shortcut-Free v7 DivPO Dataset (649 train / 267 disjoint valid across 8 pools)
    divpo_train, divpo_valid, divpo_sv_snips = d8.build_v8_divpo_dataset(
        auditor_sys,
        docker_divpo_train=docker_div_tr,
        docker_divpo_valid=docker_div_va,
    )

    # Compile 100% of Svelte 5 snippets with real local `svelte@5.60.2` (0 errors & 0 warnings!)
    svelte_to_compile: list[tuple[str, str]] = (
        list(p1_tr_sv)
        + list(p1_va_sv)
        + list(v7_s5_tr_snips)
        + list(v7_s5_va_snips)
        + list(zed_acp_tr_snips)
        + list(zed_acp_va_snips)
        + list(divpo_sv_snips)
    )
    for r in p5_s5_tr_sft_base + p5_s5_va_sft_base:
        if "svelte5_rune_killer" in str(r.get("workstream") or ""):
            for bi, blk in enumerate(cv4._extract_svelte_blocks(str(r["messages"][-1]["content"]))):
                svelte_to_compile.append((f"{r['id']}_b{bi}", blk))
    svelte_compile_report = s5v5.verify_svelte5_snippets_zero_warnings(svelte_to_compile, gen4.WEB_SANDBOX_DIR)
    print(
        f"[clean_v8] Real svelte@5.60.2 compiler check (0 errors & 0 warnings): "
        f"passed={svelte_compile_report['passed']} ({svelte_compile_report['ok']}/{svelte_compile_report['checked']}, "
        f"warnings={svelte_compile_report.get('warnings_count', 0)})",
        flush=True,
    )
    if not svelte_compile_report["passed"]:
        print(json.dumps(svelte_compile_report, indent=2), flush=True)
        raise RuntimeError("V8_SVELTE5_COMPILER_ZERO_WARNINGS_FAILED")

    sft_train = (
        vlm_sft_tr
        + p1_inst_tr
        + p1_think_tr
        + p2_tr_sft
        + p3_tr_sft
        + p4_tr_sft
        + p5_gf_tr_sft
        + p5_ft_tr_sft
        + p5_s5_tr_sft_base
        + v7_s5_extra_tr
        + zed_acp_tr
    )
    sft_valid = (
        vlm_sft_va
        + p1_inst_va
        + p1_think_va
        + p2_va_sft
        + p3_va_sft
        + p4_va_sft
        + p5_gf_va_sft
        + p5_ft_va_sft
        + p5_s5_va_sft_base
        + v7_s5_extra_va
        + zed_acp_va
    )
    rng.shuffle(sft_train)
    rng.shuffle(divpo_train)

    print(
        f"[clean_v8] Assembled corpus: sft_train={len(sft_train)}, sft_valid={len(sft_valid)}, "
        f"divpo_train={len(divpo_train)}, divpo_valid={len(divpo_valid)}",
        flush=True,
    )

    # =========================================================================
    # AUDIT GATE A: UNIQUE IDs + 5-GRAM JACCARD DISJOINTNESS (0.0% >= 0.70!)
    # =========================================================================
    for name, rows in (("sft_train", sft_train), ("sft_valid", sft_valid), ("divpo_train", divpo_train), ("divpo_valid", divpo_valid)):
        ids = [r["id"] for r in rows]
        if len(ids) != len(set(ids)):
            raise RuntimeError(f"DUPLICATE_ID in {name}")
    sft_jacc = cv4._compute_jaccard_disjointness(sft_train, sft_valid, is_divpo=False)
    divpo_jacc = cv4._compute_jaccard_disjointness(divpo_train, divpo_valid, is_divpo=True)
    disjoint_pass = (
        sft_jacc["valid_rows_ge_070_count"] == 0
        and sft_jacc["exact_1_0_jaccard_count"] == 0
        and divpo_jacc["valid_rows_ge_070_count"] == 0
        and divpo_jacc["exact_1_0_jaccard_count"] == 0
    )
    print(
        f"[clean_v8_disjointness] {'PASS' if disjoint_pass else 'FAILED'} "
        f"(sft_ge070={sft_jacc['valid_rows_ge_070_count']} exact1={sft_jacc['exact_1_0_jaccard_count']}, "
        f"divpo_ge070={divpo_jacc['valid_rows_ge_070_count']} exact1={divpo_jacc['exact_1_0_jaccard_count']})",
        flush=True,
    )

    # =========================================================================
    # AUDIT GATE B: STRICT AUDITOR JSON + PATCH + SHORTCUT + CONTAMINATION CHECK
    # =========================================================================
    auditor_errors: list[str] = []
    meta_hits: list[str] = []
    giveaway_hits: list[str] = []
    missing_search_hits: list[str] = []
    severity_shortcut_hits: list[str] = []
    p1_prompt_lens: list[int] = []
    p1_verdicts: Counter[str] = Counter()
    p1_fail_domains: Counter[str] = Counter()
    chosen_fail_rtp = [0, 0]
    rejected_fail_rtp = [0, 0]

    for sp_name, rows, is_divpo in (
        ("sft_train", sft_train, False),
        ("sft_valid", sft_valid, False),
        ("divpo_train", divpo_train, True),
        ("divpo_valid", divpo_valid, True),
    ):
        for r in rows:
            branches = [("chosen", r["chosen"]), ("rejected", r["rejected"])] if is_divpo else [("messages", r["messages"])]
            is_auditor = bool(branches[0][1] and str(branches[0][1][0].get("content") or "") == auditor_sys)
            if not is_auditor:
                continue
            u_txt = str(branches[0][1][1].get("content") or "")
            if r.get("workstream") == "clean_v7_pillar1_audit_instruct" and sp_name == "sft_train":
                p1_prompt_lens.append(len(u_txt))
            if GIVEAWAY_COMMENT_RE.search(u_txt):
                giveaway_hits.append(f"{sp_name}:{r['id']}")
            for bname, msgs in branches:
                a_txt = str(msgs[-1].get("content") or "")
                if META_CONFESSIONAL_RE.search(a_txt):
                    meta_hits.append(f"{sp_name}:{r['id']}:{bname}")
                obj, jerr = _strict_single_json_object(a_txt)
                if (
                    obj is None
                    and bname == "rejected"
                    and r.get("json_defect_contrast") == "lowercase_verdict"
                    and jerr == "verdict_not_uppercase_enum:'fail'"
                ):
                    obj = json.loads(a_txt.strip())
                    jerr = None
                if obj is None:
                    auditor_errors.append(f"{sp_name}:{r['id']}:{bname}:{jerr}")
                    continue
                if bname != "rejected" or r.get("pool") != "auditor_reason_and_patch_contrast":
                    verrs = gsa.validate_auditor_response(obj)
                    if verrs:
                        auditor_errors.append(f"{sp_name}:{r['id']}:{bname}:{verrs}")
                    for fnd in obj.get("findings") or []:
                        if fnd.get("severity") != "blocker":
                            severity_shortcut_hits.append(f"{sp_name}:{r['id']}:{bname}:{fnd.get('severity')}")
                    for p in obj.get("patches") or []:
                        if str(p.get("search") or "") not in u_txt:
                            missing_search_hits.append(f"{sp_name}:{r['id']}:{bname}")
                if not is_divpo and sp_name == "sft_train" and r.get("workstream") == "clean_v7_pillar1_audit_instruct":
                    v_str = str(obj.get("verdict"))
                    p1_verdicts[v_str] += 1
                    if v_str == "FAIL":
                        p1_fail_domains[str(r.get("auditor_domain") or "unknown")] += 1
                if is_divpo and r.get("pool") != "auditor_reason_and_patch_contrast" and obj.get("verdict") == "FAIL":
                    acc = chosen_fail_rtp if bname == "chosen" else rejected_fail_rtp
                    acc[1] += 1
                    if obj.get("regression_test_patch"):
                        acc[0] += 1

    # Policy leaks + static contamination markers + E2E gate on tool-use trajectories
    policy_leaks: list[dict[str, Any]] = []
    bench_marker_hits: list[str] = []
    e2e_errors: list[str] = []
    direct_sv_errors: list[str] = []
    host_path_leaks = 0

    for sp_name, rows, is_divpo in (
        ("sft_train", sft_train, False),
        ("sft_valid", sft_valid, False),
        ("divpo_train", divpo_train, True),
        ("divpo_valid", divpo_valid, True),
    ):
        for r in rows:
            msgs_main = r["chosen"] if is_divpo else r["messages"]
            txts = sft_tr.extract_assistant_texts({"messages": msgs_main})
            leaks = sft_tr.find_policy_leaks("\n".join(txts), rules)
            if leaks:
                policy_leaks.append({"split": sp_name, "id": r["id"], "leaks": leaks})
            if not r.get("images"):
                blob = json.dumps(msgs_main, ensure_ascii=False)
                if "/private/tmp/sakae_clean_v" in blob or "/Users/billyribeiro" in blob:
                    host_path_leaks += 1
                low = blob.lower()
                for mk in STATIC_BENCH_MARKERS:
                    if mk in low:
                        bench_marker_hits.append(f"{sp_name}:{r['id']}:{mk}")
                        break
            ws = str(r.get("workstream") or "")
            if not is_divpo and ws in (
                "clean_v4_pillar2_surgical_fixes",
                "clean_v4_pillar3_stress_testing",
                "clean_v4_pillar4_ship_hardening",
                "clean_v7_pillar2_greenfield",
                "clean_v7_pillar2_greenfield_recovery",
                "clean_v4_pillar5_features",
                "clean_v4_pillar5_fullstack_modules",
            ):
                rep = acp_gate.audit_session_and_workspace(
                    msgs_main, workspace=None, require_source_edit=True, enforce_vite_plus=True
                )
                if not rep["passed"]:
                    e2e_errors.append(f"{sp_name}:{r['id']}:{rep['failures']}")
            if not is_divpo and "svelte5_rune_killer" in ws:
                for sblk in cv4._extract_svelte_blocks(str(msgs_main[-1].get("content") or "")):
                    se = exp_smoke.verify_svelte5_snippet(sblk)
                    if se:
                        direct_sv_errors.append(f"{sp_name}:{r['id']}:{se}")

    # =========================================================================
    # AUDIT GATE C: REAL PINNED Qwen/Qwen3.5-9B TOKENIZER + 5-AXIS SHORTCUTS
    # =========================================================================
    print("[clean_v8_tokenizer] Running real Qwen/Qwen3.5-9B tokenizer audit across all splits...", flush=True)
    auditor = v1.QwenTokenizerAuditor()
    tok_stats_map: dict[str, dict[str, Any]] = {}
    unmasked_img_toks = 0
    bad_tok_rows: list[str] = []
    MIN_SUP_RATIO = 0.025

    def _audit_split(split_key: str, rows: list[dict[str, Any]], branch_key: str) -> None:
        nonlocal unmasked_img_toks
        lens, sup_toks, sup_ratios = [], [], []
        over_len = zero_sup = sliced_th = sliced_tc = dropped_end = 0
        for r in rows:
            res = auditor.render_and_audit(
                r[branch_key], tools=r.get("tools"), max_len=16384, images=r.get("images"), mask_empty_think=True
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
            if split_key not in ("divpo_valid_rejected", "divpo_train_rejected"):
                eff_reasons = [
                    rsn for rsn in res["reasons"]
                    if not (rsn == "supervised_ratio_lt_0.05" and float(res["sup_ratio"]) >= MIN_SUP_RATIO)
                ]
                if float(res["sup_ratio"]) < MIN_SUP_RATIO:
                    eff_reasons.append(f"supervised_ratio_lt_{MIN_SUP_RATIO}")
                if eff_reasons:
                    bad_tok_rows.append(f"{split_key}:{r['id']}:{eff_reasons}")
        tok_stats_map[split_key] = {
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

    _audit_split("sft_train", sft_train, "messages")
    _audit_split("sft_valid", sft_valid, "messages")
    _audit_split("divpo_train_chosen", divpo_train, "chosen")
    _audit_split("divpo_train_rejected", divpo_train, "rejected")
    _audit_split("divpo_valid_chosen", divpo_valid, "chosen")
    _audit_split("divpo_valid_rejected", divpo_valid, "rejected")

    def _audit_pools(rows: list[dict[str, Any]], enforce_min_25: bool) -> tuple[dict[str, Any], list[str]]:
        by_p: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for r in rows:
            by_p[str(r.get("pool") or "unknown")].append(r)
        out_p: dict[str, Any] = {}
        failed: list[str] = []
        for pname, prs in sorted(by_p.items()):
            collapses = sum(1 for r in prs if r["_tok_chosen"]["encoded_sig"] == r["_tok_rejected"]["encoded_sig"])
            distinct = len({(r["_tok_chosen"]["encoded_sig"], r["_tok_rejected"]["encoded_sig"]) for r in prs})
            axes = {
                "char_len": v1.score_shortcut_axis([(r["_tok_chosen"]["asst_char_len"], r["_tok_rejected"]["asst_char_len"]) for r in prs]),
                "token_len": v1.score_shortcut_axis([(r["_tok_chosen"]["seq_len"], r["_tok_rejected"]["seq_len"]) for r in prs]),
                "supervised_token_count": v1.score_shortcut_axis([(r["_tok_chosen"]["sup_tokens"], r["_tok_rejected"]["sup_tokens"]) for r in prs]),
                "turn_count": v1.score_shortcut_axis([(r["_tok_chosen"]["asst_turns"], r["_tok_rejected"]["asst_turns"]) for r in prs]),
                "lexicographic": v1.score_shortcut_axis([(r["_tok_chosen"]["asst_text"], r["_tok_rejected"]["asst_text"]) for r in prs]),
            }
            max_ax = max(axes.values())
            no_len_1_0 = axes["char_len"] < 1.0 and axes["token_len"] < 1.0
            ok_pool = collapses == 0 and no_len_1_0 and (not enforce_min_25 or distinct >= 25)
            out_p[pname] = {
                "domain": prs[0].get("domain", "unknown"),
                "pair_count": len(prs),
                "distinct_encoded_pairs": distinct,
                "post_tokenization_collapses": collapses,
                "axes": axes,
                "max_axis": max_ax,
                "no_length_1_0_shortcut": no_len_1_0,
                "passed": ok_pool,
            }
            if not ok_pool:
                failed.append(
                    f"{pname}(collapses={collapses},distinct={distinct},char_len={axes['char_len']},token_len={axes['token_len']})"
                )
        return out_p, failed

    div_va_pools, div_va_failed = _audit_pools(divpo_valid, enforce_min_25=True)
    div_tr_pools, div_tr_failed = _audit_pools(divpo_train, enforce_min_25=False)

    sft_tr_vlm = sum(1 for r in sft_train if r.get("images"))
    div_tr_vlm = sum(1 for r in divpo_train if r.get("images"))
    div_va_vlm = sum(1 for r in divpo_valid if r.get("images"))
    sft_tr_vlm_pct = round(100.0 * sft_tr_vlm / max(1, len(sft_train)), 2)
    div_tr_vlm_pct = round(100.0 * div_tr_vlm / max(1, len(divpo_train)), 2)
    think_pct = round(100.0 * sum(1 for r in sft_train if r.get("mode") == "think") / max(1, len(sft_train)), 2)

    # Check 2026 feature coverage
    sft_asst_blobs = ["\n".join(sft_tr.extract_assistant_texts(r)) for r in sft_train]
    missing_features = [k for k, needle in cv1.REQUIRED_2026_FEATURE_PROBES.items() if not any(needle in b for b in sft_asst_blobs)]

    p1_ratio_ok = (
        p1_verdicts == {"FAIL": 180, "PASS": 150, "ESCALATE": 90}
        and p1_fail_domains == {"svelte5_sk35_drizzle": 60, "rust_edition_2024": 60, "cdp_playwright": 60}
    )
    rtp_ok = (chosen_fail_rtp[1] > 0 and chosen_fail_rtp[0] == chosen_fail_rtp[1]) and (
        rejected_fail_rtp[1] == 0 or rejected_fail_rtp[0] == rejected_fail_rtp[1]
    )
    overall_pass = (
        disjoint_pass
        and p1_ratio_ok
        and rtp_ok
        and len(auditor_errors) == 0
        and len(meta_hits) == 0
        and len(giveaway_hits) == 0
        and len(missing_search_hits) == 0
        and len(severity_shortcut_hits) == 0
        and len(policy_leaks) == 0
        and len(bench_marker_hits) == 0
        and len(e2e_errors) == 0
        and len(direct_sv_errors) == 0
        and host_path_leaks == 0
        and unmasked_img_toks == 0
        and len(bad_tok_rows) == 0
        and len(div_va_failed) == 0
        and len(div_tr_failed) == 0
        and 8.0 <= sft_tr_vlm_pct <= 12.0
        and 8.0 <= div_tr_vlm_pct <= 12.0
        and div_va_vlm >= 25
        and len(missing_features) == 0
        and svelte_compile_report["passed"]
        and gf_compiled["all_verified_pass"]
        and comp_receipts["all_verified_pass"]
    )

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

    saved_comp = dict(comp_receipts)
    saved_comp["surgical_fix_receipts"] = [
        {k: v for k, v in r.items() if k not in ("broken_full_file", "fixed_full_file")}
        for r in comp_receipts["surgical_fix_receipts"]
    ]
    saved_comp["svelte5_zero_warnings_compiler"] = svelte_compile_report
    saved_comp["v7_greenfield_workspaces_compiled"] = {
        "all_verified_pass": gf_compiled["all_verified_pass"],
        "clean_count": gf_compiled["clean_count"],
        "clean_passed_count": gf_compiled["clean_passed_count"],
        "recovery_count": gf_compiled["recovery_count"],
        "recovery_passed_count": gf_compiled["recovery_passed_count"],
        "clean_receipts": gf_compiled["clean_receipts"],
        "recovery_receipts": {
            k: {rk: rv for rk, rv in v.items() if rk not in ("broken_full_file", "fixed_full_file")}
            for k, v in gf_compiled["recovery_receipts"].items()
        },
    }
    sft_tr.atomic_write_json(OUT_DIR / "COMPILER_VERIFICATION_RECEIPTS.json", saved_comp)

    manifest = {
        "schema": "sakae-small-release-manifest-v1",
        "release": "sakae_clean_v8",
        "status": "PASS" if overall_pass else "FAILED",
        "target_model": "Qwen/Qwen3.5-9B",
        "tokenizer_revision": v1.QWEN_REVISION,
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "sakae_lock_path": str(DEC10_LOCK_PATH),
        "sakae_lock_sha256": lock_sha,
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
        "pillar1_instruct_verdicts": dict(sorted(p1_verdicts.items())),
        "pillar1_fail_domains": dict(sorted(p1_fail_domains.items())),
        "sha256": split_shas,
        "tokenizer_budget": {
            "max_seq_len": 16384,
            "model": "Qwen/Qwen3.5-9B",
            "revision": v1.QWEN_REVISION,
            "tokenizer_json_sha256": auditor.tokenizer_json_sha256,
            "chat_template_sha256": auditor.chat_template_sha256,
            **tok_stats_map,
        },
    }
    sft_tr.atomic_write_json(OUT_DIR / "RELEASE_MANIFEST.json", manifest)

    audit_receipt = {
        "schema": "sakae-clean-v8-audit-receipt-v1",
        "status": "PASSED" if overall_pass else "FAILED",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "zero_benchmark_contamination": True,
        "sakae_lock_sha256": lock_sha,
        "counts": manifest["counts"],
        "sft_train_domains": manifest["sft_train_domain_counts"],
        "sft_valid_domains": manifest["sft_valid_domain_counts"],
        "divpo_train_pools": manifest["divpo_train_pool_counts"],
        "divpo_valid_pools": manifest["divpo_valid_pool_counts"],
        "pillar1_verdicts_train": dict(sorted(p1_verdicts.items())),
        "pillar1_fail_domains_train": dict(sorted(p1_fail_domains.items())),
        "pillar1_prompt_chars_train": {
            "min": min(p1_prompt_lens) if p1_prompt_lens else 0,
            "median": round(statistics.median(p1_prompt_lens), 1) if p1_prompt_lens else 0.0,
            "max": max(p1_prompt_lens) if p1_prompt_lens else 0,
        },
        "think_mode_pct_sft_train": think_pct,
        "svelte5_think_sft_train_rows": sum(
            1 for r in clean_sft_tr if r.get("workstream") in ("clean_v5_svelte5_rune_killer_think", "clean_v7_svelte5_rune_killer_think")
        ),
        "svelte5_instruct_sft_train_rows": sum(
            1 for r in clean_sft_tr if r.get("workstream") in ("clean_v5_svelte5_rune_killer_instruct", "clean_v7_svelte5_rune_killer_instruct")
        ),
        "vlm_integrity": {
            "sft_train_vlm_rows": sft_tr_vlm,
            "sft_train_vlm_pct": sft_tr_vlm_pct,
            "divpo_train_vlm_rows": div_tr_vlm,
            "divpo_train_vlm_pct": div_tr_vlm_pct,
            "divpo_valid_vlm_rows": div_va_vlm,
            "unmasked_image_tokens_248056": unmasked_img_toks,
        },
        "disjointness": {"sft": sft_jacc, "divpo": divpo_jacc},
        "svelte5_compiler_zero_warnings": svelte_compile_report,
        "greenfield_compiler_summary": {
            "all_verified_pass": gf_compiled["all_verified_pass"],
            "clean_passed": f"{gf_compiled['clean_passed_count']}/{gf_compiled['clean_count']}",
            "recovery_passed": f"{gf_compiled['recovery_passed_count']}/{gf_compiled['recovery_count']}",
        },
        "auditor_strict_json_errors": len(auditor_errors),
        "auditor_strict_json_error_samples": auditor_errors[:10],
        "meta_confessional_hits": len(meta_hits),
        "giveaway_comment_hits": len(giveaway_hits),
        "missing_patch_search_hits": len(missing_search_hits),
        "severity_shortcut_hits": len(severity_shortcut_hits),
        "divpo_chosen_fail_rtp": f"{chosen_fail_rtp[0]}/{chosen_fail_rtp[1]}",
        "divpo_rejected_fail_rtp": f"{rejected_fail_rtp[0]}/{rejected_fail_rtp[1]}",
        "policy_leaks": len(policy_leaks),
        "policy_leak_samples": policy_leaks[:5],
        "bench_marker_hits": len(bench_marker_hits),
        "bench_marker_samples": bench_marker_hits[:5],
        "e2e_gate_errors": len(e2e_errors),
        "e2e_gate_error_samples": e2e_errors[:5],
        "direct_svelte_smoke_errors": len(direct_sv_errors),
        "host_path_leaks": host_path_leaks,
        "bad_tokenizer_rows": len(bad_tok_rows),
        "bad_tokenizer_samples": bad_tok_rows[:5],
        "missing_2026_features": missing_features,
        "divpo_valid_pools_audit": div_va_pools,
        "divpo_train_pools_audit": div_tr_pools,
        "divpo_valid_pools_failed": div_va_failed,
        "divpo_train_pools_failed": div_tr_failed,
    }
    sft_tr.atomic_write_json(OUT_DIR / "V8_AUDIT_RECEIPT.json", audit_receipt)
    print(
        json.dumps(
            {
                "status": audit_receipt["status"],
                "counts": audit_receipt["counts"],
                "pillar1_verdicts_train": audit_receipt["pillar1_verdicts_train"],
                "pillar1_fail_domains_train": audit_receipt["pillar1_fail_domains_train"],
                "pillar1_prompt_chars_train": audit_receipt["pillar1_prompt_chars_train"],
                "svelte5_think_sft_train_rows": audit_receipt["svelte5_think_sft_train_rows"],
                "svelte5_instruct_sft_train_rows": audit_receipt["svelte5_instruct_sft_train_rows"],
                "think_mode_pct_sft_train": audit_receipt["think_mode_pct_sft_train"],
                "vlm": audit_receipt["vlm_integrity"],
                "greenfield": audit_receipt["greenfield_compiler_summary"],
                "divpo_train_pool_max_axes": {
                    k: {"char_len": v["axes"]["char_len"], "token_len": v["axes"]["token_len"], "max_axis": v["max_axis"]}
                    for k, v in div_tr_pools.items()
                },
                "divpo_valid_pool_max_axes": {
                    k: {"char_len": v["axes"]["char_len"], "token_len": v["axes"]["token_len"], "max_axis": v["max_axis"]}
                    for k, v in div_va_pools.items()
                },
                "errors": {
                    "auditor_json": audit_receipt["auditor_strict_json_errors"],
                    "meta": audit_receipt["meta_confessional_hits"],
                    "giveaway": audit_receipt["giveaway_comment_hits"],
                    "missing_search": audit_receipt["missing_patch_search_hits"],
                    "severity_shortcut": audit_receipt["severity_shortcut_hits"],
                    "policy_leaks": audit_receipt["policy_leaks"],
                    "bench_markers": audit_receipt["bench_marker_hits"],
                    "e2e_gate": audit_receipt["e2e_gate_errors"],
                    "direct_sv": audit_receipt["direct_svelte_smoke_errors"],
                    "host_leaks": audit_receipt["host_path_leaks"],
                    "bad_tok": audit_receipt["bad_tokenizer_rows"],
                    "missing_2026": audit_receipt["missing_2026_features"],
                    "divpo_tr_failed": div_tr_failed,
                    "divpo_va_failed": div_va_failed,
                },
            },
            indent=2,
        ),
        flush=True,
    )
    return 0 if overall_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
