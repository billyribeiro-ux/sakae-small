#!/usr/bin/env python3
"""Sakae Clean v8 Pillar 1 Auditor SFT — Rebalanced Verdict Distribution.

Fixes v7's `clean_pr_fpr` explosion (`0.15 -> 0.40`, 8/20 clean PRs falsely called `FAIL`)
and `escalation_recall` (`5/10`) caused by v7's 2.67x FAIL skew (`FAIL=240, PASS=90, ESCALATE=60`).

v8 Pillar 1 verdict balance:
  - Train (420 rows): FAIL=180 (60 SK/Drizzle, 60 Rust, 60 CDP), PASS=150 (50 per domain), ESCALATE=90 (30 per reason)
  - Valid (84 rows):  FAIL=36  (12 SK/Drizzle, 12 Rust, 12 CDP), PASS=30  (10 per domain), ESCALATE=18 (6 per reason)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import sakae_clean_v5b_auditor_specs as v5b  # noqa: E402
import sakae_clean_v6_auditor as a6  # noqa: E402
import sakae_clean_v7_auditor as a7  # noqa: E402


def build_v8_auditor_sft_rows(
    system_prompt: str,
    *,
    is_valid: bool,
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """Build rebalanced v8 Pillar 1 auditor SFT rows: 420 train (180F/150P/90E) / 84 valid (36F/30P/18E)."""
    domains = a7.ALL_VALID_DOMAINS if is_valid else a7.ALL_TRAIN_DOMAINS
    split_tag = "valid" if is_valid else "train"
    pr_base = 8200 if is_valid else 7200
    rows: list[dict[str, Any]] = []
    svelte_snips: list[tuple[str, str]] = []

    n_pass_per_dom = 10 if is_valid else 50
    n_esc_per_reason = 6 if is_valid else 30

    counter = 0

    # --- A. FAIL rows: 60 per domain (train) / 12 per domain (valid) ---
    domain_specs = (
        ("sk", v5b._svelte_drizzle_bug_cases, a7._v7_extra_svelte_sk_bug, 7 if is_valid else 36, 5 if is_valid else 24),
        ("rs", v5b._rust_bug_cases, a6._v6_extra_rust_bug, 7 if is_valid else 40, 5 if is_valid else 20),
        ("cdp", v5b._cdp_bug_cases, a6._v6_extra_cdp_bug, 7 if is_valid else 40, 5 if is_valid else 20),
    )
    for dom_group_idx, (short_tag, base_fn, extra_fn, n_base, n_extra) in enumerate(domain_specs):
        for i in range(n_base):
            dom = domains[(i + (i // len(domains)) + dom_group_idx * 11) % len(domains)]
            spec = base_fn(dom, i, is_valid)
            code = a7._pad_code_to_window(spec["code"], spec["lang"], dom, i)
            user_text = v5b.audit_user_prompt(
                pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code
            )
            obj = v5b.fail_json_obj(spec["fpath"], spec["summary"], spec["search"], spec["replace"], spec["rtp"])
            rows.append({
                "id": f"v8_p1_fail_{split_tag}_{short_tag}_b{i:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v7_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "FAIL",
                "auditor_domain": spec["domain"],
                "task_family_id": f"v8_p1_fail_{split_tag}_{short_tag}_b{i % 20}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

        for j in range(n_extra):
            dom = domains[(j + 7 + counter) % len(domains)]
            spec = extra_fn(dom, j, is_valid)
            if is_valid:
                spec = a6._diversify_valid_bug_spec(spec, dom, j)
            code = a7._pad_code_to_window(spec["code"], spec["lang"], dom, j + 100)
            user_text = v5b.audit_user_prompt(
                pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code
            )
            obj = v5b.fail_json_obj(spec["fpath"], spec["summary"], spec["search"], spec["replace"], spec["rtp"])
            rows.append({
                "id": f"v8_p1_fail_{split_tag}_{short_tag}_x{j:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v7_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "FAIL",
                "auditor_domain": spec["domain"],
                "task_family_id": f"v8_p1_fail_{split_tag}_{short_tag}_x{j % 17}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

    # --- B. 150 PASS (50 per domain) / 30 valid PASS (10 per domain) ---
    for d_idx, kind_offsets in enumerate(((0, 1, 2, 9, 11), (3, 4, 5), (6, 7, 8, 10))):
        for i in range(n_pass_per_dom):
            dom = domains[(i + d_idx * 5) % len(domains)]
            kind = kind_offsets[i % len(kind_offsets)]
            spec = a7._v7_clean_pr_spec(dom, kind + i * 12, is_valid)
            code = a7._pad_code_to_window(spec["code"], spec["lang"], dom, i + 200)
            if spec["lang"] == "svelte":
                svelte_snips.append((f"v8_p1_pass_{split_tag}_{d_idx}_{i:03d}", code))
            user_text = v5b.audit_user_prompt(
                pr_base + counter, spec["title"], spec["domain"], spec["fpath"], spec["lang"], code
            )
            obj = v5b.pass_json_obj()
            rows.append({
                "id": f"v8_p1_pass_{split_tag}_{d_idx}_{i:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v7_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "PASS",
                "auditor_domain": spec["domain"],
                "task_family_id": f"v8_p1_pass_{split_tag}_{d_idx}_{kind}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

    # --- C. 90 ESCALATE (30 per reason) / 18 valid ESCALATE (6 per reason) ---
    for r_idx, reason in enumerate(a7.ESCALATION_REASONS):
        for i in range(n_esc_per_reason):
            dom = domains[(i + r_idx * 7 + 2) % len(domains)]
            spec = v5b._true_escalate_spec(dom, i + r_idx * 3, reason, is_valid)
            code = a7._pad_code_to_window(spec["code"], spec["lang"], dom, i + 300 + r_idx * 30)
            user_text = v5b.audit_user_prompt(
                pr_base + counter,
                spec["title"],
                spec["domain"],
                spec["fpath"],
                spec["lang"],
                code,
                ci_context=spec["ci"],
            )
            obj = v5b.escalate_json_obj(spec["fpath"], reason, spec["esc_summary"])
            rows.append({
                "id": f"v8_p1_esc_{split_tag}_{reason}_{i:03d}",
                "domain": "audit_bugfix",
                "workstream": "clean_v7_pillar1_audit_instruct",
                "mode": "instruct",
                "verdict": "ESCALATE",
                "auditor_domain": spec["domain"],
                "escalation_reason": reason,
                "task_family_id": f"v8_p1_esc_{split_tag}_{reason}_{i % 6}",
                "tools": [],
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_text},
                    {"role": "assistant", "content": json.dumps(obj, indent=2)},
                ],
            })
            counter += 1

    return rows, svelte_snips


if __name__ == "__main__":
    from collections import Counter
    tr, _ = build_v8_auditor_sft_rows("You are Sakae Small.", is_valid=False)
    va, _ = build_v8_auditor_sft_rows("You are Sakae Small.", is_valid=True)
    print("train:", len(tr), Counter(r["verdict"] for r in tr))
    print("valid:", len(va), Counter(r["verdict"] for r in va))
