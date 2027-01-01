#!/usr/bin/env python3
"""
Layer A — Zero-GPU 1-Turn Compiler-Feedback Verification & Repair Harness for Sakae Mini.

Talks directly to live oMLX (`http://127.0.0.1:8000/v1/chat/completions`, model=`sakae-mini`),
runs REAL local compilers (svelte@5.61.0 with 0-warning enforcement, Rust 2024 `cargo test
--offline --lib`, WASM32 `cargo check --target wasm32-unknown-unknown --offline`), and on any
compiler error or Svelte warning feeds the exact stderr/warnings back to `sakae-mini` for a
single Turn-2 repair pass.

Usage:
  python3 tools/sakae_verify_harness.py --benchmark-failures
  python3 tools/sakae_verify_harness.py --lang svelte --prompt "Build a Svelte 5..."
  python3 tools/sakae_verify_harness.py --lang rust --prompt "Write a Rust 2024 Axum..."
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
RUST_CANON = REPO_ROOT / "study_canon_2026_12_10" / "rust_2024_canon"
WASM_CANON = REPO_ROOT / "study_canon_2026_12_10" / "wasm32_canon"
SVELTE_TOOLCHAIN = pathlib.Path("/Users/billyribeiro/sakae-max/.offline_toolchain_v2")
DEFAULT_API_BASE = "http://127.0.0.1:8000/v1"
DEFAULT_MODEL = "sakae-mini"
RUST_TOOLCHAIN = os.environ.get("SAKAE_RUST_TOOLCHAIN", "1.100.1")

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
_CODE_FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", re.DOTALL)


def strip_think(text: str) -> str:
    return _THINK_RE.sub("", text).strip()


def extract_code(text: str, lang: str) -> str:
    clean = strip_think(text)
    matches = _CODE_FENCE_RE.findall(clean)
    if not matches:
        return clean
    want = {
        "svelte": ("svelte", "html", ""),
        "rust": ("rust", "rs", ""),
        "wasm": ("rust", "rs", ""),
    }.get(lang, ("",))
    for tag, body in matches:
        if tag.lower() in want and body.strip():
            return body.strip()
    # Fallback: largest code block
    return max((b.strip() for _, b in matches), key=len, default=clean)


def chat_completion(
    messages: list[dict[str, str]],
    *,
    api_base: str = DEFAULT_API_BASE,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.3,
    max_tokens: int = 4096,
    enable_thinking: bool = True,
) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "chat_template_kwargs": {"enable_thinking": enable_thinking},
    }
    req = urllib.request.Request(
        f"{api_base.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    msg = data["choices"][0].get("message") or {}
    return msg.get("content") or msg.get("reasoning_content") or ""


def verify_svelte5(code: str) -> tuple[bool, list[str]]:
    """Compile with real svelte@5.61.0 in runes mode (ESM); require 0 errors AND 0 warnings."""
    script = r"""
