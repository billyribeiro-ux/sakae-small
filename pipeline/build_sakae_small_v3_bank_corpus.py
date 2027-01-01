#!/usr/bin/env python3
"""
Build fail-closed `data/sakae_small_v3_bank/` directly addressing all 4 verified
Google Red-Team root causes from `exports/sakae_small_v2/eval_sft/`:
  1. Scrub poisoned `import { state|derived|readonly } from 'svelte/reactivity'` rows (Row 2171).
  2. Replace redundant instruct-only Svelte rows with 100% live-compiled (svelte@5.61.0 0-warn +
     tsc@7.1.1-rc) full-<think> empty-system-prompt Svelte 5 rows from `/Users/billyribeiro/model-data-bank/gold/`.
  3. Fix SAB70 calibration: add ONLY verified PASS/FAIL rows (0 excess ESCALATE rows — no 30-row
     ESCALATE spike!), prioritizing single-file Release-Audit PASS rows; pair with
     `sft.py --auditor-pass-weight 2.0 --epochs 2.0` for true PASS:FAIL gradient parity (~43/43/14%).
  4. Enrich Rust 2024 (`cargo test --offline --lib`), WASM32 (`cargo check --target wasm32-unknown-unknown --offline`),
     SK3.5/DB/Auth, CDP Playwright/Vitest, and Multi-Turn Tool discipline from the audited Bank
     with 0 duplicates, 0 train/valid leaks, and 0 eval contamination.
"""
from __future__ import annotations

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
OUT_DIR = REPO_ROOT / "data/sakae_small_v3_bank"

sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "pipeline"))

import build_sakae_small_v1_1_corpus as corpus11_mod
import build_sakae_small_v1_2_corpus as corpus12_mod
from evals.grade_ship_auditor import extract_auditor_json_object, grade_prediction, validate_auditor_response

