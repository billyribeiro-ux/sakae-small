#!/usr/bin/env python3
"""
Build fail-closed `data/sakae_small_v2_bank/` by starting from 21/21-verified `data/sakae_small_v1_2/`
and enriching it with 100% live-verified, zero-leak, net-new Dec 2026 rows from `/Users/billyribeiro/model-data-bank/gold/`
(Batches 1-5: Ship Auditor, Rust 2024 cargo-verified, CDP Playwright/Vitest, DB/Auth, Bits-UI/Runed).
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

REPO_ROOT = Path("/Users/billyribeiro/sakae-mini")
BANK_GOLD = Path("/Users/billyribeiro/model-data-bank/gold")
V12_DIR = REPO_ROOT / "data/sakae_small_v1_2"
OUT_DIR = REPO_ROOT / "data/sakae_small_v2_bank"

sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "pipeline"))

import build_sakae_small_v1_corpus as corpus_mod
import build_sakae_small_v1_1_corpus as corpus11_mod
import build_sakae_small_v1_2_corpus as corpus12_mod
from evals.grade_ship_auditor import extract_auditor_json_object, grade_prediction, validate_auditor_response

VERDICT_LEAK_RE = re.compile(r"\bVERDICT\s*[:=]\s*(?:PASS|FAIL|ESCALATE)\b", re.I)
FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)[^\n]*\n(.*?)```", re.DOTALL)


def load_jsonl(p: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def first_user_text(r: dict[str, Any]) -> str:
    for m in r.get("messages", []):
        if m.get("role") == "user":
            c = m.get("content", "")
            return c if isinstance(c, str) else str(c)
    return ""


def first_code_hash(r: dict[str, Any]) -> str | None:
    for m in r.get("messages", []):
        if m.get("role") == "assistant":
            c = m.get("content", "")
            if isinstance(c, str):
                blocks = [b.strip() for _, b in FENCE_RE.findall(c) if len(b.strip()) >= 80]
                if blocks:
                    return hashlib.sha256(norm("\n".join(blocks)).encode("utf-8")).hexdigest()
    return None


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261219)

    v12_train = load_jsonl(V12_DIR / "sft_train.jsonl")
    v12_valid = load_jsonl(V12_DIR / "sft_valid.jsonl")
    print(f"[load] v1.2 base: train={len(v12_train)} valid={len(v12_valid)}", flush=True)

    # Track existing prompts, code hashes, and reasoning_content to guarantee 0 dupes & 0 train/valid leaks
    seen_prompts: set[str] = set()
    seen_codes: set[str] = set()
    seen_rcs: Counter[str] = Counter()
    for r in v12_train + v12_valid:
        seen_prompts.add(hashlib.sha256(norm(first_user_text(r)).encode("utf-8")).hexdigest())
        ch = first_code_hash(r)
        if ch:
            seen_codes.add(ch)
        for m in r.get("messages", []):
            if m.get("role") == "assistant":
                rc = (m.get("reasoning_content") or "").strip()
                if rc:
                    seen_rcs[rc] += 1

    # Load exact v1.1/v1.2 eval n-gram contamination index
    eval_sets = corpus11_mod.load_eval_ngram_sets()

    def is_eval_clean(row: dict[str, Any]) -> bool:
        hits = corpus11_mod.scan_eval_contamination([row], eval_sets, msg_key="messages")
        return sum(len(v) if isinstance(v, list) else int(v) for v in hits.values()) == 0

    def is_hygiene_ok(row: dict[str, Any]) -> bool:
        u = first_user_text(row)
        uh = hashlib.sha256(norm(u).encode("utf-8")).hexdigest()
        if uh in seen_prompts:
            return False
        ch = first_code_hash(row)
        if ch and ch in seen_codes:
            return False
        for m in row.get("messages", []):
            if m.get("role") == "assistant":
                rc = (m.get("reasoning_content") or "").strip()
                if len(rc) < 360:
                    return False
                if seen_rcs[rc] >= 1:
                    return False
        if not is_eval_clean(row):
            return False
        return True

    def mark_seen(row: dict[str, Any]) -> None:
        seen_prompts.add(hashlib.sha256(norm(first_user_text(row)).encode("utf-8")).hexdigest())
        ch = first_code_hash(row)
        if ch:
            seen_codes.add(ch)
        for m in row.get("messages", []):
            if m.get("role") == "assistant":
                rc = (m.get("reasoning_content") or "").strip()
                if rc:
                    seen_rcs[rc] += 1

    # 1. Harvest fresh Bank Ship-Auditor rows (Batch 4 inbox -> balanced PASS/FAIL/ESCALATE, 100% contract-valid)
    aud_candidates = []
    for ln in (BANK_GOLD / "code-review-auditor/records.jsonl").open(encoding="utf-8"):
        r = json.loads(ln)
        if r.get("provenance", {}).get("primary_repo") != "inbox":
            continue
        u = first_user_text(r)
        if VERDICT_LEAK_RE.search(u):
            continue
        asst = [m for m in r["messages"] if m.get("role") == "assistant"][-1]
        raw_content = str(asst.get("content", ""))
        obj, err = extract_auditor_json_object(raw_content)
        if err or not obj or validate_auditor_response(obj):
            continue
        verdict = obj["verdict"]
        # Validate with exact grade_prediction used by verify_v1_pre_training_gate.py
        g_case = {
            "id": "v2bank_aud_check",
            "split": "contrastive",
            "domain": "audit_bugfix",
            "expected_verdict": verdict,
            "allowed_escalation_reasons": [obj["escalation_reason"]] if obj.get("escalation_reason") else None,
            "messages": r["messages"][:-1],
        }
        g_res = grade_prediction(g_case, raw_content)
        if not g_res.get("passed"):
            continue
        row = {
            "id": f"v2bank_aud_{len(aud_candidates)+1:04d}",
            "pillar": "ship_auditor",
            "pool": "v2bank_ship_auditor",
            "mode": "think",
            "verdict": verdict,
            "messages": r["messages"],
        }
        if is_hygiene_ok(row):
            aud_candidates.append(row)
    rng.shuffle(aud_candidates)
    # Keep balanced 160 train (65 PASS, 65 FAIL, 30 ESCALATE) + 18 valid so rust>=14%, wasm>=5%, aud in [12%,17%]
    aud_by_v = {"PASS": [], "FAIL": [], "ESCALATE": []}
    for r in aud_candidates:
        aud_by_v[r["verdict"]].append(r)
    aud_train_add = aud_by_v["PASS"][:65] + aud_by_v["FAIL"][:65] + aud_by_v["ESCALATE"][:30]
    aud_valid_add = aud_by_v["PASS"][65:73] + aud_by_v["FAIL"][65:73] + aud_by_v["ESCALATE"][30:34]
    for r in aud_train_add + aud_valid_add:
        mark_seen(r)
    print(f"[bank] Ship-Auditor verified: cand={len(aud_candidates)} -> +{len(aud_train_add)} train, +{len(aud_valid_add)} valid", flush=True)

    # 2. Harvest fresh Bank Rust 2024 rows & verify 100% with real `cargo test --offline`
    rust_raw = []
    for ln in (BANK_GOLD / "rust-backend/records.jsonl").open(encoding="utf-8"):
        r = json.loads(ln)
        if r.get("provenance", {}).get("primary_repo") != "inbox":
            continue
        row = {
            "id": f"v2bank_rust_{len(rust_raw)+1:04d}",
            "pillar": "rust_2024",
            "pool": "v2bank_rust2024",
            "mode": "think",
            "messages": r["messages"],
        }
        if is_hygiene_ok(row):
            rust_raw.append(row)
    print(f"[bank] Checking {len(rust_raw)} fresh Bank Rust 2024 rows with exact gate_rust_and_wasm_v12...", flush=True)
    rust_verified, rs_stats = corpus12_mod.gate_rust_and_wasm_v12(rust_raw)
    for r in rust_verified:
        mark_seen(r)
    rng.shuffle(rust_verified)
    n_rv = max(1, int(len(rust_verified) * 0.08)) if len(rust_verified) > 10 else 0
    rust_valid_add = rust_verified[:n_rv]
    rust_train_add = rust_verified[n_rv:]
    print(f"[bank] Rust 2024 cargo-verified: {len(rust_verified)}/{len(rust_raw)} -> +{len(rust_train_add)} train, +{len(rust_valid_add)} valid", flush=True)

    # 3. Harvest fresh Bank CDP Playwright/Vitest + DB/Auth + Bits-UI/Runed (non-Rust, TS/Svelte)
    extra_train, extra_valid = [], []
    specs = [
        ("testing-playwright-vitest", "playwright_e2e", "v2bank_cdp_test", 30, 4),
        ("database-auth-backend", "sveltekit35_ts", "v2bank_db_auth", 25, 3),
        ("svelte5-sveltekit", "svelte5_core", "v2bank_svelte_eco", 15, 2),
    ]
    for dom, pillar, pool, tr_cap, va_cap in specs:
        cands = []
        for ln in (BANK_GOLD / dom / "records.jsonl").open(encoding="utf-8"):
            r = json.loads(ln)
            if r.get("provenance", {}).get("primary_repo") != "inbox":
                continue
            row = {
                "id": f"{pool}_{len(cands)+1:04d}",
                "pillar": pillar,
                "pool": pool,
                "mode": "think",
                "messages": r["messages"],
            }
            if is_hygiene_ok(row):
                cands.append(row)
        rng.shuffle(cands)
        tr_pick = cands[:tr_cap]
        va_pick = cands[tr_cap : tr_cap + va_cap]
        for r in tr_pick + va_pick:
            mark_seen(r)
        extra_train.extend(tr_pick)
        extra_valid.extend(va_pick)
        print(f"[bank] {dom}: cand={len(cands)} -> +{len(tr_pick)} train, +{len(va_pick)} valid", flush=True)

    # Gate all extra Svelte/TS rows with exact gate_svelte_and_ts_v12
    extra_train, _ = corpus12_mod.gate_svelte_and_ts_v12(extra_train)
    extra_valid, _ = corpus12_mod.gate_svelte_and_ts_v12(extra_valid)
    print(f"[bank] Post-gate Svelte/TS extras: train={len(extra_train)}, valid={len(extra_valid)}", flush=True)

    final_train = v12_train + aud_train_add + rust_train_add + extra_train
    final_valid = v12_valid + aud_valid_add + rust_valid_add + extra_valid
    rng.shuffle(final_train)

    for fn, rows in (("sft_train.jsonl", final_train), ("sft_valid.jsonl", final_valid)):
        p = OUT_DIR / fn
        with p.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Symlink rlvr_prompts.jsonl
    rlvr_link = OUT_DIR / "rlvr_prompts.jsonl"
    if not rlvr_link.exists():
        rlvr_link.symlink_to("../sakae_small_v1_2/rlvr_prompts.jsonl")

    print(f"[DONE] Wrote sft_train={len(final_train)}, sft_valid={len(final_valid)} to {OUT_DIR}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
