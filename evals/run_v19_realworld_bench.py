#!/usr/bin/env python3
"""Automated, 100%-compiler-graded Real-World Production Benchmark for Sakae Small.

Grades ANY local MLX6 model on 8 unseen real-world tasks across the full stack using
REAL compilers (zero LLM judges, zero regex-only proxies):
  - Rust 2024 (3 tasks): `cargo test --offline --lib` against study_canon_2026_12_10/rust_2024_canon
  - Full-Stack Rust/WASM + Svelte 5 (1 task): `cargo check --target wasm32-unknown-unknown --offline`
    AND `svelte@5.61.0` (0 warnings) + `verify_svelte5_snippet`
  - SvelteKit 3.5.3 TS (2 tasks): `tsc@7.1.1-rc` (0 TS1xxx) + strict `$app/env`/`#lib/`/`$app/server` contract
  - Svelte 5.61 + Motion/Canvas (2 tasks): `svelte@5.61.0` (0 warnings) + `verify_svelte5_snippet`
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from evals.run_svelte5_probe_3seed import verify_svelte5_snippet

RUST_CANON = REPO_ROOT / "study_canon_2026_12_10/rust_2024_canon"
WASM_CANON = Path("/tmp/sakae_v19_wasm_canon")
SVELTE_COMPILER_JS = Path("/tmp/sakae_clean_v1_toolchain/web_sk35/node_modules/svelte/compiler")
TS_BIN = Path("/tmp/sakae_clean_v1_toolchain/web_sk35/node_modules/.bin/tsc")

FENCE_RE = re.compile(r"```([^\n]*)\n(.*?)```", re.DOTALL)
LEGACY_WEB_RE = re.compile(r"(from\s+['\"]svelte/store['\"]|\$lib/|\$app/environment|\$app/stores|export\s+let\s+\w+|on:click=|<slot\b)")

TASKS: list[dict[str, Any]] = [
    {
        "id": "rw_rust_axum_dashmap_semaphore",
        "kind": "rust_cargo_test",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `dashmap::DashMap`, `tokio::sync::Semaphore`, `jiff::Timestamp`, and `thiserror::Error`. "
            "Implement `POST /v1/ingest/{key}` that returns `429 Too Many Requests` when `try_acquire_owned` "
            "fails, `200 OK` on duplicate key, and `202 Accepted` on first receipt. Include a `#[tokio::test]` "
            "using `tower::ServiceExt::oneshot`. Output a single ```rust block."
        ),
    },
    {
        "id": "rw_rust_garde_uuidv7_jiff",
        "kind": "rust_cargo_test",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `garde::Validate`, `uuid::Uuid::now_v7()`, `jiff::{Timestamp, tz::TimeZone}`, and "
            "`thiserror::Error`. Implement `POST /v1/deployments` validating `service` (len 3..=40) and "
            "`replicas` (1..=32), returning `201 Created` or `422 Unprocessable Entity`. Include a "
            "`#[tokio::test]` using `tower::ServiceExt::oneshot`. Output a single ```rust block."
        ),
    },
    {
        "id": "rw_rust_jwt12_secrecy",
        "kind": "rust_cargo_test",
        "prompt": (
            "Write a Rust Edition 2024 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` using "
            "`jsonwebtoken 12` (`EncodingKey::from_secret` / `DecodingKey::from_secret` returning `Result`), "
            "`secrecy::{SecretString, ExposeSecret}`, `jiff::{Timestamp, SignedDuration}`, and `thiserror`. "
            "Implement `issue_hs256` and `verify_hs256` plus a `#[test]` verifying round-trip and rejecting "
            "a tampered token. Output a single ```rust block."
        ),
    },
    {
        "id": "rw_wasm_svelte5_canvas",
        "kind": "wasm_and_svelte5",
        "prompt": (
            "Write a full-stack Rust 2024 WASM (`wasm_bindgen`, `#![forbid(unsafe_code)]`) grayscale "
            "RGBA pixel filter (````rust`) paired with a Svelte 5.61 TypeScript `<canvas>` component "
            "(````svelte`) using `$state`, `$effect`, `bind:this`, and `getContext('2d')` with zero "
            "compiler or a11y warnings."
        ),
    },
    {
        "id": "rw_sk35_hooks_env",
        "kind": "sk35_ts",
        "required": ["$app/env", "@sveltejs/kit/hooks", "#lib/"],
        "prompt": (
            "Write a SvelteKit 3.5.3 `src/hooks.server.ts` (````ts`) using `sequence` from "
            "`@sveltejs/kit/hooks`, `dev` from `$app/env`, and `#lib/server/auth` (never `$lib/` or "
            "`$app/environment`) that sets `X-Content-Type-Options: nosniff` and hydrates `event.locals.user`."
        ),
    },
    {
        "id": "rw_sk35_remote_valibot",
        "kind": "sk35_ts",
        "required": ["$app/server", "valibot", "drizzle-orm"],
        "prompt": (
            "Write a SvelteKit 3.5.3 `.remote.ts` module (````ts`) using `query` and `command` from "
            "`$app/server`, `valibot` validation, `drizzle-orm` parameterized queries, and `#lib/server/db` "
            "(never `$lib/`)."
        ),
    },
    {
        "id": "rw_svelte5_props_palette",
        "kind": "svelte5_only",
        "prompt": (
            "Write a Svelte 5.61 TypeScript command palette component (````svelte`) accepting "
            "`initialQuery?: string` via `$props()` without triggering `state_referenced_locally`, "
            "with ArrowDown/ArrowUp/Enter keyboard navigation and zero compiler or a11y warnings."
        ),
    },
    {
        "id": "rw_svelte5_motion_canvas",
        "kind": "svelte5_canvas_motion",
        "prompt": (
            "Write a Svelte 5.61 TypeScript animated waveform `<canvas>` component (````svelte`) "
            "using `$state`, `$effect`, `bind:this`, `getContext('2d')`, `requestAnimationFrame`, "
            "`cancelAnimationFrame` cleanup, and `prefers-reduced-motion` support with zero compiler warnings."
        ),
    },
]


def extract_blocks(text: str) -> dict[str, list[str]]:
    # Strip <think>...</think>
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    out: dict[str, list[str]] = {}
    for hdr, code in FENCE_RE.findall(text):
        lang = hdr.strip().split()[0].lower() if hdr.strip() else ""
        out.setdefault(lang, []).append(code.strip())
    return out


def grade_rust_cargo_test(code: str) -> tuple[bool, str]:
    if "#![forbid(unsafe_code)]" not in code:
        return False, "missing #![forbid(unsafe_code)]"
    with tempfile.TemporaryDirectory(prefix="rw_rs_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((RUST_CANON / "Cargo.toml").read_text(), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((RUST_CANON / "Cargo.lock").read_text(), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(code + "\n", encoding="utf-8")
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(RUST_CANON / "target")
        proc = subprocess.run(["cargo", "test", "--offline", "--lib"], cwd=tdp, env=env, capture_output=True, text=True, timeout=120)
        if proc.returncode == 0:
            return True, "cargo_test_ok"
        return False, (proc.stderr or proc.stdout)[-300:].strip()


def grade_wasm_check(code: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory(prefix="rw_wasm_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((WASM_CANON / "Cargo.toml").read_text(), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((WASM_CANON / "Cargo.lock").read_text(), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(code + "\n", encoding="utf-8")
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(WASM_CANON / "target")
        proc = subprocess.run(["cargo", "check", "--target", "wasm32-unknown-unknown", "--offline"], cwd=tdp, env=env, capture_output=True, text=True, timeout=60)
        if proc.returncode == 0:
            return True, "wasm32_ok"
        return False, (proc.stderr or proc.stdout)[-300:].strip()


def grade_svelte5(code: str) -> tuple[bool, str]:
    errs = verify_svelte5_snippet(code)
    if errs:
        return False, f"static:{errs[0]}"
    if LEGACY_WEB_RE.search(code):
        return False, "legacy_svelte4_or_sk2"
    tmp = Path(tempfile.mktemp(suffix=".json"))
    tmp.write_text(json.dumps([code]), encoding="utf-8")
    node_script = f"""
