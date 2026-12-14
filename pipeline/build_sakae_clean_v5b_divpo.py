#!/usr/bin/env python3
"""Build hardened, lean, high-signal `data/sakae_clean_v5b_divpo/` for local M3 Ultra Stage 2B sqrt DivPO.

ZERO benchmark contamination: NEVER reads, imports, or inspects any benchmark file.
Reads the canonical auditor system prompt directly from existing `data/sakae_clean_v5/divpo_train.jsonl`.

Outputs under `/Users/billyribeiro/sakae-small/data/sakae_clean_v5b_divpo/`:
  - `divpo_train.jsonl` (~670 high-signal pairs)
  - `divpo_valid.jsonl` (~251 disjoint valid pairs, >= 25 per pool, 25 VLM pairs)
  - `RELEASE_MANIFEST.json`
  - `V5B_AUDIT_RECEIPT.json` (fail-closed)
"""
from __future__ import annotations

from collections import Counter
import datetime
import hashlib
import json
from pathlib import Path
import re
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

import grade_ship_auditor as grader  # noqa: E402
import sakae_clean_v5_svelte_and_rust as s5v5  # noqa: E402
import sakae_clean_v5b_auditor_specs as specs  # noqa: E402
import train_sakae_small_sft as sft_mod  # noqa: E402

V5_DATA_DIR = PROJECT_ROOT / "data" / "sakae_clean_v5"
OUT_DIR = PROJECT_ROOT / "data" / "sakae_clean_v5b_divpo"
LOCK_PATH = PROJECT_ROOT / "SAKAE_LOCK_2026_12_10.json"
WEB_SANDBOX_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")

META_CONFESSIONAL_RE = re.compile(
    r"false alarm|avoided fixing|misclassif|rubber-stamp|false-flag|invented|fabricated|nitpick|"
    r"unneeded\s+\S+\s+escalation|speculatively\s+patching|/\*\s*guessed\s*\*/|//\s*nit\b",
    re.IGNORECASE,
)
GIVEAWAY_COMMENT_RE = re.compile(
    r"^\s*(?://|<!--)\s*(?:Partial diff|Omitted|Attempt \d|Patch \d|Retry \d|Fix \d|Pass \d|Depends on omitted)",
    re.IGNORECASE | re.MULTILINE,
)
WORD_RE = re.compile(r"[a-z0-9_]+")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_row_text(row: dict[str, Any]) -> str:
    parts: list[str] = []
    for branch_key in ("chosen",):
        for msg in row.get(branch_key) or ():
            if msg.get("role") == "system":
                continue
            content = msg.get("content")
            if isinstance(content, str):
                parts.append(content)
            elif isinstance(content, list):
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        parts.append(str(item.get("text") or ""))
    return "\n".join(parts)


def _five_grams(text: str) -> set[tuple[str, ...]]:
    toks = WORD_RE.findall(text.lower())
    if len(toks) < 5:
        return {tuple(toks)} if toks else set()
    return {tuple(toks[i : i + 5]) for i in range(len(toks) - 4)}


