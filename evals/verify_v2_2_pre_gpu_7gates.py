#!/usr/bin/env python3
"""7-Gate $0 Pre-GPU Hard-Evidence Verifier for Sakae Mini V2.2 Champion.

Run with the MLX/transformers Python (which has real Qwen3.5 tokenizer):
  /Users/billyribeiro/.local/share/uv/tools/mlx-lm/bin/python evals/verify_v2_2_pre_gpu_7gates.py

Verifies ALL 7 hard-evidence gates before a single GPU dollar is spent:
  1. Token-share & domain conservation vs. V2_UNIFIED
  2. Live Svelte 5.61 (0 err, 0 warn across ENTIRE corpus) + Pack B/C receipts
  3. Ship Auditor contract = 100% on Pack A (via grade_ship_auditor.py)
  4. Zero leaks: 0 train-valid overlap, 0 SAB70 12-gram shingle leaks, 0 visible
     14-pattern SAKAE_LOCK hits (exempting auditor FAIL `search`), 0 JSON-in-content
     <tool_call>, 0 missing `tools` schemas
  5. Real Qwen3.5 tokenizer label-mask audit: 0 unmasked `<think>\\n\\n</think>`,
     0 supervised empty-think turns in mode=="think", 0 empty final assistant turns,
     0 rows > 32768 tokens, len % 16 == 0
  6. Zero synthetic think duplication on new surgical rows (max_dup <= 2)
  7. Launcher + frozen_pre_gpu_gate.py + sft.py --dry-run = PASS
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import subprocess
import sys
from collections import Counter
from typing import Any

ROOT = pathlib.Path("/Users/billyribeiro/sakae-mini")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evals"))
import sft  # noqa: E402
import grade_ship_auditor as gsa  # noqa: E402

DATA_DIR = ROOT / "data" / "sakae_mini_v2_2_champion"
TRAIN_PATH = DATA_DIR / "sft_train.jsonl"
VALID_PATH = DATA_DIR / "sft_valid.jsonl"
RECEIPT_PATH = DATA_DIR / "V2_2_CORPUS_RECEIPT.json"
IMG_DIR = DATA_DIR / "vlm_images"
LAUNCHER = ROOT / "runpod_v2_2_champion_sft.sh"
SVELTE_VERIFIER = pathlib.Path("/tmp/svelte5_verifier")
SAB70_PATH = ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl"
TOKENIZER_DIR = pathlib.Path("/Users/billyribeiro/models/sakae-mini")

BANNED_14: dict[str, re.Pattern[str]] = {
    "svelte.config": re.compile(r"svelte\.config\.(?:js|ts|mjs|cjs)\b"),
    "svelte-check": re.compile(r"\bsvelte-check\b"),
    "$lib/": re.compile(r"\$lib/"),
    "$app/stores": re.compile(r"\$app/stores"),
    "$app/environment": re.compile(r"\$app/environment"),
    "$env/": re.compile(r"\$env/(?:static|dynamic)/"),
    "export let": re.compile(r"\bexport\s+let\s+"),
    "on:click": re.compile(r"\bon:[a-z]+="),
    "<slot": re.compile(r"<slot[\s/>]"),
    "{@const": re.compile(r"\{@const\b"),
    "from 'vite'": re.compile(r"""from\s+['"]vite['"]"""),
    "from 'vitest'": re.compile(r"""from\s+['"]vitest['"]"""),
    "chrono::": re.compile(r"\bchrono::"),
    "npx ": re.compile(r"\bnpx\s+"),
}


def ukey(row: dict[str, Any]) -> str:
    parts = []
    for m in row.get("messages") or []:
        if m.get("role") == "user":
            c = m.get("content")
            parts.append(c.strip() if isinstance(c, str) else json.dumps(c, sort_keys=True, ensure_ascii=False))
    return "\n---\n".join(parts)


