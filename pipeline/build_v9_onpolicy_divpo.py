#!/usr/bin/env python3
"""v9 On-Policy DivPO Assembler — Pairs v9 sft_anchor Real Failures + 1:1 Auditor Balance.

Prioritizes ALL real on-policy failures harvested directly from `mlx6_sft_anchor_v9`
(`onpolicy_svelte5_harvest_v9.jsonl` at temp=0.3 & 1.0, 75% empty-sys think), complemented
by Round-2 think-focused failures, with 1:1 `auditor_bug_fail_calibration` (125) vs
`auditor_clean_pass_and_escalation` (115), 64 VLM (>= 8.0%), and 14 docker (capped).
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PIPELINE_DIR.parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import build_sakae_clean_v8 as bv8  # noqa: E402
import sakae_clean_v7_divpo as d7  # noqa: E402
import sakae_clean_v8_greenfield as gf8  # noqa: E402
import sakae_clean_v8_zed_acp_fixes as zed8  # noqa: E402


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _user_key(row: dict[str, Any]) -> str:
    ch = row.get("chosen") or []
    for m in ch:
        if m.get("role") == "user":
            return json.dumps(m.get("content", ""), sort_keys=True)
    return ""


def main() -> None:
    rng = random.Random(20261231)
    data_dir = PROJECT_ROOT / "data" / "sakae_clean_v8"
    sys_prompt = bv8._extract_canonical_auditor_prompt()

    v9_h = [json.loads(l) for l in (data_dir / "onpolicy_svelte5_harvest_v9.jsonl").read_text().splitlines() if l.strip()]
    r2_h = [json.loads(l) for l in (data_dir / "onpolicy_svelte5_harvest_r2.jsonl").read_text().splitlines() if l.strip()]
    r1_h = [json.loads(l) for l in (data_dir / "onpolicy_svelte5_harvest.jsonl").read_text().splitlines() if l.strip()]
    for r in v9_h + r2_h + r1_h:
        r["pool"] = "svelte5_think_t1_compiler_verified"
        r["source_pool"] = "svelte5_think_t1_compiler_verified"

    orig_valid = [json.loads(l) for l in (data_dir / "divpo_valid.jsonl").read_text().splitlines() if l.strip()]
    valid_ukeys = {_user_key(r) for r in orig_valid}

    # Prioritize ALL v9 on-policy failures first, then R2, then R1 (strictly disjoint from valid!)
    onpol_train: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for bucket in (v9_h, r2_h, r1_h):
        items = [r for r in bucket if _user_key(r) not in valid_ukeys]
        rng.shuffle(items)
        for r in items:
            if r["id"] in seen_ids:
                continue
            seen_ids.add(r["id"])
            onpol_train.append(r)
            if len(onpol_train) >= 256:
                break
        if len(onpol_train) >= 256:
            break

    zed_by_pool, _ = zed8.generate_zed_acp_divpo_pairs(is_valid=False)
    s5_synth = zed_by_pool.get("svelte5_think_t1_compiler_verified", [])[:24]
    s5_train = onpol_train + s5_synth
    onpol_ratio = len(onpol_train) / max(1, len(s5_train))
    assert onpol_ratio >= 0.80, f"onpol_ratio={onpol_ratio:.3f} < 0.80"

    v5_train = d7._load_v5_jsonl("divpo_train.jsonl")
    bug_tr = d7.build_v7_auditor_bug_fail_pairs(sys_prompt, is_valid=False)[:125]
    pe_tr_base, _ = d7.build_v7_clean_pass_and_escalation_pairs(sys_prompt, is_valid=False)
    pe_tr = (pe_tr_base + zed_by_pool.get("auditor_clean_pass_and_escalation", []))[:115]
    con_tr = [r for r in v5_train if r.get("pool") == "auditor_reason_and_patch_contrast"][:48]
    v5_truth_tr = [r for r in v5_train if r.get("pool") == "truth_thinking_discipline"]
    tr_tr = gf8.build_v8_truth_thinking_discipline(v5_truth_tr, is_valid=False)[:62]
    st_tr = gf8.build_v8_stack_and_tool_hard_contrast(is_valid=False)[:60]
    vlm_tr = d7.build_v7_vlm_multimodal_audit_pairs(is_valid=False)[:64]

    cur_train = [json.loads(l) for l in (data_dir / "divpo_train.jsonl").read_text().splitlines() if l.strip()]
    dock_tr = [r for r in cur_train if r.get("pool") == "docker_v2_compose_security"][:14]

    new_train = s5_train + bug_tr + pe_tr + con_tr + tr_tr + st_tr + vlm_tr + dock_tr
    assert len(new_train) <= 798, f"Total {len(new_train)} > 798"
    assert len(s5_train) / len(new_train) >= 0.35
    assert len(vlm_tr) / len(new_train) >= 0.08
    rng.shuffle(new_train)

    train_out = data_dir / "divpo_train.jsonl"
    train_out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in new_train) + "\n", encoding="utf-8")

    man_path = data_dir / "RELEASE_MANIFEST.json"
    man = json.loads(man_path.read_text())
    man["counts"]["divpo_train"] = len(new_train)
    man["divpo_train_pool_counts"] = dict(sorted(Counter(r["pool"] for r in new_train).items()))
    man["divpo_train_domain_counts"] = dict(sorted(Counter(r.get("domain", "core_stack") for r in new_train).items()))
    sha_tr = sha256_file(train_out)
    if "sha256" in man:
        man["sha256"]["divpo_train.jsonl"] = sha_tr
    if "files" in man and "divpo_train.jsonl" in man["files"]:
        man["files"]["divpo_train.jsonl"]["sha256"] = sha_tr
        man["files"]["divpo_train.jsonl"]["rows"] = len(new_train)
    man["v9_onpolicy_divpo"] = {
        "v9_sft_onpolicy_count": sum(1 for r in onpol_train if r["id"].startswith("v9_onpol")),
        "r2_onpolicy_count": sum(1 for r in onpol_train if r["id"].startswith("v82_onpol")),
        "r1_onpolicy_count": sum(1 for r in onpol_train if r["id"].startswith("v81_onpol")),
        "train_onpolicy_total": len(onpol_train),
        "train_synthetic_count": len(s5_synth),
        "train_onpolicy_ratio": round(onpol_ratio, 4),
        "train_svelte5_share": round(len(s5_train) / len(new_train), 4),
        "train_vlm_share": round(len(vlm_tr) / len(new_train), 4),
        "mode_breakdown_s5": dict(Counter(r.get("mode", "unknown") for r in s5_train)),
    }
    man_path.write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8")

    print("=== V9 ON-POLICY DIVPO BUILT ===")
    print(json.dumps({
        "divpo_train_rows": len(new_train),
        "divpo_train_sha256": sha_tr,
        "pool_counts": man["divpo_train_pool_counts"],
        "v9_onpolicy_divpo": man["v9_onpolicy_divpo"],
    }, indent=2))


if __name__ == "__main__":
    main()