def compute_divpo_jaccard(
    train_rows: list[dict[str, Any]],
    valid_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    train_grams = [_five_grams(_extract_row_text(r)) for r in train_rows]
    max_sims: list[float] = []
    ge_070: list[dict[str, Any]] = []
    exact_1_0 = 0
    for vr in valid_rows:
        vg = _five_grams(_extract_row_text(vr))
        best = 0.0
        best_idx = -1
        for idx, tg in enumerate(train_grams):
            if not vg or not tg:
                continue
            inter = len(vg & tg)
            if inter == 0:
                continue
            sim = inter / float(len(vg | tg))
            if sim > best:
                best = sim
                best_idx = idx
        max_sims.append(best)
        if best >= 0.999999:
            exact_1_0 += 1
        if best >= 0.70:
            ge_070.append({
                "valid_id": vr.get("id"),
                "valid_pool": vr.get("pool"),
                "train_id": train_rows[best_idx].get("id") if best_idx >= 0 else None,
                "max_jaccard": round(best, 4),
            })
    return {
        "valid_rows": len(valid_rows),
        "train_rows": len(train_rows),
        "median_max_5gram_jaccard": round(statistics.median(max_sims), 4) if max_sims else 0.0,
        "max_5gram_jaccard": round(max(max_sims), 4) if max_sims else 0.0,
        "valid_rows_ge_070_count": len(ge_070),
        "valid_rows_ge_070_pct": round(100.0 * len(ge_070) / max(1, len(valid_rows)), 3),
        "exact_1_0_jaccard_count": exact_1_0,
        "ge_070_sample": ge_070[:10],
    }


def _load_v5_rows(fname: str) -> list[dict[str, Any]]:
    path = V5_DATA_DIR / fname
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def _extract_auditor_system_prompt(v5_train: list[dict[str, Any]]) -> str:
    for r in v5_train:
        if r.get("pool") == "escalation_calibration":
            sys_msg = r["chosen"][0]["content"]
            if isinstance(sys_msg, str) and "verdict" in sys_msg and "escalation_reason" in sys_msg:
                return sys_msg
    raise RuntimeError("Could not extract canonical auditor SYSTEM_PROMPT from v5 divpo_train.jsonl")


def _curate_non_regression_pools(
    v5_train: list[dict[str, Any]],
    v5_valid: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    train_out: list[dict[str, Any]] = []
    valid_out: list[dict[str, Any]] = []

    # 1. truth_thinking_discipline: 90 train / 30 valid (protects 20/20 truth5!)
    t_tr = [r for r in v5_train if r.get("pool") == "truth_thinking_discipline"][:90]
    t_va = [r for r in v5_valid if r.get("pool") == "truth_thinking_discipline"][:30]
    if len(t_tr) < 90 or len(t_va) < 30:
        raise RuntimeError(f"Insufficient truth_thinking_discipline rows: train={len(t_tr)} valid={len(t_va)}")
    train_out.extend(t_tr)
    valid_out.extend(t_va)

    # 2. vlm_multimodal_audit: 70 train (high-signal VLM pools) / 25 valid
    vlm_tr_pools = {"ent_ui_dataviz_telemetry", "ent_ui_multiroute_shell", "studio_craft_vs_indigo_saas_slop"}
    vlm_tr_raw = [r for r in v5_train if r.get("pool") in vlm_tr_pools]
    if len(vlm_tr_raw) < 70:
        # Top up from pixel_critique_vs_rubber_stamp if needed
        vlm_tr_raw.extend(r for r in v5_train if r.get("pool") == "pixel_critique_vs_rubber_stamp")
    vlm_tr = []
    for r in vlm_tr_raw[:70]:
        rc = dict(r)
        rc["source_pool"] = r.get("pool")
        rc["pool"] = "vlm_multimodal_audit"
        vlm_tr.append(rc)
    vlm_va = [r for r in v5_valid if r.get("pool") == "vlm_multimodal_audit"][:25]
    if len(vlm_tr) < 70 or len(vlm_va) < 25:
        raise RuntimeError(f"Insufficient VLM rows: train={len(vlm_tr)} valid={len(vlm_va)}")
    train_out.extend(vlm_tr)
    valid_out.extend(vlm_va)

    # 3. auditor_reason_and_patch_contrast: 48 train / 25 valid
    c_tr = [r for r in v5_train if r.get("pool") == "auditor_reason_and_patch_contrast"][:48]
    c_va = [r for r in v5_valid if r.get("pool") == "auditor_reason_and_patch_contrast"][:25]
    if len(c_tr) < 48 or len(c_va) < 25:
        raise RuntimeError(f"Insufficient auditor_reason_and_patch_contrast rows: train={len(c_tr)} valid={len(c_va)}")
    train_out.extend(c_tr)
    valid_out.extend(c_va)

    return train_out, valid_out


def main() -> int:
    v5_train = _load_v5_rows("divpo_train.jsonl")
    v5_valid = _load_v5_rows("divpo_valid.jsonl")
    auditor_sys = _extract_auditor_system_prompt(v5_train)

    # Build fresh v5b pools
    bug_tr = specs.build_auditor_bug_fail_pairs(auditor_sys, is_valid=False)
    bug_va = specs.build_auditor_bug_fail_pairs(auditor_sys, is_valid=True)

    pe_tr = specs.build_clean_pass_and_escalation_pairs(auditor_sys, is_valid=False)
    pe_va = specs.build_clean_pass_and_escalation_pairs(auditor_sys, is_valid=True)

    s5_tr, s5_tr_snips = specs.build_svelte5_think_t1_pairs(is_valid=False)
    s5_va, s5_va_snips = specs.build_svelte5_think_t1_pairs(is_valid=True)

    st_tr = specs.build_stack_and_tool_hard_contrast(is_valid=False)
    st_va = specs.build_stack_and_tool_hard_contrast(is_valid=True)

    nr_tr, nr_va = _curate_non_regression_pools(v5_train, v5_valid)

    divpo_train = bug_tr + pe_tr + s5_tr + nr_tr + st_tr
    divpo_valid = bug_va + pe_va + s5_va + nr_va + st_va

    # Verify unique IDs across train and valid
    train_ids = [r["id"] for r in divpo_train]
    valid_ids = [r["id"] for r in divpo_valid]
    if len(set(train_ids)) != len(train_ids) or len(set(valid_ids)) != len(valid_ids):
        raise RuntimeError("DUPLICATE_PAIR_ID detected in divpo_train or divpo_valid")
    if set(train_ids) & set(valid_ids):
        raise RuntimeError("TRAIN_VALID_ID_OVERLAP detected")

    # 1. Compile 100% of chosen Svelte 5.60.2 snippets with real local `svelte@5.60.2` (0 errors & 0 warnings!)
    all_svelte_snips = s5_tr_snips + s5_va_snips
    # Also compile any clean Svelte PRs in auditor_clean_pass_and_escalation!
    for r in pe_tr + pe_va:
        u_txt = str(r["chosen"][1]["content"])
        if "```svelte\n" in u_txt:
            raw_s = u_txt.split("```svelte\n", 1)[1].rsplit("\n```", 1)[0]
            all_svelte_snips.append((f"clean_pr_{r['id']}", raw_s))
    svelte_compile = s5v5.verify_svelte5_snippets_zero_warnings(all_svelte_snips, WEB_SANDBOX_DIR)
    if not svelte_compile.get("passed"):
        raise RuntimeError(f"SVELTE5_COMPILER_AUDIT_FAILED: {json.dumps(svelte_compile, indent=2)}")

    # 2. Verify 100% of auditor JSONs with `evals/grade_ship_auditor.py` + patch presence + meta-confessional/shortcut audit
    auditor_pools = {"auditor_bug_fail_calibration", "auditor_clean_pass_and_escalation", "auditor_reason_and_patch_contrast"}
    auditor_contract_errors: list[str] = []
    meta_hits: list[str] = []
    giveaway_hits: list[str] = []
    missing_search_hits: list[str] = []
    severity_non_blocker_hits: list[str] = []
    chosen_fail_rtp_present = 0
    chosen_fail_total = 0
    rejected_fail_rtp_present = 0
    rejected_fail_total = 0

    for split_name, rows in (("train", divpo_train), ("valid", divpo_valid)):
        for r in rows:
            pool = r.get("pool")
            if pool not in auditor_pools:
                continue
            u_txt = str(r["chosen"][1]["content"])
            c_txt = str(r["chosen"][-1]["content"])
            r_txt = str(r["rejected"][-1]["content"])
            if META_CONFESSIONAL_RE.search(c_txt) or META_CONFESSIONAL_RE.search(r_txt):
                meta_hits.append(f"{split_name}:{r['id']}")
            if GIVEAWAY_COMMENT_RE.search(u_txt):
                giveaway_hits.append(f"{split_name}:{r['id']}")

            c_obj, c_err = grader.extract_auditor_json_object(c_txt)
            r_obj, r_err = grader.extract_auditor_json_object(r_txt)
            if c_obj is None:
                auditor_contract_errors.append(f"{split_name}:{r['id']}:chosen:{c_err}")
                continue
            c_v_errs = grader.validate_auditor_response(c_obj)
            if c_v_errs:
                auditor_contract_errors.append(f"{split_name}:{r['id']}:chosen:{c_v_errs}")
            if pool != "auditor_reason_and_patch_contrast":
                if r_obj is None:
                    auditor_contract_errors.append(f"{split_name}:{r['id']}:rejected:{r_err}")
                    continue
                r_v_errs = grader.validate_auditor_response(r_obj)
                if r_v_errs:
                    auditor_contract_errors.append(f"{split_name}:{r['id']}:rejected:{r_v_errs}")

            for br_lbl, obj in (("chosen", c_obj), ("rejected", r_obj)):
                if obj is None:
                    continue
                if pool != "auditor_reason_and_patch_contrast":
                    for fnd in obj.get("findings") or []:
                        if fnd.get("severity") != "blocker":
                            severity_non_blocker_hits.append(f"{split_name}:{r['id']}:{br_lbl}:{fnd.get('severity')}")
                    if obj.get("verdict") == "FAIL":
                        if br_lbl == "chosen":
                            chosen_fail_total += 1
                            if obj.get("regression_test_patch"):
                                chosen_fail_rtp_present += 1
                        else:
                            rejected_fail_total += 1
                            if obj.get("regression_test_patch"):
                                rejected_fail_rtp_present += 1
                if br_lbl == "chosen" or pool != "auditor_reason_and_patch_contrast":
                    for p in obj.get("patches") or []:
                        s = str(p.get("search") or "")
                        if s not in u_txt:
                            missing_search_hits.append(f"{split_name}:{r['id']}:{br_lbl}")

    # 3. Policy leak check against SAKAE_LOCK_2026_12_10.json on all chosen outputs
    policy_rules = sft_mod.load_policy_leak_rules(LOCK_PATH)
    policy_leaks: list[str] = []
    for split_name, rows in (("train", divpo_train), ("valid", divpo_valid)):
        for r in rows:
            for txt in sft_mod.extract_assistant_texts({"messages": r["chosen"]}):
                leaks = sft_mod.find_policy_leaks(txt, policy_rules)
                if leaks:
                    policy_leaks.append(f"{split_name}:{r['id']}:{leaks[:2]}")

    # 4. 5-gram Jaccard disjointness (valid -> train)
    jacc = compute_divpo_jaccard(divpo_train, divpo_valid)

    # 5. Fail-closed checks
    if auditor_contract_errors:
        raise RuntimeError(f"AUDITOR_CONTRACT_ERRORS ({len(auditor_contract_errors)}): {auditor_contract_errors[:10]}")
    if meta_hits:
        raise RuntimeError(f"META_CONFESSIONAL_HITS ({len(meta_hits)}): {meta_hits[:10]}")
    if giveaway_hits:
        raise RuntimeError(f"GIVEAWAY_COMMENT_HITS ({len(giveaway_hits)}): {giveaway_hits[:10]}")
    if missing_search_hits:
        raise RuntimeError(f"MISSING_PATCH_SEARCH_HITS ({len(missing_search_hits)}): {missing_search_hits[:10]}")
    if severity_non_blocker_hits:
        raise RuntimeError(f"SEVERITY_SHORTCUT_HITS ({len(severity_non_blocker_hits)}): {severity_non_blocker_hits[:10]}")
    if policy_leaks:
        raise RuntimeError(f"POLICY_LEAKS ({len(policy_leaks)}): {policy_leaks[:10]}")
    if jacc["valid_rows_ge_070_count"] != 0 or jacc["exact_1_0_jaccard_count"] != 0:
        raise RuntimeError(f"JACCARD_DISJOINTNESS_FAILED: {json.dumps(jacc, indent=2)}")
    if chosen_fail_total > 0 and chosen_fail_rtp_present != chosen_fail_total:
        raise RuntimeError(f"CHOSEN_FAIL_RTP_INCOMPLETE: {chosen_fail_rtp_present}/{chosen_fail_total}")
    if rejected_fail_total > 0 and rejected_fail_rtp_present != rejected_fail_total:
        raise RuntimeError(f"REJECTED_FAIL_RTP_SHORTCUT: {rejected_fail_rtp_present}/{rejected_fail_total}")

    # 6. Write outputs
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    train_path = OUT_DIR / "divpo_train.jsonl"
    valid_path = OUT_DIR / "divpo_valid.jsonl"
    with train_path.open("w", encoding="utf-8") as fh:
        for r in divpo_train:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    with valid_path.open("w", encoding="utf-8") as fh:
        for r in divpo_valid:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")

    train_sha = _sha256_file(train_path)
    valid_sha = _sha256_file(valid_path)

    train_pools = dict(sorted(Counter(r["pool"] for r in divpo_train).items()))
    valid_pools = dict(sorted(Counter(r["pool"] for r in divpo_valid).items()))

    manifest = {
        "schema": "sakae-small-release-manifest-v1",
        "release": "sakae_clean_v5b_divpo",
        "status": "PASS",
        "target_model": "Qwen/Qwen3.5-9B",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "sakae_lock_path": "SAKAE_LOCK_2026_12_10.json",
        "sakae_lock_sha256": policy_rules["sakae_lock_sha256"],
        "counts": {
            "divpo_train": len(divpo_train),
            "divpo_valid": len(divpo_valid),
        },
        "sha256": {
            "divpo_train.jsonl": train_sha,
            "divpo_valid.jsonl": valid_sha,
        },
        "divpo_train_pool_counts": train_pools,
        "divpo_valid_pool_counts": valid_pools,
    }
    sft_mod.atomic_write_json(OUT_DIR / "RELEASE_MANIFEST.json", manifest)

    receipt = {
        "schema": "sakae-clean-v5b-divpo-audit-receipt-v1",
        "status": "PASSED",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "sakae_lock_sha256": policy_rules["sakae_lock_sha256"],
        "train_pairs": len(divpo_train),
        "valid_pairs": len(divpo_valid),
        "train_sha256": train_sha,
        "valid_sha256": valid_sha,
        "train_pools": train_pools,
        "valid_pools": valid_pools,
        "jaccard_valid_to_train": jacc,
        "svelte5_compiler_zero_warnings": svelte_compile,
        "auditor_contract_errors": 0,
        "meta_confessional_hits": 0,
        "giveaway_comment_hits": 0,
        "missing_patch_search_hits": 0,
        "severity_shortcut_hits": 0,
        "chosen_fail_rtp_rate": round(chosen_fail_rtp_present / max(1, chosen_fail_total), 4),
        "rejected_fail_rtp_rate": round(rejected_fail_rtp_present / max(1, rejected_fail_total), 4),
        "policy_leaks": 0,
    }
    sft_mod.atomic_write_json(OUT_DIR / "V5B_AUDIT_RECEIPT.json", receipt)
    print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
