#!/usr/bin/env python3
"""Unified Facade for Sakae Clean v4 Deduplicated, Real-Compiler-Verified Generators.

Re-exports all Pillar 1–5 generators, clean VLM deduplicator (`sakae_ent_ui_vlm_div2sft`
28 -> <= 6), and real offline compiler verifiers used by `pipeline/build_sakae_clean_v4.py`.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
from pathlib import Path
import re
import sys
from typing import Any

PIPELINE_DIR = Path(__file__).resolve().parent
if str(PIPELINE_DIR) not in sys.path:
    sys.path.insert(0, str(PIPELINE_DIR))

import build_sakae_clean_v1 as cv1  # noqa: E402
import sakae_clean_v1_generators as gen_v1  # noqa: E402
import sakae_clean_v2_harvesting as harv_v2  # noqa: E402
import sakae_clean_v4_greenfield as gf_v4  # noqa: E402
import sakae_clean_v4_p1_auditor as p1_v4  # noqa: E402
import sakae_clean_v4_pillars as pil_v4  # noqa: E402

CleanDomain = gen_v1.CleanDomain
TRAIN_DOMAINS = gen_v1.TRAIN_DOMAINS
VALID_DOMAINS = gen_v1.VALID_DOMAINS
FORGE_ACP_TOOLS = gen_v1.FORGE_ACP_TOOLS
WEB_SANDBOX_DIR = gen_v1.WEB_SANDBOX_DIR
PRINCIPAL_AUDITOR_SYSTEM_PROMPT = p1_v4.PRINCIPAL_AUDITOR_SYSTEM_PROMPT

run_real_compiler_verifications = gen_v1.run_real_compiler_verifications
verify_svelte5_snippets_with_real_compiler = harv_v2.verify_svelte5_snippets_with_real_compiler
compile_all_greenfield_workspaces = gf_v4.compile_all_greenfield_workspaces

generate_pillar1_v4 = p1_v4.generate_pillar1_v4
generate_pillar2_v4 = pil_v4.generate_pillar2_v4
generate_pillar3_v4 = pil_v4.generate_pillar3_v4
generate_pillar4_v4 = pil_v4.generate_pillar4_v4
generate_pillar5_greenfield_v4 = gf_v4.generate_pillar5_greenfield_v4
generate_pillar5_features_and_divpo_v4 = pil_v4.generate_pillar5_features_and_divpo_v4
generate_pillar5_svelte5_and_rust_v4 = pil_v4.generate_pillar5_svelte5_and_rust_v4


def _vlm_skeleton_key(row: dict[str, Any], is_divpo: bool) -> str:
    """Compute a structural skeleton key for VLM rows (tool-call sequence + normalized assistant body)."""
    msgs = row["chosen"] if is_divpo else row["messages"]
    parts: list[str] = []
    for m in msgs:
        if m.get("role") != "assistant":
            continue
        tcs = []
        for tc in m.get("tool_calls") or []:
            fn = tc.get("function") or {}
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                import json
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            tcs.append(f"{fn.get('name', '')}:{args.get('path', '') if isinstance(args, dict) else ''}")
        if tcs:
            parts.append("TC:" + ",".join(tcs))
        c = str(m.get("content") or "")
        c = re.sub(r"\*\*[^*\n]+\*\*", "<B>", c)
        c = re.sub(r"`[^`\n]+`", "<C>", c)
        c = re.sub(r"\b\d+(?:\.\d+)?\b", "<N>", c)
        c = re.sub(r"\s+", " ", c).strip()
        parts.append(c[:600])
    return hashlib.sha1("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def extract_deduplicated_vlm_rows(
    split_name: str,
    is_divpo: bool,
    rules: dict[str, Any],
    *,
    max_per_skeleton: int = 6,
    max_div2sft_total: int = 6,
) -> list[dict[str, Any]]:
    """Extract clean Dec 10-normalized VLM RGB rows and deduplicate `sakae_ent_ui_vlm_div2sft` (28 -> <= 6)."""
    raw_vlm = cv1._extract_clean_vlm_rows(split_name, is_divpo, rules)
    if split_name in ("sft_valid.jsonl", "divpo_valid.jsonl"):
        return raw_vlm

    # Cap `sakae_ent_ui_vlm_div2sft` (its 2-skeleton duplicate block) to <= max_div2sft_total (3 + 3 = 6),
    # and enforce `<= max_per_skeleton` across EVERY VLM workstream!
    out: list[dict[str, Any]] = []
    by_ws_skel: dict[str, Counter[str]] = defaultdict(Counter)
    div2sft_kept = 0
    for r in raw_vlm:
        ws = str(r.get("workstream") or "vlm_unknown")
        sk = _vlm_skeleton_key(r, is_divpo)
        if ws == "sakae_ent_ui_vlm_div2sft":
            if div2sft_kept >= max_div2sft_total or by_ws_skel[ws][sk] >= 3:
                continue
            div2sft_kept += 1
        elif by_ws_skel[ws][sk] >= max_per_skeleton:
            continue
        by_ws_skel[ws][sk] += 1
        out.append(r)
    return out
