#!/usr/bin/env python3
"""Build the 512-row (32-step) PASS-calibration micro-patch continuing from `surgical_step8_adapter`.

Architecture & Purpose:
  `surgical_step8` already passed v19_realworld (5/8, 5/5 Svelte/WASM), blocker_tpr (0.750),
  escalation (9/10, P=1.0), svelte5_3seed think_t1 (6/9), holdout10 (6/10 & 4/10), truth5 (20/20),
  and tool/ACP/VLM (100%) — missing promotion ONLY because the previous 1,024-row mix had
  FAIL > PASS (147:99), keeping `clean_pr_fpr` at 0.70 (14/20) and `sab70` at 45/70 (-3).

  This 512-row micro-patch (exact 32 optimizer steps at `grad_accum=16`, ~6 min / ~$0.35 on
  RTX PRO 6000 WK) fixes the PASS:FAIL token-gradient ratio to ~1.3:1 (192 PASS : 48 FAIL : 32 ESCALATE)
  while preserving 240 full-bucket anchor rows (80 Svelte 5 0-warn, 40 Rust/WASM, 60 VLM PNGs,
  60 multiturn/tool rows) so zero passing capabilities regress.
"""

from __future__ import annotations

import hashlib
import json
import random
import shutil
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
V1_DIR = REPO_ROOT / "data" / "sakae_small_v1"
SURG_DIR = REPO_ROOT / "data" / "sakae_small_v1_surgical"
OUT_DIR = REPO_ROOT / "data" / "sakae_small_v1_pass_calib"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _verdict_of(row: dict[str, Any]) -> str | None:
    if row.get("verdict"):
        return str(row["verdict"]).upper()
    for m in reversed(row.get("messages") or []):
        if m.get("role") == "assistant" and isinstance(m.get("content"), str):
            txt = m["content"].strip()
            if txt.startswith("{") and '"verdict"' in txt:
                try:
                    v = json.loads(txt).get("verdict")
                    if v:
                        return str(v).upper()
                except Exception:
                    pass
    return None