VERDICT_LEAK_RE = re.compile(r"\bVERDICT\s*[:=]\s*(?:PASS|FAIL|ESCALATE)\b", re.I)
LEGACY_HEADER_RE = re.compile(
    r"(?:Full-Stack Ship-Readiness Sweep|Static & Runtime Defect Check|Scope & Solvability Assessment)"
)
FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)[^\n]*\n(.*?)```", re.DOTALL)
POISON_REACT_RE = re.compile(
    r"import\s*\{[^}]*\b(?:state|derived|readonly)\b[^}]*\}\s*from\s*['\"]svelte/reactivity['\"]"
)
SYNTH_V_HEADER_RE = re.compile(r"//!\s*V\d+")
LEGACY_BAN_RE = re.compile(
    r"(?:\bsvelte-check\b|\btailwindcss\b|@tailwindcss/vite|\bexport\s+let\b|\bon:[a-z]+\s*=|<slot\b|\bcreateEventDispatcher\b|\bchrono::|\banyhow::)"
)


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


def row_has_poison(r: dict[str, Any]) -> bool:
    blob = "\n".join(str(m.get("content") or "") for m in (r.get("messages") or []))
    return bool(POISON_REACT_RE.search(blob) or SYNTH_V_HEADER_RE.search(blob))


def normalize_tool_calls(row: dict[str, Any]) -> dict[str, Any]:
    """Ensure Qwen3.5 chat_template.jinja receives dict arguments on tool_calls (never raw JSON str)."""
    msgs = []
    for m in row.get("messages") or []:
        mm = dict(m)
        if mm.get("tool_calls"):
            fixed_tcs = []
            for tc in mm["tool_calls"]:
                tc2 = dict(tc)
                fn = dict(tc2.get("function") or {})
                args = fn.get("arguments")
                if isinstance(args, str):
                    try:
                        parsed = json.loads(args)
                        if isinstance(parsed, dict):
                            fn["arguments"] = parsed
                    except Exception:
                        fn["arguments"] = {}
                elif not isinstance(args, dict):
                    fn["arguments"] = {}
                tc2["function"] = fn
                fixed_tcs.append(tc2)
            mm["tool_calls"] = fixed_tcs
        msgs.append(mm)
    out = dict(row)
    out["messages"] = msgs
    return out


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261219)

    v12_train_raw = load_jsonl(V12_DIR / "sft_train.jsonl")
    v12_valid_raw = load_jsonl(V12_DIR / "sft_valid.jsonl")

    # 1. Scrub poisoned reactivity rows from v1.2 base
    v12_train = [r for r in v12_train_raw if not row_has_poison(r)]
    v12_valid = [r for r in v12_valid_raw if not row_has_poison(r)]
    scrubbed = (len(v12_train_raw) - len(v12_train)) + (len(v12_valid_raw) - len(v12_valid))
    print(f"[load] v1.2 base: train={len(v12_train)} valid={len(v12_valid)} (scrubbed poisoned={scrubbed})", flush=True)

    # Identify redundant instruct-only Svelte rows in v1.2 so we can swap ~160 of them for
    # superior full-<think> empty-system-prompt 0-warn Svelte 5.61 rows (keeping ~190 instruct rows for no_think_t0!)
    sv_inst_indices = []
    for idx, r in enumerate(v12_train):
        msgs = r.get("messages") or []
        asst = [m for m in msgs if m.get("role") == "assistant"]
        if not asst:
            continue
        c = str(asst[-1].get("content") or "")
        rc = str(asst[-1].get("reasoning_content") or "").strip()
        if "```svelte" in c and not rc and not any(m.get("role") == "tool" for m in msgs) and "```rust" not in c:
            sv_inst_indices.append(idx)
    rng.shuffle(sv_inst_indices)
    drop_sv_inst = set(sv_inst_indices[:160])
    v12_train = [r for i, r in enumerate(v12_train) if i not in drop_sv_inst]
    print(f"[swap] Replaced {len(drop_sv_inst)} instruct-only Svelte rows (kept {len(sv_inst_indices)-len(drop_sv_inst)} for no_think_t0); base now {len(v12_train)}", flush=True)

    # Track seen prompts, code hashes, and reasoning_content across train+valid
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

    eval_sets = corpus11_mod.load_eval_ngram_sets()

    def is_eval_clean(row: dict[str, Any]) -> bool:
        hits = corpus11_mod.scan_eval_contamination([row], eval_sets, msg_key="messages")
        return sum(len(v) if isinstance(v, list) else int(v) for v in hits.values()) == 0

    def is_hygiene_ok(row: dict[str, Any], *, min_rc: int = 300) -> bool:
        if row_has_poison(row):
            return False
        u = first_user_text(row)
        if not u:
            return False
        uh = hashlib.sha256(norm(u).encode("utf-8")).hexdigest()
        if uh in seen_prompts:
            return False
        ch = first_code_hash(row)
        if ch and ch in seen_codes:
            return False
        for m in row.get("messages", []):
            if m.get("role") == "assistant":
                rc = (m.get("reasoning_content") or "").strip()
                if len(rc) < min_rc:
                    return False
                if LEGACY_HEADER_RE.search(rc):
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

    # 2. Harvest net-new EMPTY-SYSTEM-PROMPT full-<think> Svelte 5.61 rows from Bank (target: +180 train, +16 valid)
    sv_cands = []
    for ln in (BANK_GOLD / "svelte5-sveltekit/records.jsonl").open(encoding="utf-8"):
        r = json.loads(ln)
        msgs = r.get("messages") or []
        if any(m.get("role") == "system" and str(m.get("content") or "").strip() for m in msgs):
            continue
        if any(m.get("role") == "tool" for m in msgs):
            continue
        asst = [m for m in msgs if m.get("role") == "assistant"]
        if len(asst) != 1:
            continue
        c = str(asst[0].get("content") or "")
        if "```svelte" not in c or "```rust" in c or LEGACY_BAN_RE.search(c):
            continue
        row = {
            "id": f"v3bank_sv5_{len(sv_cands)+1:04d}",
            "pillar": "svelte5_core",
            "pool": "v3bank_svelte5_0warn_nosys",
            "mode": "think",
            "messages": msgs,
        }
        if is_hygiene_ok(row, min_rc=300):
            sv_cands.append(row)
    rng.shuffle(sv_cands)
    print(f"[bank] Gating {min(320, len(sv_cands))} net-new empty-sys full-CoT Svelte 5 candidates with live svelte@5.61.0 + tsc@7.1.1-rc...", flush=True)
    sv_verified, sv_stats = corpus12_mod.gate_svelte_and_ts_v12(sv_cands[:320])
    sv_train_add = sv_verified[:180]
    sv_valid_add = sv_verified[180:196]
    for r in sv_train_add + sv_valid_add:
        mark_seen(r)
    print(f"[bank] Svelte 5 empty-sys 0-warn verified: {len(sv_verified)} -> +{len(sv_train_add)} train, +{len(sv_valid_add)} valid", flush=True)

    # 3. Harvest Bank Ship-Auditor PASS + FAIL rows ONLY (ZERO excess ESCALATE rows!)
    # Prioritize single-file Release Audit PASS rows first, then clean verified PASS rows
    aud_single_pass, aud_diff_pass, aud_fail = [], [], []
    for ln in (BANK_GOLD / "code-review-auditor/records.jsonl").open(encoding="utf-8"):
        r = json.loads(ln)
        u = first_user_text(r)
        if VERDICT_LEAK_RE.search(u):
            continue
        msgs = r.get("messages") or []
        asst_list = [m for m in msgs if m.get("role") == "assistant"]
        if len(asst_list) != 1:
            continue
        raw_content = str(asst_list[-1].get("content", ""))
        obj, err = extract_auditor_json_object(raw_content)
        if err or not obj or validate_auditor_response(obj):
            continue
        verdict = obj["verdict"]
        if verdict == "ESCALATE":
            continue  # DO NOT inflate ESCALATE (v2_bank's +30 ESCALATE caused 4x escalation over-prediction!)
        g_case = {
            "id": "v3bank_aud_check",
            "split": "contrastive",
            "domain": "audit_bugfix",
            "expected_verdict": verdict,
            "allowed_escalation_reasons": None,
            "messages": msgs[:-1],
        }
        if not grade_prediction(g_case, raw_content).get("passed"):
            continue
        row = {
            "id": f"v3bank_aud_{verdict.lower()}_{len(aud_single_pass)+len(aud_diff_pass)+len(aud_fail)+1:04d}",
            "pillar": "ship_auditor",
            "pool": "v3bank_ship_auditor",
            "mode": "think",
            "verdict": verdict,
            "messages": msgs,
        }
        if not is_hygiene_ok(row, min_rc=300):
            continue
        if verdict == "PASS":
            if "```diff" in u or "--- a/" in u:
                aud_diff_pass.append(row)
            else:
                aud_single_pass.append(row)
        elif verdict == "FAIL":
            aud_fail.append(row)
    rng.shuffle(aud_single_pass)
    rng.shuffle(aud_diff_pass)
    rng.shuffle(aud_fail)
    # Add ALL single-file PASS + fill up to 60 PASS total, plus 25 verified FAIL (0 ESCALATE)
    pass_pool = aud_single_pass + aud_diff_pass
    aud_train_add = pass_pool[:60] + aud_fail[:25]
    aud_valid_add = pass_pool[60:66] + aud_fail[25:29]
    for r in aud_train_add + aud_valid_add:
        mark_seen(r)
    print(
        f"[bank] Ship-Auditor verified (0 ESCALATE added): single_file_PASS={len(aud_single_pass)}, "
        f"diff_PASS={len(aud_diff_pass)}, FAIL={len(aud_fail)} -> +{len(aud_train_add)} train, +{len(aud_valid_add)} valid",
        flush=True,
    )

    # 4. Harvest net-new Bank Rust 2024 rows (100% live cargo test --offline verified;
    #    v1.2 already has 84/84 unique manifest-verified WASM32+Svelte5 rows)
    rust_raw = []
    for dom, pillar, pool in (
        ("rust-backend", "rust_2024", "v3bank_rust2024"),
    ):
        for ln in (BANK_GOLD / dom / "records.jsonl").open(encoding="utf-8"):
            r = json.loads(ln)
            msgs = r.get("messages") or []
            asst = [m for m in msgs if m.get("role") == "assistant"]
            if len(asst) != 1 or "```rust" not in str(asst[0].get("content") or ""):
                continue
            if "wasm_bindgen" in str(asst[0].get("content") or ""):
                continue
            row = {
                "id": f"{pool}_{len(rust_raw)+1:04d}",
                "pillar": pillar,
                "pool": pool,
                "mode": "think",
                "messages": msgs,
            }
            if is_hygiene_ok(row, min_rc=300):
                rust_raw.append(row)
    rng.shuffle(rust_raw)
    print(f"[bank] Gating {min(160, len(rust_raw))} net-new Bank Rust/WASM rows with exact gate_rust_and_wasm_v12...", flush=True)
    rust_verified, _ = corpus12_mod.gate_rust_and_wasm_v12(rust_raw[:160])
    n_rv = max(1, int(len(rust_verified) * 0.08)) if len(rust_verified) > 10 else 0
    rust_valid_add = rust_verified[:n_rv]
    rust_train_add = rust_verified[n_rv:]
    for r in rust_train_add + rust_valid_add:
        mark_seen(r)
    print(f"[bank] Rust/WASM cargo-verified: {len(rust_verified)} -> +{len(rust_train_add)} train, +{len(rust_valid_add)} valid", flush=True)

    # 5. Harvest net-new CDP Playwright/Vitest + DB/Auth rows (keep v2's v19 gains!)
    extra_train, extra_valid = [], []
    for dom, pillar, pool, tr_cap, va_cap in (
        ("testing-playwright-vitest", "playwright_e2e", "v3bank_cdp_test", 25, 3),
        ("database-auth-backend", "sveltekit35_ts", "v3bank_db_auth", 25, 3),
    ):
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
            if is_hygiene_ok(row, min_rc=300):
                cands.append(row)
        rng.shuffle(cands)
        tr_pick = cands[:tr_cap]
        va_pick = cands[tr_cap : tr_cap + va_cap]
        for r in tr_pick + va_pick:
            mark_seen(r)
        extra_train.extend(tr_pick)
        extra_valid.extend(va_pick)
    extra_train, _ = corpus12_mod.gate_svelte_and_ts_v12(extra_train)
    extra_valid, _ = corpus12_mod.gate_svelte_and_ts_v12(extra_valid)
    print(f"[bank] Post-gate CDP + DB/Auth: train={len(extra_train)}, valid={len(extra_valid)}", flush=True)

    # 6. Assemble & normalize tool_calls
    final_train = [normalize_tool_calls(r) for r in (v12_train + sv_train_add + aud_train_add + rust_train_add + extra_train)]
    final_valid = [normalize_tool_calls(r) for r in (v12_valid + sv_valid_add + aud_valid_add + rust_valid_add + extra_valid)]
    rng.shuffle(final_train)

    for fn, rows in (("sft_train.jsonl", final_train), ("sft_valid.jsonl", final_valid)):
        p = OUT_DIR / fn
        with p.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")

    rlvr_link = OUT_DIR / "rlvr_prompts.jsonl"
    if not rlvr_link.exists():
        rlvr_link.symlink_to("../sakae_small_v1_2/rlvr_prompts.jsonl")

    print(f"[DONE] Wrote sft_train={len(final_train)}, sft_valid={len(final_valid)} to {OUT_DIR}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
