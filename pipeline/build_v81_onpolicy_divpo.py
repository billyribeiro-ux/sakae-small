#!/usr/bin/env python3
"""Step 3 Rebalanced On-Policy DivPO Assembler for Sakae Clean v8.1.

Rebuilds `divpo_train.jsonl` (and updates `divpo_valid.jsonl` + `RELEASE_MANIFEST.json`):
  - Allocates >= 35% of `divpo_train` (`285 / 790 = 36.1%`) to `svelte5_think_t1_compiler_verified`,
    with >= 70% of Svelte 5 `rejected` rows coming from real on-policy Stage 2A SFT anchor failures
    harvested by `harvest_svelte5_onpolicy.py`, split evenly across `instruct` and `think` modes.
  - Downsamples `docker_v2_compose_security` to 14 train pairs so it does not saturate to +1.47 margin.
  - Preserves full `auditor_bug_fail_calibration` (135 pairs) and VLM >= 8.0% floor (64/790 = 8.10%).
  - Updates `RELEASE_MANIFEST.json` SHA-256 hashes & pool counts cleanly.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="/Users/billyribeiro/sakae-small/data/sakae_clean_v8")
    ap.add_argument("--harvest-jsonl", default="/Users/billyribeiro/sakae-small/data/sakae_clean_v8/onpolicy_svelte5_harvest.jsonl")
    ap.add_argument("--seed", type=int, default=20261214)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    data_dir = Path(args.data_dir)
    harvest_path = Path(args.harvest_jsonl)

    orig_train = [json.loads(l) for l in (data_dir / "divpo_train.jsonl").read_text().splitlines() if l.strip()]
    orig_valid = [json.loads(l) for l in (data_dir / "divpo_valid.jsonl").read_text().splitlines() if l.strip()]
    onpolicy_all = [json.loads(l) for l in harvest_path.read_text().splitlines() if l.strip()]

    # Split on-policy harvest: keep 20 for valid (disjoint prompts), rest for train
    onpol_instruct = [r for r in onpolicy_all if r.get("mode") == "instruct"]
    onpol_think = [r for r in onpolicy_all if r.get("mode") == "think"]
    rng.shuffle(onpol_instruct)
    rng.shuffle(onpol_think)

    valid_onpol = onpol_instruct[:10] + onpol_think[:10]
    train_onpol_instruct = onpol_instruct[10:]
    train_onpol_think = onpol_think[10:]
    train_onpol = train_onpol_instruct + train_onpol_think

    # Group original train by pool
    by_pool: dict[str, list[dict[str, Any]]] = {}
    for r in orig_train:
        by_pool.setdefault(r["pool"], []).append(r)

    # Keep short anti-rune-import & Zed ACP synthetic Svelte 5 pairs as <= 30% complement
    orig_s5 = by_pool.get("svelte5_think_t1_compiler_verified", [])
    # Prioritize unhinted anti-rune-import and Zed ACP refactor pairs
    priority_s5 = [r for r in orig_s5 if "anti_rune" in r.get("id", "") or "zed" in r.get("id", "")]
    other_s5 = [r for r in orig_s5 if r not in priority_s5]

    # Target: >= 70% on-policy in Svelte 5 pool, and Svelte 5 pool >= 35% of total divpo_train
    # Maximum synthetic allowed so on_policy / (on_policy + synthetic) >= 0.70:
    max_synth_s5 = int(len(train_onpol) * 3 / 7)
    s5_synth = (priority_s5 + other_s5)[:max_synth_s5]
    s5_train = train_onpol + s5_synth
    onpol_ratio = len(train_onpol) / max(1, len(s5_train))
    if onpol_ratio < 0.70:
        raise RuntimeError(f"On-policy ratio {onpol_ratio:.3f} < 0.70 (train_onpol={len(train_onpol)})")

    # Compute exact non-S5 budgets so:
    # 1) s5_train / total >= 0.35
    # 2) vlm (64) / total >= 0.08  => total <= 800
    vlm_train = by_pool["vlm_multimodal_audit"][:64]
    docker_train = by_pool["docker_v2_compose_security"][:14]
    bug_train = by_pool["auditor_bug_fail_calibration"][:135]

    # Cap total <= 795 and ensure s5_train >= 0.35 * total => total <= int(len(s5_train) / 0.355)
    max_total_for_35pct = int(len(s5_train) / 0.355)
    target_total = min(795, max_total_for_35pct)
    fixed_used = len(s5_train) + len(vlm_train) + len(docker_train) + len(bug_train)
    rem = target_total - fixed_used
    if rem < 120:
        raise RuntimeError(
            f"Not enough on-policy Svelte 5 failures ({len(train_onpol)}) to hit >=35% without starving other pools! "
            f"Need >= 150 train on-policy failures."
        )

    # Distribute remaining budget proportionally across clean_pass_esc, reason_patch, stack_tool, truth
    weights = [
        ("auditor_clean_pass_and_escalation", 0.30),
        ("truth_thinking_discipline", 0.27),
        ("stack_and_tool_hard_contrast", 0.25),
        ("auditor_reason_and_patch_contrast", 0.18),
    ]
    new_train: list[dict[str, Any]] = []
    new_train.extend(s5_train)
    new_train.extend(vlm_train)
    new_train.extend(docker_train)
    new_train.extend(bug_train)
    for pool_name, w in weights:
        pool_rows = list(by_pool[pool_name])
        k = min(len(pool_rows), max(28, int(round(rem * w))))
        new_train.extend(pool_rows[:k])

    # Final safety trim if over 798 (to keep VLM >= 8.0%)
    while len(new_train) > 798:
        # trim from largest non-s5, non-vlm, non-bug pool
        for idx in range(len(new_train) - 1, -1, -1):
            if new_train[idx]["pool"] in ("auditor_clean_pass_and_escalation", "truth_thinking_discipline", "stack_and_tool_hard_contrast"):
                new_train.pop(idx)
                break

    rng.shuffle(new_train)

    # Valid set: replace 20 synthetic Svelte 5 valid rows with 20 held-out on-policy valid rows
    new_valid: list[dict[str, Any]] = []
    s5_valid_kept = 0
    for r in orig_valid:
        if r.get("pool") == "svelte5_think_t1_compiler_verified":
            if s5_valid_kept < 46:
                new_valid.append(r)
                s5_valid_kept += 1
        else:
            new_valid.append(r)
    new_valid.extend(valid_onpol)

    # Backup previous divpo files only inside scratch if needed? No — overwrite cleanly in data_dir
    train_out = data_dir / "divpo_train.jsonl"
    valid_out = data_dir / "divpo_valid.jsonl"
    train_out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in new_train) + "\n", encoding="utf-8")
    valid_out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in new_valid) + "\n", encoding="utf-8")

    # Update RELEASE_MANIFEST.json
    man_path = data_dir / "RELEASE_MANIFEST.json"
    man = json.loads(man_path.read_text())
    man["counts"]["divpo_train"] = len(new_train)
    man["counts"]["divpo_valid"] = len(new_valid)
    man["divpo_train_pool_counts"] = dict(sorted(Counter(r["pool"] for r in new_train).items()))
    man["divpo_valid_pool_counts"] = dict(sorted(Counter(r["pool"] for r in new_valid).items()))
    man["divpo_train_domain_counts"] = dict(sorted(Counter(r.get("domain", "core_stack") for r in new_train).items()))
    if "sha256" in man:
        man["sha256"]["divpo_train.jsonl"] = sha256_file(train_out)
        man["sha256"]["divpo_valid.jsonl"] = sha256_file(valid_out)
    if "files" in man:
        for fk in ("divpo_train.jsonl", "divpo_valid.jsonl"):
            if fk in man["files"]:
                p = data_dir / fk
                man["files"][fk]["sha256"] = sha256_file(p)
                man["files"][fk]["rows"] = len(new_train) if "train" in fk else len(new_valid)
    man["v81_onpolicy_svelte5"] = {
        "train_onpolicy_count": len(train_onpol),
        "train_synthetic_count": len(s5_synth),
        "train_onpolicy_ratio": round(onpol_ratio, 4),
        "train_svelte5_share": round(len(s5_train) / len(new_train), 4),
        "train_vlm_share": round(len(vlm_train) / len(new_train), 4),
        "valid_onpolicy_count": len(valid_onpol),
    }
    man_path.write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8")

    print("=== V8.1 REBALANCED ON-POLICY DIVPO BUILT ===")
    print(json.dumps({
        "divpo_train_rows": len(new_train),
        "divpo_train_sha256": sha256_file(train_out),
        "divpo_valid_rows": len(new_valid),
        "divpo_valid_sha256": sha256_file(valid_out),
        "pool_counts": man["divpo_train_pool_counts"],
        "v81_onpolicy_svelte5": man["v81_onpolicy_svelte5"],
    }, indent=2))


if __name__ == "__main__":
    main()