const fs = require('fs');
const {{ compile }} = require({json.dumps(str(SVELTE_COMPILER_JS))});
const [code] = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
try {{
  const res = compile(code, {{ runes: true, generate: 'client', filename: 'Comp.svelte' }});
  process.stdout.write(JSON.stringify({{ ok: true, warnings: (res.warnings || []).map(w => w.code) }}));
}} catch (e) {{
  process.stdout.write(JSON.stringify({{ ok: false, error: e.code || String(e.message || e).slice(0, 120) }}));
}}
"""
    try:
        proc = subprocess.run(["node", "-e", node_script, str(tmp)], capture_output=True, text=True, timeout=30)
        res = json.loads(proc.stdout)
        if not res.get("ok"):
            return False, f"compile_err:{res.get('error')}"
        if res.get("warnings"):
            return False, f"warnings:{res['warnings']}"
        return True, "svelte5_0warn_ok"
    finally:
        tmp.unlink(missing_ok=True)


def grade_sk35_ts(code: str, required: list[str]) -> tuple[bool, str]:
    if LEGACY_WEB_RE.search(code):
        return False, "legacy_sk2_import"
    for req in required:
        if req not in code:
            return False, f"missing_required:{req}"
    with tempfile.TemporaryDirectory(prefix="rw_ts_") as td:
        fp = Path(td) / "file.ts"
        fp.write_text(code, encoding="utf-8")
        proc = subprocess.run([str(TS_BIN), "--noEmit", "--target", "es2022", "--module", "esnext", str(fp)], capture_output=True, text=True, timeout=30)
        syn_re = re.compile(r"error\s+TS1\d{3}:")
        bad = [ln for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if syn_re.search(ln)]
        if bad:
            return False, f"ts_syntax:{bad[0][:140]}"
        return True, "sk35_ts_ok"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, required=True)
    ap.add_argument("--max-tokens", type=int, default=2048)
    args = ap.parse_args()

    import mlx_lm
    from mlx_lm.sample_utils import make_sampler

    t0 = time.time()
    model, tokenizer = mlx_lm.load(str(args.model_dir))
    sampler = make_sampler(temp=0.2, top_p=0.95)

    results: list[dict[str, Any]] = []
    passed = 0
    for task in TASKS:
        prompt = tokenizer.apply_chat_template(
            [{"role": "user", "content": task["prompt"]}],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=True,
        )
        raw = mlx_lm.generate(model, tokenizer, prompt=prompt, max_tokens=args.max_tokens, sampler=sampler, verbose=False)
        blocks = extract_blocks(raw)
        kind = task["kind"]
        ok = False
        detail = ""

        if kind == "rust_cargo_test":
            rs = (blocks.get("rust") or blocks.get("rs") or [""])[0]
            ok, detail = grade_rust_cargo_test(rs) if rs else (False, "missing_rust_block")
        elif kind == "wasm_and_svelte5":
            rs = (blocks.get("rust") or blocks.get("rs") or [""])[0]
            sv = (blocks.get("svelte") or [""])[0]
            if not rs or not sv:
                ok, detail = False, f"missing_blocks(rs={bool(rs)},sv={bool(sv)})"
            else:
                ok1, d1 = grade_wasm_check(rs)
                ok2, d2 = grade_svelte5(sv)
                ok, detail = (ok1 and ok2), f"wasm={d1} | sv={d2}"
        elif kind == "sk35_ts":
            ts = (blocks.get("ts") or blocks.get("typescript") or [""])[0]
            ok, detail = grade_sk35_ts(ts, task["required"]) if ts else (False, "missing_ts_block")
        elif kind == "svelte5_only":
            sv = (blocks.get("svelte") or [""])[0]
            ok, detail = grade_svelte5(sv) if sv else (False, "missing_svelte_block")
        elif kind == "svelte5_canvas_motion":
            sv = (blocks.get("svelte") or [""])[0]
            if not sv:
                ok, detail = False, "missing_svelte_block"
            else:
                ok1, d1 = grade_svelte5(sv)
                wired = "<canvas" in sv and "getContext" in sv and "cancelAnimationFrame" in sv and "prefers-reduced-motion" in sv
                ok = ok1 and wired
                detail = d1 if ok else f"{d1} | wired_raf_rm={wired}"

        if ok:
            passed += 1
        results.append({"id": task["id"], "kind": kind, "passed": ok, "detail": detail})
        print(f"  [{'PASS' if ok else 'FAIL'}] {task['id']:32s} -> {detail[:120]}", flush=True)

    summary = {
        "model_dir": str(args.model_dir),
        "passed": passed,
        "total": len(TASKS),
        "elapsed_sec": round(time.time() - t0, 1),
        "results": results,
    }
    args.out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"REAL-WORLD BENCHMARK: {passed}/{len(TASKS)} passed ({summary['elapsed_sec']}s) -> {args.out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
