#!/usr/bin/env python3
"""Round-2 (v8.2) Rebalanced On-Policy DivPO Assembler.

Combines Round-1 (`onpolicy_svelte5_harvest.jsonl`) + Round-2 `think`-focused
(`onpolicy_svelte5_harvest_r2.jsonl`) real compiler-failed rollouts with a restored
1:1 `auditor_clean_pass_and_escalation` (115) vs `auditor_bug_fail_calibration` (125)
balance to eliminate the v8.1 `clean_pr_fpr` regression (0.40 -> <=0.15) while
lifting `svelte5_3seed` `think_t1` to >=10/12 and `sab70` `blocker_tpr` to >=0.45.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import build_sakae_clean_v8 as bv8  # noqa: E402
import sakae_clean_v7_divpo as d7  # noqa: E402
import sakae_clean_v8_greenfield as gf8  # noqa: E402
import sakae_clean_v8_zed_acp_fixes as zed8  # noqa: E402


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="/Users/billyribeiro/sakae-small/data/sakae_clean_v8")
    ap.add_argument("--seed", type=int, default=20261299)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    data_dir = Path(args.data_dir)
    sys_prompt = bv8._extract_canonical_auditor_prompt()

    # 1. Load Round-1 and Round-2 on-policy Svelte 5 harvests (ensure source_pool matches)
    r1 = [json.loads(l) for l in (data_dir / "onpolicy_svelte5_harvest.jsonl").read_text().splitlines() if l.strip()]
    r2 = [json.loads(l) for l in (data_dir / "onpolicy_svelte5_harvest_r2.jsonl").read_text().splitlines() if l.strip()]
    for r in r1 + r2:
        r["pool"] = "svelte5_think_t1_compiler_verified"
        r["source_pool"] = "svelte5_think_t1_compiler_verified"

    # Keep held-out 20 valid pairs disjoint from train by prompt_id / user prompt
    orig_valid = [json.loads(l) for l in (data_dir / "divpo_valid.jsonl").read_text().splitlines() if l.strip()]
    valid_user_prompts = {
        json.dumps(r["chosen"][1]["content"], sort_keys=True)
        for r in orig_valid
        if isinstance(r.get("chosen"), list) and len(r["chosen"]) >= 2
    }

    # Filter out any prompt already in divpo_valid to guarantee comparison_overlap == 0
    r2_clean = [r for r in r2 if json.dumps(r["chosen"][1]["content"], sort_keys=True) not in valid_user_prompts]
    r1_clean = [r for r in r1 if json.dumps(r["chosen"][1]["content"], sort_keys=True) not in valid_user_prompts]
    rng.shuffle(r2_clean)
    rng.shuffle(r1_clean)

    # Prioritize ALL Round-2 think-focused failures first, then Round-1 failures up to 240 on-policy pairs
    seen_ids: set[str] = set()
    onpol_train: list[dict[str, Any]] = []
    for r in r2_clean + r1_clean:
        if r["id"] in seen_ids:
            continue
        seen_ids.add(r["id"])
        onpol_train.append(r)
        if len(onpol_train) >= 265:
            break

    # Add up to 40 best short unhinted anti-rune-import & Zed ACP synthetic Svelte 5 pairs (<= 15% synthetic)
    zed_by_pool, _ = zed8.generate_zed_acp_divpo_pairs(is_valid=False)
    zed_s5 = zed_by_pool.get("svelte5_think_t1_compiler_verified", [])
    s5_synth = zed_s5[:40]
    s5_train = onpol_train + s5_synth
    onpol_ratio = len(onpol_train) / max(1, len(s5_train))
    assert onpol_ratio >= 0.70, f"onpol_ratio={onpol_ratio:.3f} < 0.70"

    # 2. Rebuild FULL non-Svelte-5 pools cleanly with 1:1 clean_pass vs bug_fail balance
    v5_train = d7._load_v5_jsonl("divpo_train.jsonl")
    bug_tr = d7.build_v7_auditor_bug_fail_pairs(sys_prompt, is_valid=False)[:125]
    pe_tr_base, _ = d7.build_v7_clean_pass_and_escalation_pairs(sys_prompt, is_valid=False)
    zed_pe = zed_by_pool.get("auditor_clean_pass_and_escalation", [])
    pe_tr = (pe_tr_base + zed_pe)[:115]  # 1:1 balance with bug_fail (115 vs 125)!

    con_tr = [r for r in v5_train if r.get("pool") == "auditor_reason_and_patch_contrast"][:48]
    v5_truth_tr = [r for r in v5_train if r.get("pool") == "truth_thinking_discipline"]
    tr_tr = gf8.build_v8_truth_thinking_discipline(v5_truth_tr, is_valid=False)[:62]
    st_tr = gf8.build_v8_stack_and_tool_hard_contrast(is_valid=False)[:60]
    vlm_tr = d7.build_v7_vlm_multimodal_audit_pairs(is_valid=False)[:64]

    # Pull 14 docker pairs from current divpo_train.jsonl
    cur_train = [json.loads(l) for l in (data_dir / "divpo_train.jsonl").read_text().splitlines() if l.strip()]
    dock_tr = [r for r in cur_train if r.get("pool") == "docker_v2_compose_security"][:14]

    new_train = s5_train + bug_tr + pe_tr + con_tr + tr_tr + st_tr + vlm_tr + dock_tr
    # Keep total <= 795 so VLM (64) >= 8.05% and Svelte 5 (280) >= 35.2%
    assert len(new_train) <= 798, f"Total {len(new_train)} > 798 (would violate VLM >= 8.0%)"
    assert len(s5_train) / len(new_train) >= 0.35, f"Svelte 5 share {len(s5_train)/len(new_train):.3f} < 0.35"
    assert len(vlm_tr) / len(new_train) >= 0.08, f"VLM share {len(vlm_tr)/len(new_train):.3f} < 0.08"

    rng.shuffle(new_train)

    train_out = data_dir / "divpo_train.jsonl"
    train_out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in new_train) + "\n", encoding="utf-8")

    # Update RELEASE_MANIFEST.json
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
    man["v82_onpolicy_svelte5"] = {
        "r2_think_focused_count": sum(1 for r in onpol_train if r["id"].startswith("v82_onpol")),
        "r1_onpolicy_count": sum(1 for r in onpol_train if r["id"].startswith("v81_onpol")),
        "train_onpolicy_total": len(onpol_train),
        "train_synthetic_count": len(s5_synth),
        "train_onpolicy_ratio": round(onpol_ratio, 4),
        "train_svelte5_share": round(len(s5_train) / len(new_train), 4),
        "train_vlm_share": round(len(vlm_tr) / len(new_train), 4),
        "mode_breakdown_s5": dict(Counter(r.get("mode", "unknown") for r in s5_train)),
    }
    man_path.write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8")

    print("=== V8.2 REBALANCED ON-POLICY DIVPO BUILT ===")
    print(json.dumps({
        "divpo_train_rows": len(new_train),
        "divpo_train_sha256": sha_tr,
        "pool_counts": man["divpo_train_pool_counts"],
        "v82_onpolicy_svelte5": man["v82_onpolicy_svelte5"],
    }, indent=2))


if __name__ == "__main__":
    main()
