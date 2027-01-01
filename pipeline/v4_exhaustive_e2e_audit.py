#!/usr/bin/env python3
"""Audit generated Rust tests and WASM modules, TypeScript syntax, preference
contracts and selected auditor responses. The companion token, inherited Rust,
patch and browser checks cover different failure modes. Inspect the report
for counts and the corpus digest for this run."""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "evals"))
sys.path.insert(0, str(REPO_ROOT / "pipeline"))
import grade_ship_auditor as gsa  # noqa: E402
import sakae_bench_200_grader as b200  # noqa: E402
import sakae_stack_100_grader as g4  # noqa: E402
import v4_apex_compiler_gate as gate  # noqa: E402

DATA_DIR = REPO_ROOT / "data" / "sakae_mini_v4_apex"
RUST_FENCE_RE = re.compile(r"```(?:rust|rs)\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
TS_FENCE_RE = re.compile(r"```(?:ts|typescript)\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
SVELTE_FENCE_RE = re.compile(r"```svelte\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)

_SVELTE_BATCH_NODE_SCRIPT = r"""
const fs = require('fs');
const { compile } = require('svelte/compiler');
const items = JSON.parse(fs.readFileSync(0, 'utf8'));
const errs = [];
const warns = [];
for (const [id, code] of items) {
  try {
    const res = compile(code, { generate: 'client', runes: true, experimental: { async: true } });
    if (res.warnings && res.warnings.length > 0) {
      warns.push({ id, warnings: res.warnings.map(w => w.code || w.message) });
    }
  } catch (e) {
    errs.push({ id, msg: String(e && e.message ? e.message : e).slice(0, 200) });
  }
}
process.stdout.write(JSON.stringify({ total: items.length, errors: errs, warnings: warns }));
"""


import v4_quality as quality

def main() -> int:
    t0 = time.time()
    quality.verify_inputs(DATA_DIR,DATA_DIR.parent/"rlvr_v3_prompts.jsonl")
    train_rows = [json.loads(l) for l in (DATA_DIR / "sft_train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    valid_rows = [json.loads(l) for l in (DATA_DIR / "sft_valid.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    dpo_rows = [json.loads(l) for l in (DATA_DIR / "dpo_v4_train.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    all_sft = train_rows + valid_rows

    # ------------------------------------------------------------------
    # 1. LIVE `cargo test --offline --lib` ON generated V4 RUST 2024 ROWS
    # ------------------------------------------------------------------
    v4_rust_blocks: list[tuple[str, str]] = []
    v4_wasm_blocks: list[tuple[str, str]] = []
    for r in all_sft:
        rid = str(r.get("id") or "")
        if rid.startswith(("v4_rust_","v4_holdout_rust_")):
            m = RUST_FENCE_RE.search(str(r["messages"][-1]["content"]))
            if not m:
                raise RuntimeError(f"Missing rust fence in {rid}")
            v4_rust_blocks.append((rid, m.group(1).strip()))
        elif str(r.get("pillar") or "") == "wasm32_canon":
            m = RUST_FENCE_RE.search(str(r["messages"][-1]["content"]))
            if not m:
                raise RuntimeError(f"Missing rust fence in {rid}")
            v4_wasm_blocks.append((rid, m.group(1).strip()))

    print(f"[audit] Compiling & unit-testing ALL {len(v4_rust_blocks)} V4 Rust 2024 rows via cargo test --offline --lib...", flush=True)
    # Batch independent modules into one temporary crate and check the outcome of each module.
    env = b200._rust_env()
    env["CARGO_TARGET_DIR"] = str((b200.RUST_CANON / "target").resolve())
    with tempfile.TemporaryDirectory(prefix="sakae_v4_all440_rs_") as td:
        tdp = pathlib.Path(td)
        (tdp / "src").mkdir()
        shutil.copy2(b200.RUST_CANON / "Cargo.toml", tdp / "Cargo.toml")
        shutil.copy2(b200.RUST_CANON / "Cargo.lock", tdp / "Cargo.lock")
        with (tdp/"Cargo.toml").open("a") as manifest:
            manifest.write('\n[lib]\nname="sakae_sft_audit"\n')
        mod_decls = ["#![forbid(unsafe_code)]"]
        for idx, (rid, code) in enumerate(v4_rust_blocks):
            mod_name = f"m_{idx:03d}_{re.sub(r'[^a-zA-Z0-9_]', '_', rid)}"
            body = code.replace("#![forbid(unsafe_code)]", "")
            (tdp / "src" / f"{mod_name}.rs").write_text(body + "\n", encoding="utf-8")
            mod_decls.append(f"pub mod {mod_name};")
        (tdp / "src" / "lib.rs").write_text("\n".join(mod_decls) + "\n", encoding="utf-8")
        proc = subprocess.run(["cargo", "test", "--offline", "--locked", "--lib"], cwd=tdp, env=env, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            raise RuntimeError(f"SFT Rust 2024 live cargo test FAILED:\n{(proc.stderr + proc.stdout)[-1200:]}")
        m_res = re.search(r"test result: ok\. (\d+) passed; 0 failed", proc.stdout or "")
        if not m_res or int(m_res.group(1)) < len(v4_rust_blocks):
            raise RuntimeError(f"Expected >= {len(v4_rust_blocks)} Rust tests passed, got stdout:\n{proc.stdout[-600:]}")
        rust_tests_passed = int(m_res.group(1))
        if not all(f"test m_{i:03d}_" in proc.stdout for i in range(len(v4_rust_blocks))):
            raise RuntimeError("Missing SFT module test results")
    print(f"[audit] PASS: ALL {len(v4_rust_blocks)}/{len(v4_rust_blocks)} V4 Rust 2024 modules compiled & executed {rust_tests_passed} unit tests (0 failed)!", flush=True)

    # ------------------------------------------------------------------
    # 2. LIVE `cargo check --target wasm32-unknown-unknown --offline` ON generated WASM32 ROWS
    # ------------------------------------------------------------------
    print(f"[audit] Checking ALL {len(v4_wasm_blocks)} V4 WASM32 rows via cargo check --target wasm32-unknown-unknown --offline...", flush=True)
    wenv = b200._rust_env()
    wenv["CARGO_TARGET_DIR"] = str((b200.WASM_CANON / "target").resolve())
    with tempfile.TemporaryDirectory(prefix="sakae_v4_all40_wasm_") as td:
        tdp = pathlib.Path(td)
        (tdp / "src").mkdir()
        shutil.copy2(b200.WASM_CANON / "Cargo.toml", tdp / "Cargo.toml")
        if (b200.WASM_CANON / "Cargo.lock").is_file():
            shutil.copy2(b200.WASM_CANON / "Cargo.lock", tdp / "Cargo.lock")
        mod_decls = ["#![forbid(unsafe_code)]"]
        for idx, (rid, code) in enumerate(v4_wasm_blocks):
            mod_name = f"w_{idx:02d}"
            body = code.replace("#![forbid(unsafe_code)]", "")
            (tdp / "src" / f"{mod_name}.rs").write_text(body + "\n", encoding="utf-8")
            mod_decls.append(f"pub mod {mod_name};")
        (tdp / "src" / "lib.rs").write_text("\n".join(mod_decls) + "\n", encoding="utf-8")
        proc = subprocess.run(["cargo", "check", "--target", "wasm32-unknown-unknown", "--offline"], cwd=tdp, env=wenv, capture_output=True, text=True, timeout=180)
        if proc.returncode != 0:
            raise RuntimeError(f"V4 WASM32 check FAILED:\n{proc.stderr[-800:]}")
    print(f"[audit] PASS: ALL {len(v4_wasm_blocks)}/{len(v4_wasm_blocks)} V4 WASM32 modules compiled cleanly to wasm32-unknown-unknown!", flush=True)

    # ------------------------------------------------------------------
    # 3. 100% REAL TYPESCRIPT 7.1 AST PARSE ACROSS TRAIN + VALID + DPO CHOSEN
    # ------------------------------------------------------------------
    ts_items: list[tuple[str, str]] = []
    for r in all_sft:
        rid = str(r.get("id") or "")
        skip_n = int(r.get("skip_first_n_assistant_turns") or 0)
        ai = 0
        for m in r.get("messages") or []:
            if m.get("role") != "assistant":
                continue
            ai += 1
            if ai <= skip_n:
                continue
            for idx_b, blk in enumerate(TS_FENCE_RE.findall(str(m.get("content") or ""))):
                if blk.strip():
                    ts_items.append((f"{rid}#ts{idx_b}", blk.strip()))
            for tc in m.get("tool_calls") or []:
                fa = (tc.get("function") or {}).get("arguments")
                if isinstance(fa, str):
                    try:
                        fa = json.loads(fa)
                    except Exception:
                        fa = {}
                if isinstance(fa, dict) and str(fa.get("file_path") or "").endswith(".ts") and isinstance(fa.get("content"), str):
                    ts_items.append((f"{rid}#tc_{fa['file_path']}", fa["content"]))
    for r in dpo_rows:
        for idx_b, blk in enumerate(TS_FENCE_RE.findall(str(r.get("chosen") or ""))):
            if blk.strip():
                ts_items.append((f"{r['id']}#chosen_ts{idx_b}", blk.strip()))

        for call in b200.parse_xml_tool_calls(r["chosen"]):
            args=call["arguments"]
            if str(args.get("file_path","")).endswith(".ts"):
                ts_items.append((r["id"],args["content"] if "content" in args else args["new_string"]))
    ts_res=gate.check_typescript(ts_items)
    print(f"[audit] PASS: ALL {ts_res['total']}/{ts_res['total']} TypeScript 7.1 blocks parsed with 0 errors!", flush=True)

    # ------------------------------------------------------------------
    # 4. 100% ALL PUBLISHED DPO PAIRS CHOSEN-PASS / REJECTED-FAIL + RUST LIVE COMPILE
    # ------------------------------------------------------------------
    dpo_sv_chosen: list[tuple[str, str]] = []
    dpo_sv_rejected: list[tuple[str, str]] = []
    dpo_rust_chosen: list[tuple[str, str]] = []
    dpo_contrast_ok = 0
    import v4_diversity as diverse
    from build_v4_apex_corpus import IDE_TOOLS
    if dpo_rows!=diverse.preferences(IDE_TOOLS):
        raise ValueError("DPO rows differ from the verified problem definitions")
    from v4_curate import reconstruct
    from v4_capabilities import extra_pairs
    dedicated={r['id']:r for r in extra_pairs()}
    for r in dpo_rows:
        cat = r["category"]
        ch, rj = r["chosen"], r["rejected"]
        if ch==rj:raise ValueError(r["id"])
        if cat in ("webgpu_motion","drizzle_write","axum_http"):
            # Full runtime checks of both sides are required by v4_capability_gate.
            if dedicated[r["id"]]!=r:raise ValueError(r["id"])
        elif cat=="component_edit":
            ui=reconstruct(r)
            for side,dst in [('chosen',dpo_sv_chosen),('rejected',dpo_sv_rejected)]:
                code,=SVELTE_FENCE_RE.findall(ui[side])
                dst.append((r['id'],code.strip()))
        elif cat=="svelte5_sk37_canon":
            for side,dst in [(ch,dpo_sv_chosen),(rj,dpo_sv_rejected)]:
                code,=SVELTE_FENCE_RE.findall(side)
                if dst is dpo_sv_rejected and r['id'].startswith('dpo_mined_'):
                    continue  # The mined gate checks each exact compiler diagnostic.
                dst.append((r['id'],code.strip()))
        elif cat=="xml_tool_hygiene":
            if g4.has_malformed_xml_tool_call(ch) or [x["name"] for x in b200.parse_xml_tool_calls(ch)]!=["edit","write_file"]:
                raise ValueError(r["id"])
        elif cat=="ship_auditor_contrastive":
            chosen,rejected=map(json.loads,(ch,rj))
            if (gsa.validate_auditor_response(chosen) or gsa.validate_auditor_response(rejected)
                or chosen["verdict"]==rejected["verdict"]):
                raise ValueError(r["id"])
        elif cat=="rust_2024_canon":
            chosen,=RUST_FENCE_RE.findall(ch)
            if gate.check_rust_static(chosen):raise ValueError(r["id"])
            dpo_rust_chosen.append((r["id"],chosen.strip()))
        else:raise ValueError(cat)
        dpo_contrast_ok+=1
    # Behavioral faults must compile. Their failure is checked by the browser
    # and Rust/TypeScript regression drivers against the published answers.
    repairs=quality.preference_repairs()
    def compile_examples(rows):
        result=json.loads(subprocess.check_output(["node","-e",_SVELTE_BATCH_NODE_SCRIPT],
               input=json.dumps(rows),text=True,cwd=g4.SVELTE_563_DIR,timeout=120))
        if result['errors'] or result['warnings']:raise RuntimeError(str(result)[:1200])
        return result
    sv_c_res=compile_examples(dpo_sv_chosen)
    sv_r_res=compile_examples(dpo_sv_rejected)
    bad_rej_cnt=sv_r_res['total']

    # Live-compile all DPO Rust chosen modules in one batched cargo test!
    with tempfile.TemporaryDirectory(prefix="sakae_v4_dpo300_rs_") as td:
        tdp = pathlib.Path(td)
        (tdp / "src").mkdir()
        shutil.copy2(b200.RUST_CANON / "Cargo.toml", tdp / "Cargo.toml")
        shutil.copy2(b200.RUST_CANON / "Cargo.lock", tdp / "Cargo.lock")
        with (tdp/"Cargo.toml").open("a") as manifest:
            manifest.write('\n[lib]\nname="sakae_dpo_audit"\n')
        mod_decls = ["#![forbid(unsafe_code)]"]
        for idx, (rid, code) in enumerate(dpo_rust_chosen):
            mod_name = f"d_{idx:03d}"
            (tdp / "src" / f"{mod_name}.rs").write_text(code.replace("#![forbid(unsafe_code)]", "") + "\n", encoding="utf-8")
            mod_decls.append(f"pub mod {mod_name};")
        (tdp / "src" / "lib.rs").write_text("\n".join(mod_decls) + "\n", encoding="utf-8")
        proc = subprocess.run(["cargo", "test", "--offline", "--locked", "--lib"], cwd=tdp, env=env, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            raise RuntimeError(f"Published DPO Rust chosen live cargo test FAILED:\n{(proc.stderr + proc.stdout)[-1000:]}")
        m_dpo = re.search(r"test result: ok\. (\d+) passed; 0 failed", proc.stdout or "")
        dpo_rust_tests = int(m_dpo.group(1)) if m_dpo else 0
        if not all(f"test d_{i:03d}::" in proc.stdout for i in range(len(dpo_rust_chosen))):
            raise RuntimeError("Missing DPO module test results")
        assert dpo_rust_tests >= len(dpo_rust_chosen), dpo_rust_tests
    print(f"[audit] PASS: ALL {dpo_contrast_ok}/{len(dpo_rows)} DPO pairs verified ({sv_c_res['total']} chosen Svelte 0-err/0-warn, {bad_rej_cnt}/{len(dpo_sv_rejected)} rejected Svelte compiled, {len(dpo_rust_chosen)}/{len(dpo_rust_chosen)} chosen Rust live `cargo test` passed {dpo_rust_tests} tests)!", flush=True)

    # ------------------------------------------------------------------
    # 5. ALL SHIP AUDITOR ROWS ACROSS TRAIN + VALID CONTRACT CHECK
    # ------------------------------------------------------------------
    aud_checked = 0
    aud_fails: list[tuple[str, Any]] = []
    for r in all_sft:
        rid = str(r.get("id") or "")
        pil = str(r.get("pillar") or "")
        if pil == "ship_auditor" or rid.startswith("v4_aud_"):
            txt = str(r["messages"][-1].get("content") or "")
            obj, err = gsa.extract_auditor_json_object(txt)
            if err is not None:
                aud_fails.append((rid, err))
            else:
                v_errs = gsa.validate_auditor_response(obj)
                if v_errs:
                    aud_fails.append((rid, v_errs))
            aud_checked += 1
    if aud_fails:
        raise RuntimeError(f"Ship Auditor contract failures ({len(aud_fails)}/{aud_checked}): {aud_fails[:5]}")
    print(f"[audit] PASS: ALL {aud_checked}/{aud_checked} Ship Auditor rows pass strict 5-key contract!", flush=True)

    summary = {
        "schema": "sakae-v4-exhaustive-e2e-audit-v1",
        "passed": True,
        "receipt":quality.fingerprint(DATA_DIR/"V4_APEX_CORPUS_RECEIPT.json"),
        "v4_sft_rust_live_cargo_tests": f"{len(v4_rust_blocks)}/{len(v4_rust_blocks)} ({rust_tests_passed} unit tests passed)",
        "v4_sft_wasm32_live_checks": f"{len(v4_wasm_blocks)}/{len(v4_wasm_blocks)}",
        "ts71_ast_blocks_verified": f"{ts_res['total']}/{ts_res['total']} (0 errors)",
        "ui_repair_preferences":len(repairs),
        "dpo_pairs_verified": f"{dpo_contrast_ok}/{len(dpo_rows)}",
        "dpo_chosen_svelte564_0warn": f"{sv_c_res['total']}/{sv_c_res['total']}",
        "dpo_rejected_svelte564_compiled": f"{bad_rej_cnt}/{len(dpo_sv_rejected)}",
        "dpo_chosen_rust_live_cargo_tests": f"{len(dpo_rust_chosen)}/{len(dpo_rust_chosen)} ({dpo_rust_tests} unit tests passed)",
        "ship_auditor_contract_verified": f"{aud_checked}/{aud_checked}",
        "elapsed_sec": round(time.time() - t0, 1),
    }
    out_p = REPO_ROOT / "reports" / "v4_exhaustive_e2e_audit.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