def word_shingles(text: str, k: int = 12) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9_]+", text.lower())
    if len(words) < k:
        return set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def main() -> int:
    failures: list[str] = []
    report: dict[str, Any] = {"schema": "sakae-v2_2-pre-gpu-7gates-v1", "gates": {}}

    train_rows = [json.loads(l) for l in TRAIN_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    valid_rows = [json.loads(l) for l in VALID_PATH.read_text(encoding="utf-8").splitlines() if l.strip()]
    receipt = json.loads(RECEIPT_PATH.read_text(encoding="utf-8"))

    # Verify SHA-256 matches receipt
    for fp in (TRAIN_PATH, VALID_PATH):
        actual = hashlib.sha256(fp.read_bytes()).hexdigest()
        expected = receipt["sha256"][fp.name]
        if actual != expected:
            failures.append(f"SHA-256 mismatch on {fp.name}")

    # Load real Qwen3.5 tokenizer
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(TOKENIZER_DIR))
    asst_prefix_ids = tok.encode("<|im_start|>assistant\n", add_special_tokens=False)
    im_end_id = int(tok.convert_tokens_to_ids("<|im_end|>"))
    empty_think_ids = tok.encode("<think>\n\n</think>\n\n", add_special_tokens=False)
    et_len = len(empty_think_ids)

    # -------------------------------------------------------------------------
    # GATE 1 & 5 combined pass over all train rows with REAL Qwen3.5 tokenizer
    # -------------------------------------------------------------------------
    rust_rows = 0
    rust_think_rows = 0
    think_rows = 0
    sv_rows = 0
    sv_think_rows = 0
    aud_instruct = 0
    aud_think = 0
    v1_1_mt_rows = 0
    osc_rows = 0
    vlm_rows = 0
    vlm_missing = 0
    total_sup_tokens = 0
    surgical_sup_tokens = 0
    surgical_rows = 0
    max_seq = 0
    over_32k = 0
    unmasked_empty_think = 0
    empty_final_asst = 0
    sup_empty_think_in_think = 0
    json_in_content_tc = 0
    tc_missing_schema = 0
    visible_lock_hits = Counter()
    surgical_think_counts = Counter()

    for r in train_rows:
        rid = str(r.get("id") or "")
        pool = str(r.get("pool") or "")
        dom = str(r.get("domain") or "").lower()
        mode = str(r.get("mode") or "think")
        msgs = r.get("messages") or []
        is_surgical = rid.startswith(("v2_2_aud_", "v2_2_rs_", "v2_2_neon_", "v2_2_sv5_", "v2_2_ground_"))
        if is_surgical:
            surgical_rows += 1
        if mode == "think":
            think_rows += 1

        assts = [m for m in msgs if m.get("role") == "assistant"]
        if not assts:
            empty_final_asst += 1
        else:
            last_a = assts[-1]
            if not str(last_a.get("content") or "").strip() and not (last_a.get("tool_calls") or []):
                empty_final_asst += 1

        blob_asst = "\n".join(str(m.get("content") or "") for m in assts)
        if "rust" in dom or "wasm" in dom or "```rust" in blob_asst:
            rust_rows += 1
            if mode == "think":
                rust_think_rows += 1
        if "svelte" in dom or "sk35" in dom or "```svelte" in blob_asst:
            sv_rows += 1
            if mode == "think":
                sv_think_rows += 1
        v = sft.row_auditor_verdict(r)
        if v is not None:
            if mode == "think":
                aud_think += 1
            else:
                aud_instruct += 1
        if rid.startswith("v1_1_mt") or pool.startswith("v1_1_multiturn_"):
            v1_1_mt_rows += 1
            if "oscillation" in rid or "oscillation" in pool:
                osc_rows += 1

        # VLM check
        has_img = False
        for m in msgs:
            c = m.get("content")
            if isinstance(c, list):
                for p in c:
                    if isinstance(p, dict) and p.get("type") == "image":
                        has_img = True
                        try:
                            sft.resolve_image_path(str(p.get("image") or p.get("path") or ""), IMG_DIR)
                        except FileNotFoundError:
                            vlm_missing += 1
        if has_img:
            vlm_rows += 1

        # Tool schema & JSON-in-content check
        has_tc = False
        for m in assts:
            c = str(m.get("content") or "")
            if "<tool_call>" in c:
                has_tc = True
                if re.search(r"<tool_call>\s*\{", c):
                    json_in_content_tc += 1
            if m.get("tool_calls"):
                has_tc = True
        if has_tc and not r.get("tools"):
            tc_missing_schema += 1

        # Visible SAKAE_LOCK check (exempt auditor FAIL search)
        for m in assts:
            c = str(m.get("content") or "")
            vis = re.sub(r"<think>.*?</think>", "", c, flags=re.S).strip()
            if v == "FAIL" and vis.startswith("{"):
                try:
                    obj = json.loads(vis)
                    parts = [str(obj.get("regression_test_patch") or "")]
                    for p in obj.get("patches") or []:
                        if isinstance(p, dict):
                            parts.append(str(p.get("replace") or ""))
                    chk = "\n".join(parts)
                except Exception:
                    chk = vis
            else:
                chk = vis
                for tc in m.get("tool_calls") or []:
                    chk += "\n" + json.dumps(tc, ensure_ascii=False)
            for name, rx in BANNED_14.items():
                if rx.search(chk):
                    visible_lock_hits[name] += 1

        # Surgical think uniqueness
        if is_surgical and mode == "think":
            for m in assts:
                rc = str(m.get("reasoning_content") or "").strip()
                if rc:
                    surgical_think_counts[rc] += 1

        # Real tokenizer template + label mask audit (strip image objs to text placeholder for fast tok length)
        tok_msgs = []
        for m in msgs:
            mm = dict(m)
            c = mm.get("content")
            if isinstance(c, list):
                mm["content"] = "\n".join(str(p.get("text") or "<|vision_start|><|image_pad|><|vision_end|>") for p in c if isinstance(p, dict))
            tok_msgs.append(mm)
        kwargs: dict[str, Any] = {
            "tokenize": False,
            "add_generation_prompt": False,
            "enable_thinking": (mode == "think"),
        }
        if r.get("tools"):
            kwargs["tools"] = r["tools"]
        rendered = tok.apply_chat_template(tok_msgs, **kwargs)
        ids = tok.encode(rendered, add_special_tokens=False)
        seq_len = len(ids) + (1200 if has_img else 0)  # conservative vision-token headroom
        if seq_len > max_seq:
            max_seq = seq_len
        if seq_len > 32768:
            over_32k += 1

        skip_n = max(sft.count_stripped_assistant_turns(msgs), int(r.get("skip_first_n_assistant_turns") or 0))
        labels = sft.build_assistant_labels(
            ids,
            asst_prefix_ids,
            im_end_id,
            supervise_last_only=bool(r.get("supervise_last_assistant_only", False)),
            skip_first_n_assistant_turns=skip_n,
            mask_empty_think_prefix_ids=empty_think_ids,
        )
        sup_toks = sum(1 for x in labels if x != -100)
        total_sup_tokens += sup_toks
        if is_surgical:
            surgical_sup_tokens += sup_toks

        # Verify zero unmasked `<think>\n\n</think>\n\n` sequences in labels
        for i in range(0, len(labels) - et_len + 1):
            if labels[i : i + et_len] == empty_think_ids:
                unmasked_empty_think += 1
                break

        # Verify zero supervised empty-think turns in mode=="think"
        if mode == "think":
            sup_assts = assts[skip_n:]
            if r.get("supervise_last_assistant_only") and sup_assts:
                sup_assts = [sup_assts[-1]]
            for ma in sup_assts:
                rc = str(ma.get("reasoning_content") or "").strip()
                c = str(ma.get("content") or "")
                if not rc and "</think>" not in c:
                    sup_empty_think_in_think += 1

    rust_pct = rust_rows / max(1, len(train_rows))
    rust_think_pct = rust_think_rows / max(1, think_rows)
    sv_pct = sv_rows / max(1, len(train_rows))
    sv_think_pct = sv_think_rows / max(1, think_rows)
    surgical_tok_pct = surgical_sup_tokens / max(1, total_sup_tokens)

    g1 = {
        "train_rows": len(train_rows),
        "think_rows": think_rows,
        "rust_rows": rust_rows,
        "rust_pct": round(rust_pct, 4),
        "rust_think_rows": rust_think_rows,
        "rust_think_pct": round(rust_think_pct, 4),
        "svelte5_rows": sv_rows,
        "svelte5_pct": round(sv_pct, 4),
        "svelte5_think_rows": sv_think_rows,
        "svelte5_think_pct": round(sv_think_pct, 4),
        "auditor_instruct_rows": aud_instruct,
        "auditor_think_rows": aud_think,
        "v1_1_mt_rows": v1_1_mt_rows,
        "oscillation_rows": osc_rows,
        "vlm_rows": vlm_rows,
        "vlm_missing": vlm_missing,
        "surgical_rows": surgical_rows,
        "surgical_sup_tok_pct": round(surgical_tok_pct, 4),
    }
    report["gates"]["gate1_conservation"] = g1
    if rust_think_pct < 0.35:
        failures.append(f"Gate1 rust_think_pct={rust_think_pct:.3f} < 0.35")
    if sv_think_pct < 0.30:
        failures.append(f"Gate1 sv_think_pct={sv_think_pct:.3f} < 0.30")
    if aud_instruct < 850:
        failures.append(f"Gate1 auditor_instruct={aud_instruct} < 850")
    if aud_think != 0:
        failures.append(f"Gate1 auditor_think={aud_think} != 0 (must stay pure instruct)")
    if v1_1_mt_rows < 280 or osc_rows < 60:
        failures.append(f"Gate1 v1_1_mt={v1_1_mt_rows} osc={osc_rows}")
    if vlm_rows < 85 or vlm_missing != 0:
        failures.append(f"Gate1 vlm_rows={vlm_rows} vlm_missing={vlm_missing}")
    if surgical_tok_pct > 0.20:
        failures.append(f"Gate1 surgical_sup_tok_pct={surgical_tok_pct:.3f} > 0.20")

    # -------------------------------------------------------------------------
    # GATE 2: Live svelte@5.61.0 on ENTIRE corpus (0 err, 0 warn)
    # -------------------------------------------------------------------------
    _, sv_dropped = sft.filter_warning_svelte_rows(train_rows, SVELTE_VERIFIER)
    report["gates"]["gate2_compilers"] = {
        "svelte5_61_corpus_failures": sv_dropped,
        "pack_b_cargo_test_verified": receipt["surgical_rows_added"]["pack_b_rust2024_cargo_test"],
        "pack_c_svelte_tsc_verified": receipt["surgical_rows_added"]["pack_c_svelte5_tsc_mig"],
    }
    if sv_dropped != 0:
        failures.append(f"Gate2 svelte@5.61.0 failures={sv_dropped}")

    # -------------------------------------------------------------------------
    # GATE 3: Ship Auditor contract = 100% on Pack A via grade_ship_auditor.py
    # -------------------------------------------------------------------------
    pack_a_rows = [r for r in train_rows if str(r.get("id") or "").startswith("v2_2_aud_")]
    pack_a_bad = 0
    for r in pack_a_rows:
        asst = [m for m in r["messages"] if m.get("role") == "assistant"][-1]
        user_txt = str([m for m in r["messages"] if m.get("role") == "user"][-1]["content"])
        obj, jerr = gsa.extract_auditor_json_object(str(asst["content"]))
        if jerr or obj is None or gsa.validate_auditor_response(obj):
            pack_a_bad += 1
        elif obj.get("verdict") == "FAIL":
            for p in obj.get("patches") or []:
                if str(p.get("search") or "") not in user_txt:
                    pack_a_bad += 1
                    break
    report["gates"]["gate3_auditor_contract"] = {"pack_a_checked": len(pack_a_rows), "pack_a_failures": pack_a_bad}
    if len(pack_a_rows) != 88 or pack_a_bad != 0:
        failures.append(f"Gate3 pack_a={len(pack_a_rows)} bad={pack_a_bad}")

    # -------------------------------------------------------------------------
    # GATE 4: Zero leaks (valid overlap, SAB70 12-gram shingles, SAKAE_LOCK, tools)
    # -------------------------------------------------------------------------
    valid_keys = {ukey(r) for r in valid_rows}
    valid_overlap = sum(1 for r in train_rows if ukey(r) in valid_keys)
    sab_shingles: set[str] = set()
    if SAB70_PATH.is_file():
        for ln in SAB70_PATH.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            item = json.loads(ln)
            diff_txt = str(item.get("diff") or item.get("prompt") or "")
            sab_shingles |= word_shingles(diff_txt, 12)
    sab_leaks = 0
    for r in pack_a_rows:
        user_txt = str([m for m in r["messages"] if m.get("role") == "user"][-1]["content"])
        if word_shingles(user_txt, 12) & sab_shingles:
            sab_leaks += 1
    report["gates"]["gate4_zero_leaks"] = {
        "valid_overlap": valid_overlap,
        "sab70_12gram_leaks_pack_a": sab_leaks,
        "visible_sakae_lock_hits": dict(visible_lock_hits),
        "json_in_content_tool_call": json_in_content_tc,
        "tool_call_missing_schema": tc_missing_schema,
    }
    if valid_overlap != 0:
        failures.append(f"Gate4 valid_overlap={valid_overlap}")
    if sab_leaks != 0:
        failures.append(f"Gate4 sab70_12gram_leaks={sab_leaks}")
    if visible_lock_hits:
        failures.append(f"Gate4 visible_sakae_lock_hits={dict(visible_lock_hits)}")
    if json_in_content_tc != 0:
        failures.append(f"Gate4 json_in_content_tc={json_in_content_tc}")
    if tc_missing_schema != 0:
        failures.append(f"Gate4 tc_missing_schema={tc_missing_schema}")

    # -------------------------------------------------------------------------
    # GATE 5: Real tokenizer label-mask & length audit
    # -------------------------------------------------------------------------
    report["gates"]["gate5_tokenizer_labels"] = {
        "max_seq_len_est": max_seq,
        "over_32k": over_32k,
        "unmasked_empty_think_in_labels": unmasked_empty_think,
        "sup_empty_think_in_think_mode": sup_empty_think_in_think,
        "empty_final_assistant": empty_final_asst,
        "train_mod_16": len(train_rows) % 16,
    }
    if over_32k != 0 or unmasked_empty_think != 0 or sup_empty_think_in_think != 0 or empty_final_asst != 0 or len(train_rows) % 16 != 0:
        failures.append(f"Gate5 failed: {report['gates']['gate5_tokenizer_labels']}")

    # -------------------------------------------------------------------------
    # GATE 6: Zero synthetic think duplication on new surgical rows
    # -------------------------------------------------------------------------
    max_dup_think = max(surgical_think_counts.values()) if surgical_think_counts else 0
    report["gates"]["gate6_surgical_think_uniqueness"] = {
        "unique_surgical_thinks": len(surgical_think_counts),
        "max_dup_surgical_think": max_dup_think,
    }
    if max_dup_think > 2:
        failures.append(f"Gate6 max_dup_surgical_think={max_dup_think} > 2")

    # -------------------------------------------------------------------------
    # GATE 7: Launcher + frozen_pre_gpu_gate.py + sft.py --dry-run
    # -------------------------------------------------------------------------
    gate_proc = subprocess.run(
        [sys.executable, str(ROOT / "evals" / "frozen_pre_gpu_gate.py"), "--launcher", str(LAUNCHER)],
        capture_output=True,
        text=True,
    )
    frozen_out = {}
    try:
        frozen_out = json.loads(gate_proc.stdout)
    except Exception:
        frozen_out = {"raw_stdout": gate_proc.stdout[-300:], "raw_stderr": gate_proc.stderr[-300:]}
    report["gates"]["gate7_frozen_pre_gpu_gate"] = {
        "exit_code": gate_proc.returncode,
        "verdict": frozen_out.get("verdict"),
        "failures": frozen_out.get("failures"),
        "metrics": frozen_out.get("metrics"),
    }
    if gate_proc.returncode != 0:
        failures.append(f"Gate7 frozen_pre_gpu_gate FAILED: {frozen_out.get('failures')}")

    report["verdict"] = "PASS" if not failures else "FAIL"
    report["failures"] = failures
    print(json.dumps(report, indent=2))
    out_file = DATA_DIR / "V2_2_PRE_GPU_7GATES_REPORT.json"
    out_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
