#!/usr/bin/env python3
"""Build data/release_v19/ from data/release_v18/ with think-dominant stratification (instruct <= 15%).

Preserves 100% of verified `mode="think"` rows (1,325 rows with 100% grounded reasoning_content on
every tool-calling and final turn) and deterministically downsamples `mode="instruct"` rows across
workstreams so `mode="instruct"` share is <= 15.0% (eliminating the 47.5% instruct pull that caused
`truth5_think = 1/5` on r18_v18) while keeping all validation/DivPO splits and manifests valid.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import shutil
from collections import defaultdict
from pathlib import Path

SRC = Path("/Users/billyribeiro/sakae-small/data/release_v18")
DST = Path("/Users/billyribeiro/sakae-small/data/release_v19")
TARGET_MAX_INSTRUCT_SHARE = 0.145
SEED = 20261209


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)

    sft_path = DST / "sft_train.jsonl"
    rows = [json.loads(l) for l in sft_path.read_text().splitlines() if l.strip()]
    think_rows = [r for r in rows if r.get("mode") == "think"]
    inst_rows = [r for r in rows if r.get("mode") != "think"]

    # Compute exact max instruct rows so inst / (think + inst) <= TARGET_MAX_INSTRUCT_SHARE
    max_inst = int(math.floor(len(think_rows) * TARGET_MAX_INSTRUCT_SHARE / (1.0 - TARGET_MAX_INSTRUCT_SHARE)))

    by_ws: dict[str, list[dict]] = defaultdict(list)
    for r in inst_rows:
        by_ws[r.get("workstream", "unknown")].append(r)

    rng = random.Random(SEED)
    selected_inst: list[dict] = []
    total_inst = len(inst_rows)
    # Stratified proportional allocation with floor of 1 per workstream
    quotas: dict[str, int] = {}
    for ws, grp in sorted(by_ws.items()):
        q = max(1, int(round(max_inst * (len(grp) / total_inst))))
        quotas[ws] = min(len(grp), q)

    # Trim excess from largest buckets if sum(quotas) > max_inst
    while sum(quotas.values()) > max_inst:
        largest = max((ws for ws, q in quotas.items() if q > 1), key=lambda w: quotas[w])
        quotas[largest] -= 1

    for ws, grp in sorted(by_ws.items()):
        shuffled = list(grp)
        rng.shuffle(shuffled)
        selected_inst.extend(shuffled[: quotas[ws]])

    final_rows = think_rows + selected_inst
    rng.shuffle(final_rows)

    with sft_path.open("w", encoding="utf-8") as f:
        for r in final_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Update RELEASE_MANIFEST.json counts and SHA-256
    man_path = DST / "RELEASE_MANIFEST.json"
    man = json.loads(man_path.read_text())
    man["counts"]["sft_train"] = len(final_rows)
    dom_counts: dict[str, int] = defaultdict(int)
    for r in final_rows:
        dom_counts[r.get("domain", "unknown")] += 1
    man["sft_train_domain_counts"] = dict(sorted(dom_counts.items()))
    man["sft_train_domain_percentages"] = {
        k: round(100.0 * v / len(final_rows), 2) for k, v in sorted(dom_counts.items())
    }
    if isinstance(man.get("sha256"), dict):
        man["sha256"]["sft_train.jsonl"] = sha256_file(sft_path)
    man["r19_think_dominant_override"] = {
        "source_release": "release_v18",
        "think_rows": len(think_rows),
        "instruct_rows": len(selected_inst),
        "instruct_share_pct": round(100.0 * len(selected_inst) / len(final_rows), 2),
        "think_share_pct": round(100.0 * len(think_rows) / len(final_rows), 2),
    }
    man_path.write_text(json.dumps(man, indent=2, sort_keys=True) + "\n")

    print(
        f"Built {DST}: {len(final_rows)} SFT rows "
        f"(think={len(think_rows)} [{100*len(think_rows)/len(final_rows):.1f}%], "
        f"instruct={len(selected_inst)} [{100*len(selected_inst)/len(final_rows):.1f}%])"
    )


if __name__ == "__main__":
    main()