def main() -> int:
    rng = random.Random(20261221)
    surg_rows = [json.loads(line) for line in (SURG_DIR / "sft_train.jsonl").open(encoding="utf-8") if line.strip()]
    v1_rows = [json.loads(line) for line in (V1_DIR / "sft_train.jsonl").open(encoding="utf-8") if line.strip()]

    # 1. Exact verified surgical rows already live-compiled in Step 08
    surg_pass = [r for r in surg_rows if str(r.get("id", "")).startswith("v1_surg_pass_")]
    surg_sv5 = [r for r in surg_rows if str(r.get("id", "")).startswith("v1_surg_sv5_")]
    surg_rs24 = [r for r in surg_rows if str(r.get("id", "")).startswith("v1_surg_rs24_")]
    surg_wasm = [r for r in surg_rows if str(r.get("id", "")).startswith("v1_surg_wasm32_")]

    assert len(surg_pass) == 64, f"Expected 64 v1_surg_pass_ rows, got {len(surg_pass)}"
    assert len(surg_sv5) == 80, f"Expected 80 v1_surg_sv5_ rows, got {len(surg_sv5)}"
    assert len(surg_rs24) >= 28 and len(surg_wasm) >= 12

    rng.shuffle(surg_rs24)
    rng.shuffle(surg_wasm)
    pack_rust_wasm = surg_rs24[:28] + surg_wasm[:12]

    # 2. Stratified anchor rows from canonical v1 (strictly deduped by id)
    v1_pass = [r for r in v1_rows if _verdict_of(r) == "PASS"]
    v1_fail = [r for r in v1_rows if _verdict_of(r) == "FAIL"]
    v1_esc = [r for r in v1_rows if _verdict_of(r) == "ESCALATE"]
    v1_vlm = [r for r in v1_rows if r.get("images") or r.get("is_multimodal")]
    v1_tool = [
        r for r in v1_rows
        if not (r.get("images") or r.get("is_multimodal"))
        and _verdict_of(r) is None
        and any(m.get("role") == "tool" for m in (r.get("messages") or []))
    ]

    for bucket in (v1_pass, v1_fail, v1_esc, v1_vlm, v1_tool):
        rng.shuffle(bucket)

    selected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    def _add(items: list[dict[str, Any]], limit: int) -> int:
        added = 0
        for r in items:
            rid = str(r.get("id"))
            if rid in seen_ids:
                continue
            seen_ids.add(rid)
            selected.append(r)
            added += 1
            if added >= limit:
                break
        return added

    def _to_instruct(row: dict[str, Any]) -> dict[str, Any]:
        """Convert a Ship Auditor row to `mode="instruct"` (`enable_thinking=False`) matching SAB70 eval."""
        out = json.loads(json.dumps(row))
        out["mode"] = "instruct"
        for m in out.get("messages") or []:
            if m.get("role") == "assistant" and "reasoning_content" in m:
                del m["reasoning_content"]
        return out

    def _split_half_instruct(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        half = len(items) // 2
        return [_to_instruct(r) for r in items[:half]] + items[half:]

    n_sp = _add(_split_half_instruct(surg_pass[:64]), 64)
    n_vp = _add(_split_half_instruct(v1_pass[:128]), 128)
    n_vf = _add(_split_half_instruct(v1_fail[:48]), 48)
    n_ve = _add(_split_half_instruct(v1_esc[:32]), 32)
    n_sv = _add(surg_sv5, 80)
    n_rw = _add(pack_rust_wasm, 40)
    n_vl = _add(v1_vlm, 60)
    n_tl = _add(v1_tool, 60)

    assert len(selected) == 512, (
        f"Expected 512 total rows, got {len(selected)} "
        f"(sp={n_sp} vp={n_vp} vf={n_vf} ve={n_ve} sv={n_sv} rw={n_rw} vl={n_vl} tl={n_tl})"
    )

    rng.shuffle(selected)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    train_out = OUT_DIR / "sft_train.jsonl"
    with train_out.open("w", encoding="utf-8") as f:
        for r in selected:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    shutil.copy2(V1_DIR / "sft_valid.jsonl", OUT_DIR / "sft_valid.jsonl")
    vlm_dst = OUT_DIR / "vlm_images"
    if vlm_dst.exists():
        shutil.rmtree(vlm_dst)
    shutil.copytree(V1_DIR / "vlm_images", vlm_dst)

    verdict_counts = Counter(_verdict_of(r) for r in selected if _verdict_of(r) is not None)
    auditor_mode_counts = Counter(
        (str(r.get("mode", "think")), _verdict_of(r))
        for r in selected
        if _verdict_of(r) is not None
    )
    assert verdict_counts["PASS"] == 192 and verdict_counts["FAIL"] == 48 and verdict_counts["ESCALATE"] == 32
    assert auditor_mode_counts[("instruct", "PASS")] == 96, f"Expected 96 no_think PASS, got {auditor_mode_counts}"

    receipt = {
        "schema": "sakae-small-v1-pass-calib-32step-v2-nothink",
        "total_train_rows": len(selected),
        "expected_opt_steps_at_ga16": len(selected) // 16,
        "auditor_verdict_counts": dict(verdict_counts),
        "auditor_mode_verdict_counts": {f"{m}_{v}": c for (m, v), c in sorted(auditor_mode_counts.items())},
        "composition": {
            "surg_modern_pass": n_sp,
            "v1_anchor_pass": n_vp,
            "v1_anchor_fail": n_vf,
            "v1_anchor_escalate": n_ve,
            "surg_svelte5_0warn": n_sv,
            "surg_rust2024_wasm32": n_rw,
            "v1_anchor_vlm": n_vl,
            "v1_anchor_multiturn_tool": n_tl,
        },
        "sft_train_sha256": _sha256(train_out),
        "sft_valid_sha256": _sha256(OUT_DIR / "sft_valid.jsonl"),
    }
    (OUT_DIR / "PASS_CALIB_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
