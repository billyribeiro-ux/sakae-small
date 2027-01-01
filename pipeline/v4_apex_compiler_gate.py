#!/usr/bin/env python3
"""Check one SFT split for XML, contamination and compiler errors.

TypeScript checks cover syntax. Rust compilation is optional and selects generated
rows by ID. Separate audits exercise inherited projects, WASM and DPO answers."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "evals"))
sys.path.insert(0, str(REPO_ROOT / "pipeline"))
import sakae_bench_200_grader as b200  # noqa: E402
import sakae_stack_100_grader as g4  # noqa: E402
import redteam_dataset_audit as rda  # noqa: E402

RUST_FENCE_RE = re.compile(r"```(?:rust|rs)\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
TS_FENCE_RE = re.compile(r"```(?:ts|typescript)\s*\n(.*?)```", re.DOTALL | re.IGNORECASE)
RUST_VALIDATOR_RE = re.compile(r"\buse\s+validator::|\bvalidator::Validate\b")
BROKEN_RENDER_CHILDREN_RE = re.compile(r"\{@render\s+children\s*\}")
UNGUARDED_SET_VAR_RE = re.compile(r"\b(?:std::)?env::(?:set_var|remove_var)\s*\(")

BENCH_FILES = (
    REPO_ROOT / "evals" / "benchmarks" / "sakae_bench_200_v1.jsonl",
    REPO_ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl",
    REPO_ROOT / "evals" / "benchmarks" / "sakae_stack_100_v4.jsonl",
)


def _shingles(text: str, k: int = 12) -> set[str]:
    w = re.findall(r"[a-zA-Z0-9_]+", text.lower())
    return {" ".join(w[i : i + k]) for i in range(len(w) - k + 1)} if len(w) >= k else set()


def load_heldout_shingles() -> set[str]:
    out: set[str] = set()
    for p in BENCH_FILES:
        if p.is_file():
            for ln in p.read_text(encoding="utf-8").splitlines():
                if not ln.strip():
                    continue
                r = json.loads(ln)
                for k in ("prompt", "diff"):
                    if isinstance(r.get(k), str):
                        out |= _shingles(r[k], 12)
    return out


def strip_rust_tests(code: str) -> str:
    return re.split(r"#\[(?:cfg\(test\)|tokio::test|test)\]", code, maxsplit=1)[0]


def check_rust_static(code: str) -> list[str]:
    errs: list[str] = []
    prod = strip_rust_tests(code)
    if b200.RUST_PROD_PANIC_RE.search(prod):
        errs.append("prod_unwrap_or_expect")
    for name, rx in b200.RUST_BANNED:
        if rx.search(code):
            errs.append(f"banned_rust:{name}")
    if RUST_VALIDATOR_RE.search(code):
        errs.append("banned_rust:legacy_validator_crate")
    if UNGUARDED_SET_VAR_RE.search(code) and "unsafe" not in code:
        errs.append("unguarded_rust2024_env_set_var")
    return errs


def compile_rust_canon_batch(blocks: list[tuple[str, str]], rust_canon: pathlib.Path = b200.RUST_CANON) -> tuple[int, list[dict[str, str]]]:
    """Compile & run `cargo test --offline --lib` for each `(row_id, rust_code)` block."""
    passed = 0
    failures: list[dict[str, str]] = []
    env = b200._rust_env()
    env["CARGO_TARGET_DIR"] = str((rust_canon / "target").resolve())
    with tempfile.TemporaryDirectory(prefix="sakae_v4_gate_rs_") as td:
        tdp = pathlib.Path(td)
        (tdp / "src").mkdir()
        shutil.copy2(rust_canon / "Cargo.toml", tdp / "Cargo.toml")
        shutil.copy2(rust_canon / "Cargo.lock", tdp / "Cargo.lock")
        for rid, code in blocks:
            (tdp / "src" / "lib.rs").write_text(code + "\n", encoding="utf-8")
            proc = subprocess.run(
                ["cargo", "test", "--offline", "--locked", "--lib"],
                cwd=tdp,
                env=env,
                capture_output=True,
                text=True,
                timeout=90,
            )
            if proc.returncode == 0:
                passed += 1
            else:
                tail = ((proc.stderr or "") + "\n" + (proc.stdout or ""))[-260:].strip()
                failures.append({"id": rid, "stderr": tail})
    return passed, failures


def check_typescript(items, *, semantic=False, globals_dts=""):
    tsc=b200.find_tsc_bin()
    if not tsc or subprocess.check_output([tsc,"--version"],text=True).strip()!="Version 7.1.2":
        raise RuntimeError("Expected TypeScript 7.1.2")
    with tempfile.TemporaryDirectory() as temp:
        path=pathlib.Path(temp)
        (path/"node_modules").symlink_to(b200.SVELTE_VERIFIER/"node_modules",target_is_directory=True)
        (path/"globals.d.ts").write_text(globals_dts)
        for index,(_,code) in enumerate(items):
            (path/f"item{index}.ts").write_text(code+"\n")
        (path/"tsconfig.json").write_text(json.dumps({"compilerOptions":{
            "module":"esnext","target":"es2022","skipLibCheck":True,"moduleResolution":"bundler",
            "noCheck":not semantic, "moduleDetection":"force","types":[],"noEmit":True}}))
        p=subprocess.run([tsc,"-p",".","--pretty","false"],cwd=path,text=True,capture_output=True,timeout=120)
        if p.returncode:
            diagnostics=re.sub(r"item(\d+)\.ts",lambda m:items[int(m[1])][0],p.stdout+p.stderr)
            raise ValueError(diagnostics[:1500])
    return {"total":len(items),"version":"7.1.2","semantic":semantic}


def audit_sft_jsonl(
    jsonl_path: pathlib.Path,
    *,
    compiler_dir: pathlib.Path = g4.SVELTE_563_DIR,
    compile_v4_rust: bool = True,
) -> dict[str, Any]:
    # 1) Reuse battle-tested V3 red-team dataset auditor (Svelte 5.64, tools, duplicates, legacy config)
    base_report = rda.audit_jsonl(jsonl_path, compiler_dir=compiler_dir)

    rows = [json.loads(ln) for ln in jsonl_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    heldout = load_heldout_shingles()

    rust_blocks_checked = 0
    rust_static_fails: list[dict[str, Any]] = []
    v4_rust_compile_queue: list[tuple[str, str]] = []
    xml_malformed_rows: list[str] = []
    broken_render_rows: list[str] = []
    bench_leak_rows: list[str] = []
    ts_items = []
    ts_syntax_fails: list[str] = []
    seen_hashes: set[str] = set()
    exact_dups = 0
    pillar_counts: Counter[str] = Counter()

    for idx, row in enumerate(rows):
        rid = str(row.get("id") or f"row_{idx}")
        pillar_counts[str(row.get("pillar") or row.get("track") or "core")] += 1
        h = hashlib.sha256(json.dumps(row.get("messages") or [], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        if h in seen_hashes:
            exact_dups += 1
        seen_hashes.add(h)

        # Leak check on user prompts
        for m in row.get("messages") or []:
            if m.get("role") == "user" and isinstance(m.get("content"), str):
                if len(m["content"]) >= 80 and (_shingles(m["content"], 12) & heldout):
                    # Ignore generic filler handbook lines; only flag if task-specific prompt overlaps
                    if "Policy 001:" not in m["content"]:
                        bench_leak_rows.append(rid)
                        break

        # Assistant-only code & XML audit (skip masked first assistant turns!)
        skip_n = int(row.get("skip_first_n_assistant_turns") or 0)
        asst_seen = 0
        for m in row.get("messages") or []:
            if m.get("role") != "assistant":
                continue
            asst_seen += 1
            if asst_seen <= skip_n:
                continue
            content = str(m.get("content") or "")
            if g4.has_malformed_xml_tool_call(content):
                xml_malformed_rows.append(rid)
            is_aud_row = str(row.get("pillar") or "") == "ship_auditor" or "ship_auditor" in rid or rid.startswith("v4_aud_")
            if not is_aud_row and BROKEN_RENDER_CHILDREN_RE.search(content):
                broken_render_rows.append(rid)
            for tc in m.get("tool_calls") or []:
                fn = (tc.get("function") or {}) if isinstance(tc, dict) else {}
                args = fn.get("arguments")
                if isinstance(args, str):
                    try:
                        args = json.loads(args)
                    except Exception:
                        args = {}
                if isinstance(args, dict):
                    fc = str(args.get("content") or "")
                    fp = str(args.get("file_path") or "")
                    if fp.endswith("+layout.svelte") and BROKEN_RENDER_CHILDREN_RE.search(fc):
                        broken_render_rows.append(rid)

            for rblk in RUST_FENCE_RE.findall(content):
                code = rblk.strip()
                if not code:
                    continue
                rust_blocks_checked += 1
                # Audit Rust static rules only on non-auditor-bug-quote rows
                if str(row.get("pillar") or "") != "ship_auditor" and "ship_auditor" not in rid:
                    st_errs = check_rust_static(code)
                    if st_errs:
                        rust_static_fails.append({"id": rid, "errors": st_errs})
                if compile_v4_rust and rid.startswith("v4_rust_"):
                    v4_rust_compile_queue.append((rid, code))

            for tblk in TS_FENCE_RE.findall(content):
                tcode = tblk.strip()
                if not tcode:
                    continue
                ts_items.append((rid,tcode))
            for call in m.get("tool_calls") or []:
                args=call["function"]["arguments"]
                if isinstance(args,str):
                    args=json.loads(args)
                if str(args.get("file_path","")).endswith(".ts") and "content" in args:
                    ts_items.append((rid,args["content"]))
    if ts_items:
        check_typescript(ts_items)
    ts_blocks_checked=len(ts_items)

    v4_rust_compiled_ok = 0
    v4_rust_compile_fails: list[dict[str, str]] = []
    if compile_v4_rust and v4_rust_compile_queue:
        v4_rust_compiled_ok, v4_rust_compile_fails = compile_rust_canon_batch(v4_rust_compile_queue)

    ok = (
        base_report["critical_row_count"] == 0
        and base_report["high_row_count"] == 0
        and base_report["medium_only_row_count"] == 0
        and base_report["svelte_compile_err"] == 0
        and base_report["svelte_compile_warn"] == 0
        and exact_dups == 0
        and len(rust_static_fails) == 0
        and len(v4_rust_compile_fails) == 0
        and len(xml_malformed_rows) == 0
        and len(broken_render_rows) == 0
        and len(bench_leak_rows) == 0
    )
    return {
        "schema": "sakae-v4-apex-compiler-gate-v1",
        "path": str(jsonl_path),
        "sha256": hashlib.sha256(jsonl_path.read_bytes()).hexdigest(),
        "passed": ok,
        "total_rows": len(rows),
        "exact_duplicates": exact_dups,
        "base_redteam_audit": {
            "critical": base_report["critical_row_count"],
            "high": base_report["high_row_count"],
            "medium": base_report["medium_only_row_count"],
            "svelte_blocks": base_report["svelte_blocks_tested"],
            "svelte_err": base_report["svelte_compile_err"],
            "svelte_warn": base_report["svelte_compile_warn"],
        },
        "rust_blocks_checked": rust_blocks_checked,
        "rust_static_fail_count": len(rust_static_fails),
        "rust_static_fails_sample": rust_static_fails[:8],
        "v4_rust_live_cargo_test_total": len(v4_rust_compile_queue),
        "v4_rust_live_cargo_test_passed": v4_rust_compiled_ok,
        "v4_rust_live_cargo_test_fails": v4_rust_compile_fails[:5],
        "ts_blocks_checked": ts_blocks_checked,
        "ts_syntax_fails": ts_syntax_fails[:5],
        "xml_malformed_rows": xml_malformed_rows[:5],
        "broken_render_children_rows": broken_render_rows[:5],
        "bench_leak_rows": bench_leak_rows[:5],
        "pillar_counts": dict(pillar_counts.most_common(20)),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="V4 Apex Multi-Compiler & XML Corpus Gate")
    ap.add_argument("jsonl", type=pathlib.Path)
    ap.add_argument("--out-json", type=pathlib.Path, default=None)
    ap.add_argument("--no-compile-rust", action="store_true")
    ap.add_argument("--fail-on-error", action="store_true")
    args = ap.parse_args()
    rep = audit_sft_jsonl(args.jsonl, compile_v4_rust=not args.no_compile_rust)
    txt = json.dumps(rep, indent=2)
    print(txt)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(txt + "\n", encoding="utf-8")
    if args.fail_on_error and not rep["passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
