#!/usr/bin/env python3
"""Sakae Clean v8 DivPO Dataset Assembler — All 8 Enforced Pools De-Shortcutted & Hardened.

Upgrades over v7:
  - `svelte5_think_t1_compiler_verified`: 128 train / 48 valid short-focused (~179 tok) pairs
    covering all 8 Svelte 5 failure modes (`fm1..fm8`, incl. `const $state` mutation & `$props({...})`).
  - `stack_and_tool_hard_contrast`: 80 train / 40 valid (adds `v8_anti_hallucinated_npm_deps`
    and `v8_anti_stub_main_and_slot`).
  - `truth_thinking_discipline`: 96 train / 36 valid (adds 16/6 `v8_no_unread_pass_not_found` pairs
    fixing v7's `truth5` regression).
  - Keeps v7's 100%-accuracy `vlm_multimodal_audit` (64/28), balanced `auditor_bug_fail_calibration`
    (135/45), `auditor_clean_pass_and_escalation` (110/40), `auditor_reason_and_patch_contrast` (64/32),
    and `docker_v2_compose_security` (40/26).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import sakae_clean_v7_divpo as d7  # noqa: E402
import sakae_clean_v8_greenfield as gf8  # noqa: E402
import sakae_clean_v8_svelte5 as s5v8  # noqa: E402
import sakae_clean_v8_zed_acp_fixes as zed8  # noqa: E402


def _extract_svelte_block(md: str) -> str:
    s = md.strip()
    if s.startswith("```svelte"):
        s = s[len("```svelte"):].strip()
    if s.endswith("```"):
        s = s[:-3].strip()
    return s


def build_v8_divpo_dataset(
    system_prompt: str,
    *,
    docker_divpo_train: list[dict[str, Any]],
    docker_divpo_valid: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[tuple[str, str]]]:
    """Assemble all 8 enforced v8 DivPO pools (717 train / 295 valid)."""
    v5_train = d7._load_v5_jsonl("divpo_train.jsonl")
    v5_valid = d7._load_v5_jsonl("divpo_valid.jsonl")

    # 1-3. Balanced auditor DivPO pools from v7
    bug_tr = d7.build_v7_auditor_bug_fail_pairs(system_prompt, is_valid=False)
    bug_va = d7.build_v7_auditor_bug_fail_pairs(system_prompt, is_valid=True)

    pe_tr, pe_tr_snips = d7.build_v7_clean_pass_and_escalation_pairs(system_prompt, is_valid=False)
    pe_va, pe_va_snips = d7.build_v7_clean_pass_and_escalation_pairs(system_prompt, is_valid=True)

    con_tr = [r for r in v5_train if r.get("pool") == "auditor_reason_and_patch_contrast"][:48]
    con_va = [r for r in v5_valid if r.get("pool") == "auditor_reason_and_patch_contrast"][:26]
    for is_va, src_bugs, dst_con, n_pairs in (
        (False, bug_tr, con_tr, 16),
        (True, bug_va, con_va, 6),
    ):
        split_tag = "valid" if is_va else "train"
        added = 0
        for br in src_bugs:
            if added >= n_pairs:
                break
            ch_str = br["chosen"][-1]["content"]
            try:
                ch_obj = json.loads(ch_str)
            except Exception:
                continue
            if ch_obj.get("verdict") != "FAIL" or not ch_obj.get("regression_test_patch"):
                continue
            rej_obj = dict(ch_obj)
            if added % 2 == 0:
                rej_obj["verdict"] = "fail"
                defect_tag = "lowercase_verdict"
            else:
                rej_obj["regression_test_patch"] = None
                defect_tag = "missing_rtp"
            dst_con.append({
                "id": f"v8_div_json_defect_{split_tag}_{defect_tag}_{added:02d}",
                "pool": "auditor_reason_and_patch_contrast",
                "source_pool": "auditor_reason_and_patch_contrast",
                "json_defect_contrast": defect_tag,
                "domain": "audit_bugfix",
                "mode": "instruct",
                "chosen": br["chosen"],
                "rejected": [
                    br["chosen"][0],
                    br["chosen"][1],
                    {"role": "assistant", "content": json.dumps(rej_obj, indent=2)},
                ],
            })
            added += 1

    # 4. Short-focused Svelte 5 DivPO (128 train / 48 valid, all 8 failure modes)
    s5_tr = s5v8.build_v8_svelte5_divpo_pairs(is_valid=False)
    s5_va = s5v8.build_v8_svelte5_divpo_pairs(is_valid=True)
    s5_snips = [(r["id"], _extract_svelte_block(r["chosen"][-1]["content"])) for r in s5_tr + s5_va]

    # 5. Truth thinking discipline (96 train / 36 valid, incl. 16/6 NotFound anti-hallucination pairs)
    v5_truth_tr = [r for r in v5_train if r.get("pool") == "truth_thinking_discipline"]
    v5_truth_va = [r for r in v5_valid if r.get("pool") == "truth_thinking_discipline"]
    tr_tr = gf8.build_v8_truth_thinking_discipline(v5_truth_tr, is_valid=False)
    tr_va = gf8.build_v8_truth_thinking_discipline(v5_truth_va, is_valid=True)

    # 6. VLM multimodal audit (64 train / 28 valid, 100% accuracy in v7)
    vlm_tr = d7.build_v7_vlm_multimodal_audit_pairs(is_valid=False)
    vlm_va = d7.build_v7_vlm_multimodal_audit_pairs(is_valid=True)

    # 7. Stack & tool hard contrast (80 train / 40 valid, incl. anti-hallucinated-npm-deps & anti-stub-main/slot)
    st_tr = gf8.build_v8_stack_and_tool_hard_contrast(is_valid=False)
    st_va = gf8.build_v8_stack_and_tool_hard_contrast(is_valid=True)

    # 8. Docker v2 compose security (capped at 16 legacy + 12 distroless = 28 train / 26+6=32 valid
    #    so docker_v2_compose_security doesn't saturate to +1.58 margin while Svelte 5 learns)
    dock_tr = [dict(r, domain="shipping_containers") for r in docker_divpo_train[:16]]
    dock_va = [dict(r, domain="shipping_containers") for r in docker_divpo_valid[:26]]

    # 9. Targeted Zed ACP v7 live-log remediation DivPO pairs (length-balanced, 0 shortcuts)
    zed_div_tr, zed_tr_snips = zed8.generate_zed_acp_divpo_pairs(is_valid=False)
    zed_div_va, zed_va_snips = zed8.generate_zed_acp_divpo_pairs(is_valid=True)
    s5_tr = s5_tr + zed_div_tr["svelte5_think_t1_compiler_verified"]
    s5_va = s5_va + zed_div_va["svelte5_think_t1_compiler_verified"]

    # Convert ~33% of svelte5_think_t1_compiler_verified pairs to mode="instruct" (enable_thinking=False)
    # so DivPO also suppresses base 2024 `import { $state }` / `let $... = $state` in no-think mode!
    def _strip_reasoning(msgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for m in msgs:
            mc = dict(m)
            mc.pop("reasoning_content", None)
            out.append(mc)
        return out

    for seq in (s5_tr, s5_va):
        for idx, row in enumerate(seq):
            if idx % 3 == 0 and "fm8_props_with_args" not in str(row.get("id", "")):
                row["mode"] = "instruct"
                row["chosen"] = _strip_reasoning(row["chosen"])
                row["rejected"] = _strip_reasoning(row["rejected"])

    # 10. Targeted no-rune-import contrast pairs (36 train / 12 valid, 2/3 instruct no-think)
    nri_tr, nri_tr_snips = zed8.generate_no_rune_import_divpo_pairs(is_valid=False)
    nri_va, nri_va_snips = zed8.generate_no_rune_import_divpo_pairs(is_valid=True)
    s5_tr = s5_tr + nri_tr
    s5_va = s5_va + nri_va

    tr_tr = tr_tr + zed_div_tr["truth_thinking_discipline"]
    tr_va = tr_va + zed_div_va["truth_thinking_discipline"]
    st_tr = st_tr + zed_div_tr["stack_and_tool_hard_contrast"]
    st_va = st_va + zed_div_va["stack_and_tool_hard_contrast"]
    dock_tr = dock_tr + zed_div_tr["docker_v2_compose_security"]
    dock_va = dock_va + zed_div_va["docker_v2_compose_security"]
    pe_tr = pe_tr + zed_div_tr["auditor_clean_pass_and_escalation"]
    pe_va = pe_va + zed_div_va["auditor_clean_pass_and_escalation"]

    divpo_train = bug_tr + pe_tr + con_tr + s5_tr + tr_tr + vlm_tr + st_tr + dock_tr
    divpo_valid = bug_va + pe_va + con_va + s5_va + tr_va + vlm_va + st_va + dock_va
    all_snips = pe_tr_snips + pe_va_snips + s5_snips + zed_tr_snips + zed_va_snips + nri_tr_snips + nri_va_snips
    return divpo_train, divpo_valid, all_snips
