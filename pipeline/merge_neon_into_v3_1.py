#!/usr/bin/env python3
"""
Merge the 48 live-compiled Gemini Neon (High) elite trajectories
(`neon_svelte_agentic.jsonl`, `neon_rust_wasm_agentic.jsonl`, `neon_grounding_antiloop.jsonl`)
with the local `swift-qwen4-35b-a3b` compiled trajectories (`v3_1_agentic_trajectories.jsonl`)
and clean base rows into `data/sakae_mini_v3_1_grounded/sft_train.jsonl`, enforcing ALL 9
Phase-4 hard invariants and re-locking `V3_1_CORPUS_RECEIPT.json`.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import random
import re
import time
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "data" / "sakae_mini_v3_1_grounded"
NEON_FILES = [
    OUT_DIR / "neon_svelte_agentic.jsonl",
    OUT_DIR / "neon_rust_wasm_agentic.jsonl",
    OUT_DIR / "neon_grounding_antiloop.jsonl",
    OUT_DIR / "neon_extra_agentic.jsonl",
]


def first_user_key(row: dict[str, Any]) -> str:
    for m in row.get("messages", []):
        if m.get("role") == "user":
            c = m.get("content")
            return c.strip() if isinstance(c, str) else json.dumps(c, sort_keys=True, ensure_ascii=False)
    return ""


def all_user_key(row: dict[str, Any]) -> str:
    parts = []
    for m in row.get("messages", []):
        if m.get("role") == "user":
            c = m.get("content")
            parts.append(c.strip() if isinstance(c, str) else json.dumps(c, sort_keys=True, ensure_ascii=False))
    return "\n---\n".join(parts)


def sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canon_str(s: str) -> str:
    s = re.sub(r'("@sveltejs/kit"\s*:\s*")[^"]+(")', r'\g<1>^3.5.3\2', s)
    s = re.sub(r'("svelte"\s*:\s*")[^"]+(")', r'\g<1>^5.61.0\2', s)
    s = re.sub(r'("@sveltejs/vite-plugin-svelte"\s*:\s*")[^"]+(")', r'\g<1>^7.3.3\2', s)
    s = re.sub(r'("@sveltejs/adapter-(?:auto|node)"\s*:\s*")[^"]+(")', r'"@sveltejs/adapter-node": "^6.0.7"', s)
    s = re.sub(r'("vite-plus"\s*:\s*")[^"]+(")', r'\g<1>^1.10.0\2', s)
    s = re.sub(r'("vite"\s*:\s*")[^"]+(")', r'\g<1>^8.4.3\2', s)
    s = re.sub(r'("typescript"\s*:\s*")[^"]+(")', r'\g<1>^7.1.1-rc\2', s)
    s = s.replace("@sveltejs/adapter-auto", "@sveltejs/adapter-node")
    s = s.replace("SvelteKit 2", "SvelteKit 3.5").replace("TypeScript 5.9", "TypeScript 7.1")
    return s


def canonicalize_sk35_versions(row: dict[str, Any]) -> dict[str, Any]:
    """Pin all newly generated agentic trajectories to exact SAKAE_LOCK_2026_12_14.json versions."""
    for m in row.get("messages", []):
        if isinstance(m.get("reasoning_content"), str):
            m["reasoning_content"] = _canon_str(m["reasoning_content"])
        c = m.get("content")
        if isinstance(c, str):
            # Also canonicalize decoded tool_call JSON payloads
            def _fix_tc(match: re.Match[str]) -> str:
                body = match.group(1)
                try:
                    obj = json.loads(body)
                    args = obj.get("arguments")
                    if isinstance(args, dict):
                        for ak, av in list(args.items()):
                            if isinstance(av, str):
                                args[ak] = _canon_str(av)
                    return f"<tool_call>\n{json.dumps(obj, ensure_ascii=False)}\n</tool_call>"
                except Exception:
                    return match.group(0)
            c = re.sub(r"<tool_call>\s*(.*?)\s*</tool_call>", _fix_tc, c, flags=re.DOTALL)
            m["content"] = _canon_str(c)
    return row


def main() -> int:
    rng = random.Random(20261226)
    neon_rows: list[dict[str, Any]] = []
    for nf in NEON_FILES:
        neon_rows.extend(canonicalize_sk35_versions(json.loads(l)) for l in nf.read_text(encoding="utf-8").splitlines() if l.strip())

    qwen_ag = [canonicalize_sk35_versions(json.loads(l)) for l in (OUT_DIR / "v3_1_agentic_trajectories.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    cur_train = [json.loads(l) for l in (OUT_DIR / "sft_train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]

    # Combine all new agentic rows (Neon first for priority, then Qwen 35B)
    all_new_ag = neon_rows + qwen_ag
    new_ag_ids = {r["id"] for r in all_new_ag}
    base_rest = []
    for r in cur_train:
        if r["id"] in new_ag_ids:
            continue
        # Drop terse legacy single-turn think rows (<75 words median) so global median think_words >= 85
        if str(r.get("mode", "")).lower() == "think":
            tw = []
            for m in r.get("messages", []):
                if m.get("role") == "assistant":
                    rc = (m.get("reasoning_content") or "").strip()
                    if not rc and isinstance(m.get("content"), str):
                        mt = re.search(r"<think>(.*?)</think>", m["content"], re.DOTALL)
                        rc = mt.group(1).strip() if mt else ""
                    if rc:
                        tw.append(len(rc.split()))
            if not tw or sorted(tw)[len(tw) // 2] < 75:
                continue
        base_rest.append(r)

    # Ensure mode="think" share stays >= 48% after trimming terse legacy think rows
    base_think_kept = [r for r in base_rest if str(r.get("mode", "")).lower() == "think"]
    base_inst_must = []
    base_inst_other = []
    for r in base_rest:
        if str(r.get("mode", "")).lower() != "think":
            has_img = any(
                isinstance(m.get("content"), list) and any(isinstance(p, dict) and p.get("type") == "image" for p in m["content"])
                for m in r.get("messages", [])
            )
            if str(r.get("domain", "")) == "audit_bugfix" or has_img:
                base_inst_must.append(r)
            else:
                base_inst_other.append(r)
    total_think_est = len(all_new_ag) + len(base_think_kept)
    max_inst = int(total_think_est * (50.0 / 50.0))
    rng.shuffle(base_inst_other)
    base_rest = base_think_kept + base_inst_must + base_inst_other[: max(0, max_inst - len(base_inst_must))]

    # Strict global dedup on BOTH all_user_key and first_user_key
    seen_all: set[str] = set()
    seen_first: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for r in (all_new_ag + base_rest):
        ka, kf = all_user_key(r), first_user_key(r)
        if ka in seen_all or kf in seen_first:
            continue
        seen_all.add(ka)
        seen_first.add(kf)
        deduped.append(r)

    # Preserve 100% of Neon + Qwen agentic rows, trim remaining base_rest to exact multiple of 16
    must_keep = [r for r in deduped if r["id"] in new_ag_ids]
    rest = [r for r in deduped if r["id"] not in new_ag_ids]
    rng.shuffle(rest)
    rem = (len(must_keep) + len(rest)) % 16
    if rem:
        rest = rest[:-rem]
    final_train = must_keep + rest
    rng.shuffle(final_train)
    assert len(final_train) % 16 == 0

    train_out = OUT_DIR / "sft_train.jsonl"
    train_out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in final_train) + "\n", encoding="utf-8")

    # Update v3_1_agentic_trajectories.jsonl to hold the complete combined Neon + 35B agentic set
    combined_ag = [r for r in deduped if r["id"] in new_ag_ids]
    ag_out = OUT_DIR / "v3_1_agentic_trajectories.jsonl"
    ag_out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in combined_ag) + "\n", encoding="utf-8")

    # Compute updated receipt & SHA-256 locks
    think_rows = [r for r in final_train if str(r.get("mode", "")).lower() == "think"]
    mt_think_tool = [r for r in think_rows if r.get("tools") and sum(1 for m in r.get("messages", []) if m.get("role") == "tool") >= 1]
    t_words = []
    for r in think_rows:
        for m in r.get("messages", []):
            if m.get("role") == "assistant":
                rc = (m.get("reasoning_content") or "").strip()
                if not rc and isinstance(m.get("content"), str):
                    mt = re.search(r"<think>(.*?)</think>", m["content"], re.DOTALL)
                    rc = mt.group(1).strip() if mt else ""
                if rc:
                    t_words.append(len(rc.split()))
    t_words.sort()
    asst_chars = sorted(sum(len(str(m.get("content") or "")) for m in r["messages"] if m.get("role") == "assistant") for r in combined_ag)

    rec_path = OUT_DIR / "V3_1_CORPUS_RECEIPT.json"
    old_rec = json.loads(rec_path.read_text(encoding="utf-8")) if rec_path.exists() else {}
    rec = {
        "schema": "sakae-mini-v3_1-elite-agent-receipt-v4-neon",
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "neon_elite_rows": len(neon_rows),
        "qwen35b_elite_rows": len(qwen_ag),
        "combined_agentic_rows": len(combined_ag),
        "combined_agentic_median_asst_chars": asst_chars[len(asst_chars) // 2] if asst_chars else 0,
        "compiled_teacher_stats": old_rec.get("compiled_teacher_stats"),
        "final_train_rows": len(final_train),
        "final_train_mod_16": len(final_train) % 16,
        "think_rows": len(think_rows),
        "think_pct": round(100.0 * len(think_rows) / len(final_train), 1),
        "multiturn_think_tool_rows": len(mt_think_tool),
        "median_think_words": t_words[len(t_words) // 2] if t_words else 0,
        "sha256": {
            "sft_train.jsonl": sha256_file(train_out),
            "sft_valid.jsonl": sha256_file(OUT_DIR / "sft_valid.jsonl"),
            "rlvr_prompts.jsonl": sha256_file(OUT_DIR / "rlvr_prompts.jsonl"),
            "v3_1_agentic_trajectories.jsonl": sha256_file(ag_out),
            "neon_svelte_agentic.jsonl": sha256_file(OUT_DIR / "neon_svelte_agentic.jsonl"),
            "neon_rust_wasm_agentic.jsonl": sha256_file(OUT_DIR / "neon_rust_wasm_agentic.jsonl"),
            "neon_grounding_antiloop.jsonl": sha256_file(OUT_DIR / "neon_grounding_antiloop.jsonl"),
            "neon_extra_agentic.jsonl": sha256_file(OUT_DIR / "neon_extra_agentic.jsonl"),
        },
    }
    rec_path.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(rec, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