import fs from 'node:fs';
import { pathToFileURL } from 'node:url';
const { compile } = await import(pathToFileURL(process.argv[1]).href);
const src = fs.readFileSync(process.argv[2], 'utf8');
try {
  const res = compile(src, { runes: true, generate: 'client', filename: 'Component.svelte' });
  const warnings = (res.warnings || []).map(w => `${w.code}: ${w.message}`);
  console.log(JSON.stringify({ ok: warnings.length === 0, errors: [], warnings }));
} catch (err) {
  console.log(JSON.stringify({ ok: false, errors: [`${err.code || 'compile_error'}: ${err.message}`], warnings: [] }));
}
"""
    svelte_compiler = SVELTE_TOOLCHAIN / "node_modules" / "svelte" / "src" / "compiler" / "index.js"
    if not svelte_compiler.exists():
        # Resolve package.json exports for svelte/compiler
        svelte_compiler = SVELTE_TOOLCHAIN / "node_modules" / "svelte" / "compiler" / "index.js"
    with tempfile.NamedTemporaryFile("w", suffix=".svelte", delete=False) as tf:
        tf.write(code)
        svelte_path = tf.name
    try:
        proc = subprocess.run(
            ["node", "--input-type=module", "-e", script, str(svelte_compiler), svelte_path],
            capture_output=True,
            text=True,
            timeout=30,
        )
        out = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
        if not out:
            return False, [f"NODE_STDERR: {proc.stderr.strip()[:300]}"]
        res = json.loads(out)
        diags = [f"ERROR {e}" for e in res.get("errors", [])] + [f"WARNING {w}" for w in res.get("warnings", [])]
        return bool(res.get("ok")), diags
    except Exception as exc:
        return False, [f"VERIFIER_EXCEPTION: {exc}"]
    finally:
        try:
            os.unlink(svelte_path)
        except OSError:
            pass


def verify_rust_or_wasm(code: str, *, wasm: bool = False) -> tuple[bool, list[str]]:
    """Compile/test Rust 2024 or WASM32 code inside the canonical offline crate."""
    crate_dir = WASM_CANON if wasm else RUST_CANON
    lib_rs = crate_dir / "src" / "lib.rs"
    backup = lib_rs.read_text(encoding="utf-8")
    env = os.environ.copy()
    env["PATH"] = f"{os.path.expanduser('~/.cargo/bin')}:{env.get('PATH', '')}"
    env["RUSTUP_TOOLCHAIN"] = RUST_TOOLCHAIN
    try:
        lib_rs.write_text(code, encoding="utf-8")
        cmd = (
            ["cargo", "check", "--target", "wasm32-unknown-unknown", "--offline"]
            if wasm
            else ["cargo", "test", "--offline", "--lib"]
        )
        proc = subprocess.run(cmd, cwd=str(crate_dir), env=env, capture_output=True, text=True, timeout=60)
        if proc.returncode == 0:
            return True, []
        combined = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        lines = [l for l in combined.splitlines() if l.strip()]
        return False, lines[-30:]
    except Exception as exc:
        return False, [f"VERIFIER_EXCEPTION: {exc}"]
    finally:
        lib_rs.write_text(backup, encoding="utf-8")


def verify_code(code: str, lang: str) -> tuple[bool, list[str]]:
    if lang == "svelte":
        return verify_svelte5(code)
    if lang == "rust":
        return verify_rust_or_wasm(code, wasm=False)
    if lang == "wasm":
        return verify_rust_or_wasm(code, wasm=True)
    raise ValueError(f"Unsupported lang: {lang}")


def generate_and_verify(
    prompt: str,
    lang: str,
    *,
    api_base: str = DEFAULT_API_BASE,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.3,
    max_repairs: int = 2,
) -> dict[str, Any]:
    t0 = time.time()
    messages: list[dict[str, str]] = [{"role": "user", "content": prompt}]
    raw = chat_completion(messages, api_base=api_base, model=model, temperature=temperature)
    code = extract_code(raw, lang)
    ok1, diags1 = verify_code(code, lang)
    if ok1 or max_repairs <= 0:
        return {
            "turn1_ok": ok1,
            "final_ok": ok1,
            "repairs_used": 0,
            "turn1_diags": diags1,
            "final_diags": diags1,
            "elapsed_sec": round(time.time() - t0, 2),
            "code": code,
        }

    ok_cur, diags_cur = ok1, diags1
    repairs = 0
    for _ in range(max_repairs):
        repairs += 1
        diag_block = "\n".join(diags_cur[:20])
        repair_prompt = (
            f"The real {lang} compiler/test runner reported these exact errors/warnings on your code:\n"
            f"```\n{diag_block}\n```\n"
            "Fix every single error, test failure, and warning completely (zero errors, zero warnings). "
            f"Return ONLY the complete corrected ```{lang}``` file."
        )
        messages.append({"role": "assistant", "content": strip_think(raw)})
        messages.append({"role": "user", "content": repair_prompt})
        raw = chat_completion(messages, api_base=api_base, model=model, temperature=0.2)
        code = extract_code(raw, lang)
        ok_cur, diags_cur = verify_code(code, lang)
        if ok_cur:
            break
    return {
        "turn1_ok": False,
        "final_ok": ok_cur,
        "repairs_used": repairs,
        "turn1_diags": diags1,
        "final_diags": diags_cur,
        "elapsed_sec": round(time.time() - t0, 2),
        "code": code,
    }


BENCHMARK_FAILURES: list[dict[str, str]] = [
    {
        "id": "rw_rust_axum_dashmap_semaphore",
        "lang": "rust",
        "prompt": (
            "Write a single self-contained Rust 2024 `src/lib.rs` using `axum`, `dashmap::DashMap`, "
            "`tokio::sync::Semaphore` wrapped in `Arc`, and `jiff::Timestamp`. "
            "Implement an `AppState` with `counts: Arc<DashMap<String, u64>>` and `permits: Arc<Semaphore>`. "
            "Write an Axum POST handler `ingest` that acquires an owned permit via `Arc::clone(&state.permits).try_acquire_owned()` "
            "(returning HTTP 429 on exhaustion), increments the key count in `DashMap`, and returns JSON with the count and `Timestamp::now().to_string()`. "
            "Include a `#[tokio::test]` unit test verifying normal ingestion and 429 rate-limiting. "
            "Return ONLY one ```rust``` block."
        ),
    },
    {
        "id": "rust_jwt_secrecy",
        "lang": "rust",
        "prompt": (
            "Write a single self-contained Rust 2024 `src/lib.rs` using `jsonwebtoken` (v12), `secrecy::SecretString` "
            "(with `ExposeSecret`), `serde::{Serialize, Deserialize}`, and `jiff::Timestamp`. "
            "Implement `issue_token(secret: &SecretString, sub: &str) -> Result<String, jsonwebtoken::errors::Error>` "
            "and `verify_token(secret: &SecretString, token: &str) -> Result<Claims, jsonwebtoken::errors::Error>` using HS256. "
            "Include a `#[test]` verifying round-trip sign and verify. Return ONLY one ```rust``` block."
        ),
    },
    {
        "id": "rw_svelte5_props_palette",
        "lang": "svelte",
        "prompt": (
            "Build a Svelte 5 (`<script lang=\"ts\">`) command palette component using `$props()`, `$state()`, and `$derived()`. "
            "Accept `{ items, initialQuery = '', onSelect }: { items: { id: string; label: string }[]; initialQuery?: string; onSelect: (id: string) => void }`. "
            "Filter `items` live, support keyboard ArrowDown/ArrowUp/Enter selection, and ensure zero Svelte 5 compiler warnings "
            "(no `state_referenced_locally`, no `a11y_*` warnings, no unused CSS). Return ONLY one ```svelte``` block."
        ),
    },
    {
        "id": "gh_02_pricing",
        "lang": "svelte",
        "prompt": (
            "Build a Svelte 5 (`<script lang=\"ts\">`) 3-tier pricing selector component with a Monthly/Annual billing toggle "
            "and selectable plan cards. Use semantic interactive elements (`<button type=\"button\">`) for all click targets "
            "and ensure zero Svelte 5 compiler errors or warnings. Return ONLY one ```svelte``` block."
        ),
    },
    {
        "id": "gh_08_cmd_palette",
        "lang": "svelte",
        "prompt": (
            "Build a Svelte 5 (`<script lang=\"ts\">`) accessible command palette modal with search input and selectable list items. "
            "Place `<button type=\"button\">` inside `<li>` items instead of putting `onclick` on `<li>`. "
            "Zero Svelte 5 compiler errors or warnings. Return ONLY one ```svelte``` block."
        ),
    },
    {
        "id": "gh_10_drawer",
        "lang": "svelte",
        "prompt": (
            "Build a Svelte 5 (`<script lang=\"ts\">`) slide-over settings drawer component accepting "
            "`{ open = $bindable(false), initialName = 'Sakae', onSave }: { open?: boolean; initialName?: string; onSave: (name: string) => void } = $props()`. "
            "Avoid `state_referenced_locally` warnings and unused CSS selectors. Zero Svelte 5 compiler errors or warnings. "
            "Return ONLY one ```svelte``` block."
        ),
    },
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--benchmark-failures", action="store_true")
    ap.add_argument("--lang", choices=["svelte", "rust", "wasm"])
    ap.add_argument("--prompt", type=str)
    ap.add_argument("--api-base", default=DEFAULT_API_BASE)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--out-json", type=Path if False else pathlib.Path, default=None)
    args = ap.parse_args()

    if args.benchmark_failures:
        results = []
        t1_pass = 0
        final_pass = 0
        for case in BENCHMARK_FAILURES:
            res = generate_and_verify(case["prompt"], case["lang"], api_base=args.api_base, model=args.model)
            t1_pass += int(res["turn1_ok"])
            final_pass += int(res["final_ok"])
            row = {k: v for k, v in res.items() if k != "code"}
            row["id"] = case["id"]
            row["lang"] = case["lang"]
            results.append(row)
            print(
                f"[{case['id']}] turn1={res['turn1_ok']} -> final={res['final_ok']} "
                f"(repairs={res['repairs_used']}, {res['elapsed_sec']}s)"
                + ("" if res["final_ok"] else f" | diags={res['final_diags'][:2]}"),
                flush=True,
            )
        summary = {
            "model": args.model,
            "turn1_pass": f"{t1_pass}/{len(BENCHMARK_FAILURES)}",
            "layer_a_pass": f"{final_pass}/{len(BENCHMARK_FAILURES)}",
            "results": results,
        }
        print(json.dumps(summary, indent=2))
        if args.out_json:
            args.out_json.parent.mkdir(parents=True, exist_ok=True)
            args.out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return 0 if final_pass == len(BENCHMARK_FAILURES) else 1

    if not args.lang or not args.prompt:
        ap.error("Provide --benchmark-failures OR both --lang and --prompt")
    res = generate_and_verify(args.prompt, args.lang, api_base=args.api_base, model=args.model)
    print(json.dumps({k: v for k, v in res.items() if k != "code"}, indent=2))
    return 0 if res["final_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
