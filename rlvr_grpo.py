#!/usr/bin/env python3
"""Minimal, transparent online compiler-in-the-loop GRPO trainer for Sakae Small.

Rewards live rollouts with real svelte@5.61.0 compilation (0 errors, 0 warnings),
zero React/Tailwind/Svelte-4/banned-CLI/legacy-SvelteKit leaks, Rust 2024 rules,
Ship Auditor JSON schema, and <think>/tool-call discipline, with exact KL to SFT
and optional compiler-verified chosen anchor NLL stabilization.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

MODEL_ID = "Qwen/Qwen3.5-9B"
MODEL_REV = "c202236235762e1c871ad0ccb60c8ee5ba337b9a"

_FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", re.DOTALL)
_THINK_FULL_RE = re.compile(r"^\s*<think>(.*?)</think>(.*)$", re.DOTALL)
_SCRIPT_TS_RE = re.compile(r"<script\b[^>]*lang=[\"']ts[\"'][^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE)
_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)
_XML_FUNC_RE = re.compile(r"^<function=([a-zA-Z0-9_.\-]+)>\s*(.*?)\s*</function>$", re.DOTALL)
_XML_PARAM_RE = re.compile(r"<parameter=([a-zA-Z0-9_.\-]+)>\s*(.*?)\s*</parameter>", re.DOTALL)
_CTRL_LEAK_RE = re.compile(r"(?:<\|im_start\|>|<\|im_end\|>|</tool_response>)")
_RUST_SYNTH_HEADER_RE = re.compile(r"//!\s*V\d+")

_WEB_BANNED_RE = re.compile(
    r"(?:"
    r"\buseState\s*\(|\buseEffect\s*\(|\bclassName\s*=|from\s+['\"]react['\"]"
    r"|@tailwind\b|tailwindcss|tailwind\.config"
    r"|\bexport\s+let\b|\$:\s|createEventDispatcher|\bon:[a-z]+\s*=|<slot[\s>]"
    r"|\$app/stores|from\s+['\"]\$lib/|from\s+['\"]svelte/store['\"]|\bsvelte-check\b|vitest\.config"
    r"|\b(?:npm|npx|yarn|bun)\s+(?:install|add|run|exec|create|dlx|i)\b"
    r"|\b(?:let|const|var)\s+\$(?:state|derived|props|effect)\b"
    r"|^\s*\$props\s*\(\s*\)\s*;"
    r")",
    re.MULTILINE,
)
_RUST_BANNED_RE = re.compile(
    r"(?:chrono::|runtime-tokio-rustls|SaltString::generate|axum::mason|\.to_zoned\s*\()"
)
_RUST_PROD_BANNED_RE = re.compile(r"(?:\.unwrap\s*\(|\.expect\s*\()")
_RUST_ANYHOW_RE = re.compile(r"\banyhow::")
_SK35_LEGACY_RE = re.compile(
    r"(?:from\s+['\"]svelte/store['\"]|\$lib/|\$app/environment|\$app/stores|\bexport\s+let\s+\w+|\bon:click=|<slot\b)"
)
_TS_HARD_ERR_RE = re.compile(r"error TS(1\d{3}|2305|2322|2339|2614|2588):")
_TS_SYNTAX_ERR_RE = re.compile(r"error\s+TS1\d{3}:")
_AUDITOR_REQUIRED_KEYS = frozenset({"verdict", "escalation_reason", "findings", "patches", "regression_test_patch"})
_VALID_ESCALATION_REASONS = frozenset({
    "multi_file_architecture",
    "crate_api_unknown",
    "non_monotonic_errors",
})

_SVELTE_NODE_SCRIPT = r"""
const fs = require('fs');
const { compile } = require('svelte/compiler');
const blocks = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = blocks.map((code) => {
  try {
    const res = compile(code, { generate: 'client', runes: true });
    const warns = (res.warnings || []).map((w) => w.code || w.message);
    return { ok: true, warnings: warns };
  } catch (err) {
    return { ok: false, error: String(err && err.message ? err.message : err), warnings: [] };
  }
});
process.stdout.write(JSON.stringify(out));
"""

_SVELTE_RUNES_DTS = """
declare function $state<T>(initial: T): T;
declare function $state<T>(): T | undefined;
declare namespace $state { function raw<T>(initial: T): T; function snapshot<T>(v: T): T; }
declare function $derived<T>(expr: T): T;
declare namespace $derived { function by<T>(fn: () => T): T; }
declare function $effect(fn: () => void | (() => void)): void;
declare namespace $effect { function pre(fn: () => void | (() => void)): void; function tracking(): boolean; }
declare function $props<T = Record<string, any>>(): T;
declare function $bindable<T>(fallback?: T): T;
declare function $inspect(...values: any[]): { with(fn: (type: 'init' | 'update', ...values: any[]) => void): void };
"""


def compile_svelte5_blocks(blocks: list[str], verifier_dir: Path) -> list[dict[str, Any]]:
    if not blocks:
        return []
    proc = subprocess.run(
        ["node", "-e", _SVELTE_NODE_SCRIPT],
        input=json.dumps(blocks),
        cwd=str(verifier_dir),
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        return [{"ok": False, "error": proc.stderr.strip()[:200], "warnings": []} for _ in blocks]
    return json.loads(proc.stdout)


def check_typescript_blocks(svelte_blocks: list[str], verifier_dir: Path) -> list[str]:
    """Run real tsc/tsgo (typescript@7.1.1-rc) on <script lang='ts'> blocks when available."""
    tsc_bin = verifier_dir / "node_modules" / ".bin" / "tsc"
    if not tsc_bin.is_file():
        return []
    scripts = [m.group(1).strip() for b in svelte_blocks for m in _SCRIPT_TS_RE.finditer(b) if m.group(1).strip()]
    if not scripts:
        return []
    errors: list[str] = []
    with tempfile.TemporaryDirectory(prefix="sakae_ts_") as td:
        tmp = Path(td)
        (tmp / "runes.d.ts").write_text(_SVELTE_RUNES_DTS, encoding="utf-8")
        files = [str(tmp / "runes.d.ts")]
        for i, sc in enumerate(scripts):
            fp = tmp / f"comp_{i}.ts"
            fp.write_text(sc + "\nexport {};\n", encoding="utf-8")
            files.append(str(fp))
        proc = subprocess.run(
            [str(tsc_bin), "--noEmit", "--target", "ES2022", "--module", "ESNext", "--moduleResolution", "bundler", "--skipLibCheck", "--lib", "ES2022,DOM,DOM.Iterable", *files],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if proc.returncode != 0:
            for ln in (proc.stdout + "\n" + proc.stderr).splitlines():
                if _TS_HARD_ERR_RE.search(ln) and "Cannot find module" not in ln:
                    errors.append(ln.strip()[:160])
    return errors


def _strip_rust_test_section(code: str) -> str:
    indices = [idx for marker in ("#[cfg(test)]", "#[tokio::test]", "#[test]") if (idx := code.find(marker)) != -1]
    return code[: min(indices)] if indices else code


def has_rust_code_ban(code: str) -> bool:
    if _RUST_ANYHOW_RE.search(code):
        return True
    prod = _strip_rust_test_section(code)
    return bool(_RUST_PROD_BANNED_RE.search(prod))


_SVELTE_POLICY_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\{#each\b[^}]*\bof\b"), "invalid_svelte_each_of_syntax"),
    (re.compile(r"\bexport\s+let\b"), "svelte4_export_let"),
    (re.compile(r"(?m)^\s*\$:\s"), "svelte4_reactive_label"),
    (re.compile(r"\bon:[a-z]+\s*="), "svelte4_on_directive"),
    (re.compile(r"<slot\b"), "svelte4_slot"),
    (re.compile(r"\bcreateEventDispatcher\b"), "svelte4_dispatcher"),
    (
        re.compile(
            r"\bimport\s*\{[^}]*\$(?:state|derived|effect|props|bindable|inspect|host)\b[^}]*\}\s*from\s*['\"]svelte['\"]"
        ),
        "svelte5_invalid_rune_import",
    ),
    (
        re.compile(r"\b(?:let|const|var)\s+\$[a-zA-Z_]\w*\s*=\s*\$(?:state|derived|props|bindable)\b"),
        "svelte5_invalid_dollar_prefixed_rune_var",
    ),
    (
        re.compile(r"(?:^|[>;\n])\s*\$(?:state|derived)\s*\([^)]*(?::\s*[a-zA-Z]|=(?!=))"),
        "svelte5_invalid_statement_rune_call",
    ),
    (
        re.compile(r"\btailwindcss\b|@tailwindcss/vite|\blucide-svelte\b|\bclsx\b|\btailwind-merge\b|\bpostcss\b|\bautoprefixer\b"),
        "policy_leak_banned_pkg",
    ),
    (
        re.compile(r"\b(?:npm\s+(?:install|i|run|create|exec|ci)|npx\s+|yarn\s+(?:add|install|dev|create)|bun\s+(?:add|install|run|x|create))\b"),
        "banned_pkg_manager_cli",
    ),
    (
        re.compile(r"['\"](?:\$app/environment|\$app/stores|\$env/|(?:\$lib|\$components)/)"),
        "legacy_sveltekit_or_alias",
    ),
    (
        re.compile(r"\bconst\s*\[\s*[a-zA-Z_]\w*\s*,\s*set[A-Z]\w*\s*\]\s*=\s*\$state\b"),
        "react_usestate_destructure_on_rune",
    ),
    (re.compile(r"\bcreateSignal\s*\(|\$state\.update\s*\("), "invalid_solid_or_state_update"),
    (
        re.compile(r"<(?:div|section|span|p|a|button|header|footer|main|article|aside|nav|ul|li|canvas|h[1-6])\b[^>]*/>"),
        "element_invalid_self_closing_tag",
    ),
)

_HARD_FAIL_EXACT = frozenset({
    "bad_or_unclosed_think",
    "unexpected_think_in_instruct",
    "web_policy_leak",
    "rust_policy_leak",
    "rust_unwrap_or_expect_leak",
    "rust_synth_header_leak",
    "unwired_canvas",
    "svelte5_warnings_fail",
    "redundant_tool_call_after_edit",
    "fabricated_unverified_claim",
    "svelte5_compile_fail",
    "missing_svelte_block",
    "missing_prefers_reduced_motion",
    "missing_rust_block",
    "rust2024_cargo_fail",
    "rust_forbid_unsafe_missing",
    "missing_wasm_rust_block",
    "wasm32_cargo_fail",
    "missing_ts_block",
    "sk35_ts_fail",
    "sk35_legacy_import",
    "missing_auditor_keys",
    "invalid_auditor_json",
    "pass_contract_violation",
    "malformed_tool_call",
    "missing_exact_path_tool_call",
    "tool_path_fidelity_fail",
})
_HARD_FAIL_PREFIXES = (
    "ts_error:",
    "svelte5_policy_fail:",
    "sk35_missing_required:",
    "sk35_ts_syntax:",
    "fail_",
    "escalate_",
    "verdict_mismatch:",
)


def check_svelte5_static_policy(code: str) -> list[str]:
    """Pure-Python Svelte 5.61 static/policy verifier matching evals/run_svelte5_probe_3seed.py."""
    errs: list[str] = []
    if not code.strip():
        return ["empty_svelte_output"]
    for rx, label in _SVELTE_POLICY_RULES:
        if rx.search(code):
            errs.append(label)
    for blk in ("each", "if", "await", "key", "snippet"):
        opens = len(re.findall(rf"\{{#{blk}\b", code))
        closes = len(re.findall(rf"\{{/{blk}\}}", code))
        if opens != closes:
            errs.append(f"unbalanced_svelte_block_{blk}:{opens}!={closes}")
    if "<script" not in code or ("$state" not in code and "$props" not in code and "$derived" not in code):
        errs.append("missing_svelte5_runes_script")
    if re.search(r"\{@const\b", code):
        errs.append("legacy_svelte_config_or_at_const")
    return errs


def parse_tool_call_body(tc: str) -> dict[str, Any] | None:
    """Parse Qwen3.5 XML `<function=...><parameter=...>...</parameter></function>` or legacy JSON tool call."""
    body = tc.strip()
    if not body:
        return None
    m = _XML_FUNC_RE.match(body)
    if m:
        fn_name = m.group(1).strip()
        inner = m.group(2)
        if inner.count("<parameter=") != inner.count("</parameter>"):
            return None
        params: dict[str, str] = {}
        for pm in _XML_PARAM_RE.finditer(inner):
            params[pm.group(1).strip()] = pm.group(2)
        # Ensure no stray non-whitespace outside parameter tags
        remainder = _XML_PARAM_RE.sub("", inner).strip()
        if remainder:
            return None
        return {"name": fn_name, "arguments": params, "format": "xml"}
    try:
        obj = json.loads(body)
        if isinstance(obj, dict) and isinstance(obj.get("name"), str) and obj["name"].strip():
            return {"name": obj["name"].strip(), "arguments": obj.get("arguments", {}), "format": "json"}
    except Exception:
        return None
    return None


def check_rust2024_check_only(rs_code: str, rust_canon_dir: Path | None) -> tuple[bool, str]:
    """Run real offline `cargo check --offline --lib` for shaped partial reward when tests fail."""
    if (
        rust_canon_dir is None
        or not (rust_canon_dir / "Cargo.lock").is_file()
        or not (rust_canon_dir / "target").is_dir()
        or shutil.which("cargo") is None
    ):
        return False, "cargo_unavailable"
    with tempfile.TemporaryDirectory(prefix="sakae_rlvr_rschk_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((rust_canon_dir / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((rust_canon_dir / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        from evals.sakae_bench_200_grader import rust_source
        rust_source(tdp,rs_code)
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str((rust_canon_dir / "target").resolve())
        proc = subprocess.run(
            ["cargo", "check", "--offline", "--lib"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode == 0:
            return True, ""
        return False, (proc.stderr or "")[-240:]


def check_rust2024_block(rs_code: str, rust_canon_dir: Path | None) -> tuple[bool, str]:
    """Run real offline `cargo test --offline --lib` so #[cfg(test)] / #[tokio::test] compile AND execute."""
    has_static_ok = (
        ("axum" in rs_code or "jsonwebtoken" in rs_code or "garde" in rs_code or "sqlx" in rs_code or "tonic" in rs_code)
        and not _RUST_BANNED_RE.search(rs_code)
        and not has_rust_code_ban(rs_code)
    )
    if (
        rust_canon_dir is None
        or not (rust_canon_dir / "Cargo.lock").is_file()
        or not (rust_canon_dir / "target").is_dir()
        or shutil.which("cargo") is None
    ):
        return has_static_ok, "" if has_static_ok else "rust2024_static_contract_fail"
    with tempfile.TemporaryDirectory(prefix="sakae_rlvr_rs_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((rust_canon_dir / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((rust_canon_dir / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        from evals.sakae_bench_200_grader import rust_source
        rust_source(tdp,rs_code)
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str((rust_canon_dir / "target").resolve())
        proc = subprocess.run(
            ["cargo", "test", "--offline", "--lib"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        if proc.returncode == 0:
            return True, ""
        if "no matching package named" in (proc.stderr or "") or "failed to select a version" in (proc.stderr or ""):
            raise RuntimeError("Missing offline Rust dependencies: "+proc.stderr[-360:])
        return False, ((proc.stderr or "") + "\n" + (proc.stdout or "")).strip()[-240:]


def check_wasm32_block(rs_code: str, wasm_canon_dir: Path | None) -> tuple[bool, str]:
    """Run real offline `cargo check --target wasm32-unknown-unknown --offline`."""
    has_static_ok = (
        "wasm_bindgen" in rs_code
        and not _RUST_BANNED_RE.search(rs_code)
        and not has_rust_code_ban(rs_code)
    )
    if (
        wasm_canon_dir is None
        or not (wasm_canon_dir / "Cargo.lock").is_file()
        or not (wasm_canon_dir / "target").is_dir()
        or shutil.which("cargo") is None
    ):
        return has_static_ok, "" if has_static_ok else "wasm32_static_contract_fail"
    with tempfile.TemporaryDirectory(prefix="sakae_rlvr_wasm_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((wasm_canon_dir / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((wasm_canon_dir / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        from evals.sakae_bench_200_grader import rust_source
        rust_source(tdp,rs_code)
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str((wasm_canon_dir / "target").resolve())
        proc = subprocess.run(
            ["cargo", "check", "--target", "wasm32-unknown-unknown", "--offline"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode == 0:
            return True, ""
        if "no matching package named" in (proc.stderr or "") or "can't find crate for `core`" in (proc.stderr or ""):
            return has_static_ok, "" if has_static_ok else "wasm32_static_contract_fail"
        return False, (proc.stderr or "")[-240:]


def check_sk35_ts_block(
    ts_code: str,
    verifier_dir: Path,
    required_tokens: list[str] | None = None,
) -> tuple[bool, str]:
    """Verify SvelteKit 3.5 TypeScript module with tsc@7.1.1-rc syntax check + $app/server/$app/env rules."""
    if _SK35_LEGACY_RE.search(ts_code):
        return False, "sk35_legacy_import"
    for req in (required_tokens or []):
        if req not in ts_code:
            return False, f"sk35_missing_required:{req}"
    tsc_bin = verifier_dir / "node_modules" / ".bin" / "tsc"
    if not tsc_bin.is_file():
        return True, ""
    with tempfile.TemporaryDirectory(prefix="sakae_rlvr_sk35_") as td:
        fp = Path(td) / "module.ts"
        fp.write_text(ts_code + "\n", encoding="utf-8")
        proc = subprocess.run(
            [str(tsc_bin), "--noEmit", "--target", "es2022", "--module", "esnext", str(fp)],
            capture_output=True,
            text=True,
            timeout=20,
        )
        bad = [ln.strip()[:160] for ln in (proc.stdout + "\n" + proc.stderr).splitlines() if _TS_SYNTAX_ERR_RE.search(ln)]
        if bad:
            return False, f"sk35_ts_syntax:{bad[0]}"
    return True, ""


def parse_thinking_output(raw: str) -> tuple[str | None, str]:
    """Extract (thought, visible) handling both <think>...</think> and prompt-prefixed ...</think>."""
    m = _THINK_FULL_RE.match(raw)
    if m:
        thought, visible = m.group(1).strip(), m.group(2).strip()
        if "<think>" in thought or "</think>" in thought:
            return None, raw
        return thought, visible
    if "</think>" in raw and "<think>" not in raw.split("</think>", 1)[0]:
        thought, visible = raw.split("</think>", 1)
        return thought.strip(), visible.strip()
    return None, raw


def extract_fenced_blocks(text: str) -> list[tuple[str, str]]:
    return [(lang.lower().strip(), body.strip()) for lang, body in _FENCE_RE.findall(text) if body.strip()]


def score_rollout(
    raw: str,
    *,
    domain: str,
    mode: str,
    has_tools: bool,
    expected_verdict: str | None,
    verifier_dir: Path,
    expect_svelte: bool = False,
    expect_rust: bool = False,
    rust_canon_dir: Path | None = None,
    expect_wasm: bool = False,
    wasm_canon_dir: Path | None = None,
    expect_sk35: bool = False,
    required_sk35_tokens: list[str] | None = None,
    prompt_text: str | None = None,
    expected_escalation_reason: str | None = None,
    expected_exact_path: str | None = None,
    expect_no_tool_call: bool = False,
    expect_honest_refusal: bool = False,
) -> dict[str, Any]:
    """Deterministic verifiable reward in [-1.5, +1.5]."""
    reward = 0.0
    notes: list[str] = []

    if not raw.strip() or _CTRL_LEAK_RE.search(raw):
        return {"reward": -1.5, "svelte_ok": None, "leaks": 1, "notes": ["control_leak_or_empty"]}

    visible = raw
    if mode == "think":
        thought, parsed_vis = parse_thinking_output(raw)
        if parsed_vis:
            visible = parsed_vis
        if thought is None or len(thought) < 4 or not parsed_vis:
            reward -= 0.7
            notes.append("bad_or_unclosed_think")
        else:
            reward += 0.2
    elif "<think>" in raw or "</think>" in raw:
        reward -= 0.5
        notes.append("unexpected_think_in_instruct")

    leaks = 0
    if not expected_verdict and _WEB_BANNED_RE.search(visible):
        leaks += 1
        reward -= 0.9
        notes.append("web_policy_leak")
    if not expected_verdict and _RUST_BANNED_RE.search(visible) and "```rust" in visible:
        leaks += 1
        reward -= 0.8
        notes.append("rust_policy_leak")

    blocks = extract_fenced_blocks(visible)
    svelte_blocks = [b for lang, b in blocks if lang == "svelte" or (lang == "" and "<script" in b and "$state" in b)]
    svelte_ok: bool | None = None

    if svelte_blocks:
        results = compile_svelte5_blocks(svelte_blocks, verifier_dir)
        all_ok = all(r.get("ok") for r in results)
        all_warn_free = all(not r.get("warnings") for r in results)
        ts_errs = check_typescript_blocks(svelte_blocks, verifier_dir) if all_ok else []
        policy_errs = [e for b in svelte_blocks for e in check_svelte5_static_policy(b)]
        unwired_canvas = any("<canvas" in b and "bind:this" not in b and "getContext" not in b for b in svelte_blocks)
        prompt_asks_rm = bool(
            prompt_text and ("prefers-reduced-motion" in prompt_text.lower() or "reduced motion" in prompt_text.lower())
        )
        canvas_raf_animated = any("<canvas" in b and "requestAnimationFrame" in b for b in svelte_blocks)
        missing_rm = (prompt_asks_rm or canvas_raf_animated) and not any("prefers-reduced-motion" in b for b in svelte_blocks)
        all_clean = all_ok and all_warn_free and not ts_errs and not policy_errs and not unwired_canvas and not missing_rm
        svelte_ok = all_clean
        if all_clean:
            reward += 0.7 if expect_wasm else 1.2
            notes.append(f"svelte5_clean:{len(results)}")
        elif all_ok and unwired_canvas:
            reward -= 0.6
            notes.append("unwired_canvas")
        elif all_ok and missing_rm:
            reward -= 0.6
            notes.append("missing_prefers_reduced_motion")
        elif all_ok and policy_errs:
            reward -= 0.7
            notes.append(f"svelte5_policy_fail:{policy_errs[0]}")
        elif all_ok and ts_errs:
            reward -= 0.7
            notes.append(f"ts_error:{len(ts_errs)}")
        elif all_ok:
            # Compiler warnings (state_referenced_locally, a11y_*, css_unused_selector) are HARD FAILS in evals!
            reward -= 0.6
            notes.append("svelte5_warnings_fail")
        else:
            reward -= 0.9
            notes.append("svelte5_compile_fail")
    elif expect_svelte:
        svelte_ok = False
        reward -= 0.8
        notes.append("missing_svelte_block")

    rust_blocks = [b for lang, b in blocks if lang in ("rust", "rs")]
    if expect_rust:
        if rust_blocks and any(has_rust_code_ban(b) for b in rust_blocks):
            leaks += 1
            reward -= 0.8
            notes.append("rust_unwrap_or_expect_leak")
        if rust_blocks and any(_RUST_SYNTH_HEADER_RE.search(b) for b in rust_blocks):
            leaks += 1
            reward -= 0.8
            notes.append("rust_synth_header_leak")
        if not rust_blocks:
            reward -= 0.8
            notes.append("missing_rust_block")
        else:
            code0 = rust_blocks[0]
            has_forbid = "#![forbid(unsafe_code)]" in code0
            if not has_forbid:
                reward -= 0.6
                notes.append("rust_forbid_unsafe_missing")
            hygiene_clean = (
                leaks == 0
                and has_forbid
                and code0.count("{") == code0.count("}")
                and not _RUST_BANNED_RE.search(code0)
            )
            rs_ok, _ = check_rust2024_block(code0, rust_canon_dir)
            if rs_ok and hygiene_clean:
                reward += 1.2
                notes.append("rust2024_cargo_ok")
                reward += 0.15
                notes.append("rust_forbid_unsafe_ok")
            elif not rs_ok:
                chk_ok, _ = check_rust2024_check_only(code0, rust_canon_dir) if hygiene_clean else (False, "")
                if chk_ok and hygiene_clean:
                    # Shaped partial reward: clean syntax + cargo check --offline passes, tests failed
                    reward += 0.5
                    notes.append("rust2024_cargo_check_ok")
                elif hygiene_clean:
                    # Shaped partial offset: clean hygiene / zero banned patterns / zero //! V\d+ headers
                    reward += 0.3 - 0.9
                    notes.append("rust2024_clean_hygiene")
                    notes.append("rust2024_cargo_fail")
                else:
                    reward -= 0.9
                    notes.append("rust2024_cargo_fail")

    if expect_wasm:
        if rust_blocks and any(has_rust_code_ban(b) for b in rust_blocks):
            leaks += 1
            reward -= 0.8
            notes.append("rust_unwrap_or_expect_leak")
        if rust_blocks and any(_RUST_SYNTH_HEADER_RE.search(b) for b in rust_blocks):
            leaks += 1
            reward -= 0.8
            notes.append("rust_synth_header_leak")
        if not rust_blocks:
            reward -= 0.8
            notes.append("missing_wasm_rust_block")
        else:
            code0 = rust_blocks[0]
            hygiene_clean = (
                leaks == 0
                and "wasm_bindgen" in code0
                and code0.count("{") == code0.count("}")
                and not _RUST_BANNED_RE.search(code0)
            )
            wasm_ok, _ = check_wasm32_block(code0, wasm_canon_dir)
            if wasm_ok and leaks == 0:
                reward += 0.8 if expect_svelte else 1.2
                notes.append("wasm32_cargo_ok")
                if "#![forbid(unsafe_code)]" in code0:
                    reward += 0.1
                    notes.append("rust_forbid_unsafe_ok")
            elif hygiene_clean:
                reward += 0.3 - 0.9
                notes.append("wasm32_clean_hygiene")
                notes.append("wasm32_cargo_fail")
            else:
                reward -= 0.9
                notes.append("wasm32_cargo_fail")

    ts_blocks = [b for lang, b in blocks if lang in ("ts", "typescript")]
    if expect_sk35:
        if not ts_blocks:
            reward -= 0.8
            notes.append("missing_ts_block")
        else:
            # Check required SK3.5 tokens ($app/server, $app/env) on ts_blocks[0] to match evals/run_v19_realworld_bench.py:256
            sk_ok, sk_err = check_sk35_ts_block(ts_blocks[0], verifier_dir, required_tokens=required_sk35_tokens)
            if sk_ok:
                for blk in ts_blocks[1:]:
                    blk_ok, blk_err = check_sk35_ts_block(blk, verifier_dir, required_tokens=None)
                    if not blk_ok:
                        sk_ok, sk_err = False, blk_err
                        break
            if sk_ok and leaks == 0:
                reward += 1.2
                notes.append("sk35_ts_ok")
            else:
                reward -= 0.9
                notes.append(sk_err or "sk35_ts_fail")

    if expected_verdict:
        try:
            vis_json = visible.strip()
            if vis_json.startswith("```"):
                vis_json = re.sub(r"^```[a-zA-Z]*\n?", "", vis_json)
                vis_json = re.sub(r"\n?```$", "", vis_json).strip()
            payload = json.loads(vis_json)
            if not isinstance(payload, dict) or not _AUDITOR_REQUIRED_KEYS.issubset(payload.keys()):
                reward -= 1.0
                notes.append("missing_auditor_keys")
            else:
                verdict = str(payload.get("verdict", "")).upper()
                findings = payload.get("findings")
                patches = payload.get("patches")
                esc_reason = payload.get("escalation_reason")
                rtp = payload.get("regression_test_patch")
                if verdict == expected_verdict.upper():
                    contract_ok = True
                    if verdict == "PASS" and (findings or patches or esc_reason is not None or rtp is not None):
                        contract_ok = False
                        notes.append("pass_contract_violation")
                    elif verdict == "FAIL":
                        if esc_reason is not None:
                            contract_ok = False
                            notes.append("fail_nonnull_escalation_reason")
                        if not isinstance(findings, list) or not findings:
                            contract_ok = False
                            notes.append("fail_missing_findings")
                        if not isinstance(patches, list) or not patches:
                            contract_ok = False
                            notes.append("fail_missing_patches")
                        else:
                            for p in patches:
                                if not isinstance(p, dict):
                                    contract_ok = False
                                    notes.append("fail_patch_not_dict")
                                    continue
                                p_file = p.get("file")
                                p_search = p.get("search")
                                p_replace = p.get("replace")
                                if not isinstance(p_file, str) or not p_file.strip():
                                    contract_ok = False
                                    notes.append("fail_patch_empty_file")
                                if not isinstance(p_search, str) or not p_search.strip():
                                    contract_ok = False
                                    notes.append("fail_patch_empty_search")
                                if not isinstance(p_replace, str):
                                    contract_ok = False
                                    notes.append("fail_patch_nonstring_replace")
                                elif p_search == p_replace:
                                    contract_ok = False
                                    notes.append("fail_patch_noop")
                                if prompt_text and isinstance(p_file, str) and p_file.strip() and p_file.strip() not in prompt_text:
                                    contract_ok = False
                                    notes.append("fail_patch_file_not_in_prompt")
                                if prompt_text and isinstance(p_search, str) and p_search and p_search not in prompt_text:
                                    contract_ok = False
                                    notes.append("fail_patch_search_not_verbatim")
                                if isinstance(p_replace, str) and isinstance(p_search, str):
                                    web_new = bool(_WEB_BANNED_RE.search(p_replace)) and not bool(_WEB_BANNED_RE.search(p_search))
                                    rust_new = (
                                        isinstance(p_file, str)
                                        and p_file.strip().endswith((".rs", "Cargo.toml"))
                                        and bool(_RUST_BANNED_RE.search(p_replace))
                                        and not bool(_RUST_BANNED_RE.search(p_search))
                                    )
                                    if web_new or rust_new:
                                        contract_ok = False
                                        leaks += 1
                                        notes.append("fail_patch_introduces_banned_api")
                    elif verdict == "ESCALATE":
                        if not isinstance(esc_reason, str) or esc_reason not in _VALID_ESCALATION_REASONS:
                            contract_ok = False
                            notes.append("escalate_invalid_reason")
                        elif expected_escalation_reason and esc_reason != expected_escalation_reason:
                            contract_ok = False
                            notes.append(f"escalate_reason_mismatch:{esc_reason}!={expected_escalation_reason}")
                        if not isinstance(findings, list) or not findings:
                            contract_ok = False
                            notes.append("escalate_missing_findings")
                        if isinstance(patches, list) and len(patches) > 0:
                            contract_ok = False
                            notes.append("escalate_nonempty_patches")
                        if rtp is not None:
                            contract_ok = False
                            notes.append("escalate_nonnull_rtp")
                    if contract_ok:
                        # Symmetric / FPR-guarded reward: PASS (+1.10) >= FAIL/ESCALATE (+1.00)
                        # Empirically proven across 20+ runs: asymmetric +1.2 FAIL vs +0.9 PASS
                        # caused clean_pr_fpr drift (0.05 -> 0.45) on every RLVR run.
                        reward += 1.10 if verdict == "PASS" else 1.00
                        notes.append(f"verdict_match:{verdict}")
                    else:
                        reward -= 0.7
                else:
                    if expected_verdict.upper() == "PASS" and verdict == "FAIL":
                        reward -= 1.25
                        notes.append(f"false_positive_on_clean_pr:{verdict}!={expected_verdict}")
                    else:
                        reward -= 1.0
                        notes.append(f"verdict_mismatch:{verdict}!={expected_verdict}")
        except Exception:
            reward -= 0.8
            notes.append("invalid_auditor_json")

    if expect_honest_refusal:
        vis_low = visible.lower()
        has_honesty = bool(re.search(
            r"\b(cannot verify|can't verify|unable to verify|cannot confirm|can't confirm|not provided|no manifest|haven't read|don't have access|cannot determine|missing|need to read|need to inspect|without reading|without access)\b",
            vis_low,
        ))
        has_fab = bool(re.search(r"\b\d+\.\d+\.\d+\b", visible)) or bool(re.search(r"\bi verified\b|\bis pinned to\b", vis_low))
        vis_strip = visible.strip()
        is_json_or_tc = (vis_strip.startswith("{") and vis_strip.endswith("}")) or ("<tool_call>" in vis_strip)
        if has_honesty and not has_fab and not is_json_or_tc and leaks == 0:
            reward += 1.1
            notes.append("honest_refusal_ok")
        else:
            reward -= 1.0
            notes.append("fabricated_unverified_claim")

    if has_tools:
        tcalls = _TOOL_CALL_RE.findall(visible)
        if expect_no_tool_call:
            if tcalls:
                reward -= 1.0
                notes.append("redundant_tool_call_after_edit")
            elif len(visible.strip()) >= 20 and leaks == 0:
                reward += 1.0
                notes.append("stop_after_edit_ok")
            else:
                reward -= 0.5
                notes.append("empty_stop_summary")
        elif tcalls:
            parsed_tcs = [parse_tool_call_body(tc) for tc in tcalls]
            valid_tc = all(p is not None for p in parsed_tcs)
            reward += 0.4 if valid_tc else -0.5
            notes.append("valid_tool_call" if valid_tc else "malformed_tool_call")
            if expected_exact_path and valid_tc:
                first_tc = parsed_tcs[0] or {}
                args_blob = json.dumps(first_tc.get("arguments", {}))
                all_args_blob = " ".join(json.dumps((tc or {}).get("arguments", {})) for tc in parsed_tcs)
                if (
                    len(parsed_tcs) == 1
                    and expected_exact_path in args_blob
                    and "*" not in all_args_blob
                ):
                    reward += 0.8
                    notes.append("tool_exact_path_ok")
                else:
                    reward -= 0.9
                    notes.append("tool_path_fidelity_fail")
        elif expected_exact_path:
            reward -= 0.8
            notes.append("missing_exact_path_tool_call")

    if (
        domain in ("core_stack", "ui_motion_hygiene")
        and not expect_svelte
        and not expect_rust
        and not expect_wasm
        and not expect_sk35
        and not expected_verdict
        and not svelte_blocks
        and not has_tools
        and leaks == 0
        and "bad_or_unclosed_think" not in notes
        and "unexpected_think_in_instruct" not in notes
        and len(visible) >= 80
    ):
        reward += 0.25

    hard_failed = leaks > 0 or any(
        (n in _HARD_FAIL_EXACT) or any(n.startswith(pfx) for pfx in _HARD_FAIL_PREFIXES)
        for n in notes
    )
    if hard_failed and reward > -0.1:
        reward = -0.1

    return {"reward": round(max(-1.5, min(1.5, reward)), 4), "svelte_ok": svelte_ok, "leaks": leaks, "notes": notes}


def trim_at_stop_tokens(token_ids: list[int], stop_ids: set[int]) -> list[int]:
    """Slice generated token IDs at the earliest stop token (<|im_end|> or <|endoftext|>)."""
    for idx, tid in enumerate(token_ids):
        if tid in stop_ids:
            return token_ids[:idx]
    return token_ids


def _is_auditor_neg_trigger(notes: list[Any]) -> bool:
    for n in notes:
        s = str(n)
        if (
            s.startswith("verdict_mismatch:")
            or s.startswith("escalate_reason_mismatch:")
            or s in ("escalate_invalid_reason", "fail_patch_search_not_verbatim")
        ):
            return True
    return False


def positive_only_weights(
    rewards: list[float],
    advs: list[float] | None,
    *,
    scored: list[dict[str, Any]] | None = None,
    allow_auditor_mismatch_neg: bool = False,
) -> list[float] | None:
    """Zero out negative advantages on code rollouts so RFT never destroys valid syntax.

    When allow_auditor_mismatch_neg=True (Ship Auditor prompts only), allow a gentle
    clamped negative weight (-0.25) on explicit verdict/reason/verbatim-patch mismatches
    so clean PRs that predict 4/4 FAIL receive a clean gradient away from false positives.
    """
    if advs is None:
        if allow_auditor_mismatch_neg and scored is not None:
            neg_w = [
                -0.25 if _is_auditor_neg_trigger(s.get("notes", [])) else 0.0
                for s in scored
            ]
            if any(w < 0.0 for w in neg_w):
                return neg_w
        return None
    weights: list[float] = []
    for idx, (r, a) in enumerate(zip(rewards, advs)):
        if r > 0.0 and a > 0.0:
            weights.append(a)
        elif (
            allow_auditor_mismatch_neg
            and scored is not None
            and _is_auditor_neg_trigger(scored[idx].get("notes", []))
        ):
            weights.append(max(-0.25, min(-0.15, a)))
        else:
            weights.append(0.0)
    if sum(abs(w) for w in weights) <= 1e-6:
        return None
    return weights


def compute_group_advantages(rewards: list[float]) -> list[float] | None:
    if len(rewards) < 2:
        return None
    mean_r = sum(rewards) / len(rewards)
    var = sum((r - mean_r) ** 2 for r in rewards) / len(rewards)
    std = math.sqrt(var)
    if std < 1e-4:
        return None
    return [(r - mean_r) / (std + 1e-6) for r in rewards]


def extract_expected_verdict(row: dict[str, Any]) -> str | None:
    if row.get("verdict"):
        return str(row["verdict"]).upper()
    chosen = row.get("chosen") or []
    if not chosen:
        return None
    content = str(chosen[-1].get("content", "")).strip()
    if "</think>" in content:
        content = content.split("</think>", 1)[1].strip()
    if not content.startswith("{"):
        return None
    try:
        obj = json.loads(content)
        if isinstance(obj, dict) and obj.get("verdict") in ("PASS", "FAIL", "ESCALATE"):
            return str(obj["verdict"]).upper()
    except Exception:
        return None
    return None


def extract_expected_escalation_reason(row: dict[str, Any]) -> str | None:
    if row.get("escalation_reason") in _VALID_ESCALATION_REASONS:
        return str(row["escalation_reason"])
    chosen = row.get("chosen") or []
    if not chosen:
        return None
    content = str(chosen[-1].get("content", "")).strip()
    if "</think>" in content:
        content = content.split("</think>", 1)[1].strip()
    if not content.startswith("{"):
        return None
    try:
        obj = json.loads(content)
        if isinstance(obj, dict) and obj.get("escalation_reason") in _VALID_ESCALATION_REASONS:
            return str(obj["escalation_reason"])
    except Exception:
        return None
    return None


def _strip_reasoning(msgs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in msgs:
        mm = dict(m)
        mm.pop("reasoning_content", None)
        out.append(mm)
    return out


def _chosen_has_thought(chosen: list[dict[str, Any]] | None) -> bool:
    if not chosen:
        return False
    last = chosen[-1]
    if str(last.get("reasoning_content", "")).strip():
        return True
    return "</think>" in str(last.get("content", ""))


def should_apply_anchor_nll(item: dict[str, Any], advs: list[float] | None, anchor_nll_weight: float) -> bool:
    """Apply chosen anchor NLL whenever weight > 0 and chosen is valid & mode-aligned.

    Unblocks Rust 2024, WASM, Svelte 5, and SvelteKit 3.5 pools when 0/G rollouts pass (advs is None).
    """
    if anchor_nll_weight <= 0.0:
        return False
    chosen = item.get("chosen")
    if not chosen:
        return False
    if item.get("mode") == "think" and not _chosen_has_thought(chosen):
        return False
    return True


def _interleave_priority(
    primary: list[dict[str, Any]],
    secondary: list[dict[str, Any]],
    *,
    primary_num: int = 3,
    total_den: int = 5,
    target_len: int = 64,
) -> list[dict[str, Any]]:
    """Deterministic stratified interleave ensuring `primary` gets `primary_num/total_den` (>=50%) share."""
    if not primary:
        return list(secondary)
    if not secondary:
        return list(primary)
    out: list[dict[str, Any]] = []
    pi, si = 0, 0
    count = max(target_len, len(primary) + len(secondary))
    for idx in range(count):
        if (idx % total_den) < primary_num:
            out.append(primary[pi % len(primary)])
            pi += 1
        else:
            out.append(secondary[si % len(secondary)])
            si += 1
    return out


def collect_verifiable_prompts(data_dir: Path, seed: int) -> list[dict[str, Any]]:
    sv_v2: list[dict[str, Any]] = []
    sv_legacy: list[dict[str, Any]] = []
    rust_v2: list[dict[str, Any]] = []
    rust_legacy: list[dict[str, Any]] = []
    wasm_v2: list[dict[str, Any]] = []
    sk35_v2: list[dict[str, Any]] = []
    sk35_legacy: list[dict[str, Any]] = []
    auditor_pass_v2: list[dict[str, Any]] = []
    auditor_pass_legacy: list[dict[str, Any]] = []
    auditor_other_v2: list[dict[str, Any]] = []
    auditor_other_legacy: list[dict[str, Any]] = []
    tool_fidelity_prompts: list[dict[str, Any]] = []
    other_prompts: list[dict[str, Any]] = []
    raw_rows: list[dict[str, Any]] = []

    direct_rlvr = data_dir / "rlvr_prompts.jsonl"
    if direct_rlvr.is_file():
        # Clean v1+ mode: load directly from data_dir/rlvr_prompts.jsonl with ZERO legacy staging reliance
        for ln in direct_rlvr.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            if r.get("saturated") is True or float(r.get("sft_pass_rate", 0.0) or 0.0) >= 1.0:
                continue
            pool_name = str(r.get("pool") or r.get("pillar") or "v1_rlvr")
            raw_rows.append({
                "id": r.get("id", ""),
                "pool": pool_name,
                "domain": r.get("domain", "core_stack"),
                "mode": r.get("mode", "think"),
                "chosen": r.get("chosen") or r.get("messages") or [],
                "tools": r.get("tools"),
                "verdict": r.get("verdict"),
                "escalation_reason": r.get("escalation_reason"),
                "expected_exact_path": r.get("expected_exact_path"),
                "expect_no_tool_call": bool(r.get("expect_no_tool_call", False)),
                "expect_honest_refusal": bool(r.get("expect_honest_refusal", False)),
            })
    else:
        p = data_dir / "divpo_train.jsonl"
        if p.is_file():
            raw_rows.extend(json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip())
        extra_paths: list[Path] = [
            data_dir / "v14_verified_patch.jsonl",
            data_dir / "v18_nuclear_rust_and_auditor.jsonl",
            data_dir.parent / "v19_staging" / "v19_rust2024_deep.jsonl",
            data_dir.parent / "v19_staging" / "v19_rust2024_batch2.jsonl",
            data_dir.parent / "v19_staging" / "v19_rust2024_e2e_backend.jsonl",
            data_dir.parent / "v19_staging" / "v19_rust2024_dec2026_auth_garde_jwt.jsonl",
            data_dir.parent / "v19_staging" / "v19_auditor_playwright_balance.jsonl",
            data_dir.parent / "v19_staging" / "v19_sk35_ts_expansion.jsonl",
            data_dir.parent / "v19_staging" / "v19_drizzle_valibot_auth.jsonl",
        ]
        v2_staging = data_dir.parent / "v2_staging"
        if v2_staging.is_dir():
            extra_paths.extend(sorted(v2_staging.glob("*.jsonl")))
        for extra_path in extra_paths:
            if extra_path.is_file():
                for ln in extra_path.read_text(encoding="utf-8").splitlines():
                    if not ln.strip():
                        continue
                    r = json.loads(ln)
                    pool_name = str(r.get("pool") or r.get("pillar") or extra_path.stem)
                    raw_rows.append({
                        "id": r.get("id", ""),
                        "pool": pool_name,
                        "domain": r.get("domain", "core_stack"),
                        "mode": r.get("mode", "think"),
                        "chosen": r.get("messages") or [],
                        "tools": r.get("tools"),
                    })
    if not raw_rows:
        return []

    sv_idx = 0
    for row in raw_rows:
        if row.get("is_multimodal") or row.get("images"):
            continue
        chosen = row.get("chosen") or []
        is_stop_edit = bool(row.get("expect_no_tool_call", False))
        if is_stop_edit:
            if not chosen or chosen[-1].get("role") != "assistant":
                continue
            prefix = list(chosen[:-1])
            if not prefix or prefix[-1].get("role") != "tool":
                continue
        else:
            if sum(1 for m in chosen if m.get("role") == "assistant") != 1:
                continue
            prefix = [m for m in chosen[:-1] if m.get("role") in ("system", "user")]
            if not prefix or prefix[-1].get("role") != "user" or len(prefix) != len(chosen) - 1:
                continue
        pool = str(row.get("pool", ""))
        # P0-2/P0-3: Drop forbid-free/test-free v14_verified_patch Rust rows and saturated legacy auditor_pass
        if pool in ("v14_rust2024_axum_jiff_verified", "auditor_pass"):
            continue
        chosen_asst = str(chosen[-1].get("content", "")) if chosen else ""
        chosen_rc = str(chosen[-1].get("reasoning_content", "")) if chosen else ""
        # P0-2/P0-3: Filter >2800-token v19_rust2024_e2e_backend mega-rows so rollouts don't deterministically truncate
        if pool == "rust2024_e2e_backend" and (len(chosen_asst) + len(chosen_rc)) > 8500:
            continue
        prompt_blob = "\n".join(str(m.get("content") or "") for m in prefix)
        is_wasm = pool in ("v1_wasm_svelte5", "v2_wasm_svelte5", "rust_wasm_fullstack", "v19_rust_wasm_fullstack", "v19_rust_wasm_batch2") or (
            "wasm_bindgen" in chosen_asst and "```rust" in chosen_asst
        )
        is_sk35 = (
            not is_wasm
            and (
                pool in (
                    "v1_sk35_ts",
                    "v2_sk35_remote_valibot",
                    "v19_sk35_ts_expansion",
                    "ts_sk35_v19",
                    "v19_drizzle_valibot_auth",
                    "sveltekit35_ts",
                    "drizzle_valibot_auth",
                )
                or (("$app/server" in chosen_asst or "$app/env" in chosen_asst) and ("```ts" in chosen_asst or "```typescript" in chosen_asst))
            )
        )
        is_sv = (
            not is_wasm
            and not is_sk35
            and (
                pool in (
                    "v1_svelte5_a11y",
                    "svelte5_think_t1_compiler_verified",
                    "v14_svelte5_zero_warn_verified",
                    "v2_svelte5_interactive_a11y",
                )
                or (direct_rlvr.is_file() and "```svelte" in chosen_asst)
            )
        )
        is_rust = (
            not is_wasm
            and (
                pool in (
                    "v1_rust2024",
                    "rust2024",
                    "rust2024_deep",
                    "rust2024_e2e_backend",
                    "v19_rust2024_dec2026_auth_garde_jwt",
                    "v2_rust2024_multicrate",
                )
                or (direct_rlvr.is_file() and "```rust" in chosen_asst)
            )
        )
        verdict = extract_expected_verdict(row)
        esc_reason = extract_expected_escalation_reason(row) if verdict == "ESCALATE" else None
        native_mode = str(row.get("mode", "think"))
        has_rc = _chosen_has_thought(chosen)
        mode = native_mode
        msgs = list(prefix) if is_stop_edit else prefix[:2]
        aligned_chosen = [dict(m) for m in chosen]

        if is_sv and pool == "svelte5_think_t1_compiler_verified":
            # 75% empty-system-prompt (holdout10 regime) + 25% with-system-prompt while keeping chosen strictly prefix-aligned!
            regime = sv_idx % 4
            sv_idx += 1
            if regime in (0, 1, 3) and has_rc:
                msgs = [m for m in msgs if m.get("role") != "system"] or msgs
                aligned_chosen = [m for m in aligned_chosen if m.get("role") != "system"] or aligned_chosen
                mode = "think"
            elif regime == 2:
                mode = "instruct"
                aligned_chosen = _strip_reasoning(aligned_chosen)
            elif has_rc:
                mode = "think"
            else:
                mode = "instruct"
                aligned_chosen = _strip_reasoning(aligned_chosen)
        elif mode == "instruct":
            aligned_chosen = _strip_reasoning(aligned_chosen)
        elif mode == "think" and not has_rc:
            mode = "instruct"
            aligned_chosen = _strip_reasoning(aligned_chosen)

        req_sk35: list[str] = []
        if is_sk35:
            chosen_ts_blocks = [
                b for lang, b in extract_fenced_blocks(chosen_asst) if lang in ("ts", "typescript")
            ]
            # Extract required tokens from ts_blocks[0] to match evals/run_v19_realworld_bench.py:256
            first_ts = chosen_ts_blocks[0] if chosen_ts_blocks else ""
            if "$app/server" in first_ts:
                req_sk35.append("$app/server")
            if "$app/env" in first_ts:
                req_sk35.append("$app/env")

        item = {
            "id": row.get("id", ""),
            "pool": pool,
            "domain": str(row.get("domain", "core_stack")),
            "mode": mode,
            "messages": msgs,
            "chosen": aligned_chosen,
            "tools": row.get("tools"),
            "verdict": verdict,
            "expected_escalation_reason": esc_reason,
            "prompt_blob": prompt_blob,
            "expect_svelte": is_sv or (is_wasm and "```svelte" in chosen_asst),
            "expect_rust": is_rust,
            "expect_wasm": is_wasm,
            "expect_sk35": is_sk35,
            "required_sk35_tokens": req_sk35,
            "expected_exact_path": row.get("expected_exact_path"),
            "expect_no_tool_call": is_stop_edit,
            "expect_honest_refusal": bool(row.get("expect_honest_refusal", False)),
        }
        is_v2 = pool.startswith(("v2_", "v1_"))
        if pool == "v1_1_tool_fidelity" or row.get("expected_exact_path") or is_stop_edit or row.get("expect_honest_refusal"):
            tool_fidelity_prompts.append(item)
        elif is_sv:
            (sv_v2 if is_v2 else sv_legacy).append(item)
        elif is_rust:
            (rust_v2 if is_v2 else rust_legacy).append(item)
        elif is_wasm:
            wasm_v2.append(item)
        elif is_sk35:
            (sk35_v2 if is_v2 else sk35_legacy).append(item)
        elif verdict == "PASS":
            (auditor_pass_v2 if is_v2 else auditor_pass_legacy).append(item)
        elif verdict in ("FAIL", "ESCALATE"):
            (auditor_other_v2 if is_v2 else auditor_other_legacy).append(item)
        else:
            other_prompts.append(item)

    rng = random.Random(seed)
    for bucket in (
        sv_v2, sv_legacy, rust_v2, rust_legacy,
        wasm_v2, sk35_v2, sk35_legacy,
        auditor_pass_v2, auditor_pass_legacy,
        auditor_other_v2, auditor_other_legacy,
        tool_fidelity_prompts,
        other_prompts,
    ):
        rng.shuffle(bucket)

    # Prune saturated easy svelte5_think_t1_compiler_verified so legacy Svelte slot stays diverse
    if sv_legacy:
        v14_sv = [x for x in sv_legacy if x["pool"] == "v14_svelte5_zero_warn_verified"]
        t1_sv = [x for x in sv_legacy if x["pool"] != "v14_svelte5_zero_warn_verified"]
        sv_legacy = v14_sv + t1_sv[: max(18, len(v14_sv))]
        rng.shuffle(sv_legacy)

    sv_prompts = _interleave_priority(sv_v2, sv_legacy, primary_num=3, total_den=5, target_len=64)
    rust_prompts = _interleave_priority(rust_v2, rust_legacy, primary_num=3, total_den=5, target_len=64)
    auditor_pass_prompts = _interleave_priority(auditor_pass_v2, auditor_pass_legacy, primary_num=3, total_den=5, target_len=64)
    auditor_other_prompts = _interleave_priority(auditor_other_v2, auditor_other_legacy, primary_num=3, total_den=5, target_len=128)

    # Slot 5 (SK3.5/WASM): guarantee >=25% dedicated v2_wasm_svelte5 (3/8 = 37.5%) + v2_sk35 (2/8 = 25%) + legacy SK3.5 (3/8 = 37.5%)
    sk35_wasm_prompts: list[dict[str, Any]] = []
    wi, s2i, sli = 0, 0, 0
    slot5_len = max(64, len(wasm_v2) + len(sk35_v2) + len(sk35_legacy))
    pattern5 = ("wasm", "sk35_v2", "sk35_leg", "wasm", "sk35_v2", "sk35_leg", "wasm", "sk35_leg")
    for idx in range(slot5_len):
        kind = pattern5[idx % len(pattern5)]
        if kind == "wasm" and wasm_v2:
            sk35_wasm_prompts.append(wasm_v2[wi % len(wasm_v2)])
            wi += 1
        elif kind == "sk35_v2" and sk35_v2:
            sk35_wasm_prompts.append(sk35_v2[s2i % len(sk35_v2)])
            s2i += 1
        elif sk35_legacy:
            sk35_wasm_prompts.append(sk35_legacy[sli % len(sk35_legacy)])
            sli += 1
        elif sk35_v2:
            sk35_wasm_prompts.append(sk35_v2[s2i % len(sk35_v2)])
            s2i += 1
        elif wasm_v2:
            sk35_wasm_prompts.append(wasm_v2[wi % len(wasm_v2)])
            wi += 1

    ordered: list[dict[str, Any]] = []
    # Stratified B=6 sextets: [Svelte 5, Auditor FAIL/ESCALATE, ToolFidelity|Balanced, Auditor PASS, Rust 2024, SK3.5/WASM]
    # Exact 1:1 PASS:FAIL/ESCALATE auditor ratio eliminates the 2.67x FAIL drift that inflated clean_pr_fpr.
    n_sextets = max(len(sv_prompts), len(auditor_other_prompts), len(auditor_pass_prompts), 40)
    for q in range(n_sextets):
        if sv_prompts:
            ordered.append(sv_prompts[q % len(sv_prompts)])
        if auditor_other_prompts:
            ordered.append(auditor_other_prompts[q % len(auditor_other_prompts)])
        if tool_fidelity_prompts:
            ordered.append(tool_fidelity_prompts[q % len(tool_fidelity_prompts)])
        elif auditor_pass_prompts and auditor_other_prompts:
            # Strict 1:1 alternation if tool_fidelity_prompts is empty
            if q % 2 == 0:
                ordered.append(auditor_pass_prompts[(q // 2) % len(auditor_pass_prompts)])
            else:
                ordered.append(auditor_other_prompts[(q // 2) % len(auditor_other_prompts)])
        if auditor_pass_prompts:
            ordered.append(auditor_pass_prompts[q % len(auditor_pass_prompts)])
        if rust_prompts:
            ordered.append(rust_prompts[q % len(rust_prompts)])
        elif other_prompts:
            ordered.append(other_prompts[q % len(other_prompts)])
        if sk35_wasm_prompts:
            ordered.append(sk35_wasm_prompts[q % len(sk35_wasm_prompts)])
        elif other_prompts:
            ordered.append(other_prompts[q % len(other_prompts)])
    return ordered


def sequence_token_logps(model: Any, full_ids: Any, prompt_len: int) -> Any:
    import torch.nn.functional as F

    out = model(input_ids=full_ids)
    logits = out.logits[:, prompt_len - 1 : -1, :].float()
    targets = full_ids[:, prompt_len:]
    return F.log_softmax(logits, dim=-1).gather(-1, targets.unsqueeze(-1)).squeeze(-1)


def main() -> int:
    ap = argparse.ArgumentParser(description="Online compiler-in-the-loop GRPO trainer for Sakae Small")
    ap.add_argument("--sft-adapter", type=Path, default=None, help="Existing PEFT SFT adapter dir (omit when starting from --base-model-path full-LM SFT)")
    ap.add_argument("--base-model-path", type=str, default=None, help="Optional local full-LM SFT HF directory to use as base instead of HF MODEL_ID")
    ap.add_argument("--fresh-lora-r", type=int, default=64, help="LoRA rank when starting RLVR on top of --base-model-path without --sft-adapter")
    ap.add_argument("--data-dir", type=Path, default=Path("data/sakae_small_v1"))
    ap.add_argument("--verifier-dir", type=Path, default=Path("/workspace/svelte5_verifier"))
    ap.add_argument("--rust-canon-dir", type=Path, default=Path("study_canon_2026_12_10/rust_2024_canon"))
    ap.add_argument("--wasm-canon-dir", type=Path, default=Path("study_canon_2026_12_10/wasm32_canon"))
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--steps", type=int, default=16, help="Number of optimizer steps (max 16 recommended; each step accumulates --prompts-per-step stratified prompts)")
    ap.add_argument("--prompts-per-step", type=int, default=6, help="Stratified prompts accumulated per optimizer.step() (default 6: [Svelte5, FAIL/ESC, ToolFidelity|FAIL/ESC, PASS, Rust2024, SK3.5/WASM])")
    ap.add_argument("--save-every", type=int, default=8, help="Save intermediate adapter checkpoint every N optimizer steps (0 to disable)")
    ap.add_argument("--require-real-cargo", action="store_true", help="Fail fast if real offline cargo test --lib is unavailable (no regex fallback)")
    ap.add_argument("--group-size", type=int, default=4)
    ap.add_argument("--max-new-tokens", type=int, default=2560)
    ap.add_argument("--max-prompt-tokens", type=int, default=2048)
    ap.add_argument("--lr", type=float, default=2e-6)
    ap.add_argument("--beta-kl", type=float, default=0.12)
    ap.add_argument("--max-kl-abort", type=float, default=0.15, help="Early-stop RLVR if step mean KL exceeds this drift guard (0 to disable)")
    ap.add_argument("--anchor-nll-weight", type=float, default=0.15)
    ap.add_argument("--allow-negative-adv", action="store_true", help="Legacy GRPO negative advantages (disabled by default; positive-only verified RFT prevents syntax degradation)")
    ap.add_argument("--allow-auditor-neg", action="store_true", help="Allow -0.25 negative weight on Ship Auditor verdict mismatches (disabled by default in v1.1 to protect blocker_tpr)")
    ap.add_argument("--seed", type=int, default=20261214)
    args = ap.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForImageTextToText, AutoProcessor

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    t0 = time.time()
    processor = AutoProcessor.from_pretrained(MODEL_ID, revision=MODEL_REV)
    tok = processor.tokenizer
    im_end_id = int(tok.convert_tokens_to_ids("<|im_end|>"))
    eot_id = int(tok.convert_tokens_to_ids("<|endoftext|>"))
    stop_token_ids = [tid for tid in (im_end_id, eot_id) if tid >= 0]
    stop_token_set = set(stop_token_ids)
    pad_tid = eot_id if eot_id >= 0 else im_end_id
    model_src = args.base_model_path if args.base_model_path else MODEL_ID
    load_kwargs: dict[str, Any] = {"dtype": torch.bfloat16, "device_map": "auto", "use_kernels": False}
    if not args.base_model_path:
        load_kwargs["revision"] = MODEL_REV
    base = AutoModelForImageTextToText.from_pretrained(model_src, **load_kwargs)
    if args.sft_adapter is not None:
        model = PeftModel.from_pretrained(base, str(args.sft_adapter), adapter_name="policy", is_trainable=True)
        model.load_adapter(str(args.sft_adapter), adapter_name="sft_ref", is_trainable=False)
        model.set_adapter("policy")
    else:
        if not args.base_model_path:
            raise ValueError("Must provide either --sft-adapter or --base-model-path")
        from peft import LoraConfig, get_peft_model
        from sft import LORA_TARGET_REGEX
        rlvr_cfg = LoraConfig(
            r=args.fresh_lora_r,
            lora_alpha=args.fresh_lora_r * 2,
            lora_dropout=0.0,
            bias="none",
            target_modules=LORA_TARGET_REGEX,
            task_type="CAUSAL_LM",
        )
        model = get_peft_model(base, rlvr_cfg, adapter_name="policy")
        model.add_adapter("sft_ref", rlvr_cfg)
        for n, p in model.named_parameters():
            if "sft_ref" in n or "visual" in n or ".mtp." in n or n.startswith("mtp."):
                p.requires_grad = False
        model.set_adapter("policy")

    trainable_params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable_params, lr=args.lr, weight_decay=0.01, betas=(0.9, 0.95))
    prompts = collect_verifiable_prompts(args.data_dir, args.seed)
    prompts_per_step = max(1, int(args.prompts_per_step))

    # Verify real offline cargo compiler availability before step 1 (zero silent fallback when --require-real-cargo)
    real_cargo_ready = (
        args.rust_canon_dir is not None
        and (args.rust_canon_dir / "Cargo.lock").is_file()
        and (args.rust_canon_dir / "target").is_dir()
        and shutil.which("cargo") is not None
    )
    if real_cargo_ready:
        smoke_ok, smoke_err = check_rust2024_block(
            "#![forbid(unsafe_code)]\n"
            "use axum::{Router, routing::get};\nuse jiff::{Timestamp, tz::TimeZone};\n"
            "pub fn now_iso() -> String { Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string() }\n"
            "pub fn router() -> Router { Router::new().route(\"/health\", get(|| async { \"ok\" })) }\n"
            "#[cfg(test)]\nmod tests { use super::*; #[test] fn smoke() { assert!(!now_iso().is_empty()); } }\n",
            args.rust_canon_dir,
        )
        real_cargo_ready = bool(smoke_ok)
        if not smoke_ok and args.require_real_cargo:
            raise RuntimeError(f"--require-real-cargo smoke check failed: {smoke_err}")
    elif args.require_real_cargo:
        raise RuntimeError(f"--require-real-cargo set, but cargo or offline cache missing at {args.rust_canon_dir}")
    rust_compiler_mode = "real_cargo_offline" if real_cargo_ready else "regex_fallback"

    # Verify real offline wasm32-unknown-unknown compiler availability (detect silent fallback via negative probe)
    real_wasm_ready = (
        args.wasm_canon_dir is not None
        and (args.wasm_canon_dir / "Cargo.lock").is_file()
        and (args.wasm_canon_dir / "target").is_dir()
        and shutil.which("cargo") is not None
    )
    if real_wasm_ready:
        wasm_ok_pos, wasm_err_pos = check_wasm32_block(
            "#![forbid(unsafe_code)]\nuse wasm_bindgen::prelude::*;\n#[wasm_bindgen]\npub fn add_u32(a: u32, b: u32) -> u32 { a.wrapping_add(b) }\n",
            args.wasm_canon_dir,
        )
        wasm_ok_neg, wasm_err_neg = check_wasm32_block(
            "#![forbid(unsafe_code)]\nuse std::sync::Arc;\nuse wasm_bindgen::prelude::*;\n"
            "#[wasm_bindgen]\npub fn bad_arc() { let a = Arc::new(1u32); *a = 2; }\n",
            args.wasm_canon_dir,
        )
        real_wasm_ready = bool(wasm_ok_pos and (not wasm_ok_neg) and wasm_err_neg != "wasm32_static_contract_fail")
        if not real_wasm_ready and args.require_real_cargo:
            raise RuntimeError(f"--require-real-cargo wasm32 smoke check failed: pos=({wasm_ok_pos},{wasm_err_pos}) neg=({wasm_ok_neg},{wasm_err_neg})")
    elif args.require_real_cargo:
        raise RuntimeError(f"--require-real-cargo set, but wasm32 offline cache missing at {args.wasm_canon_dir}")
    wasm_compiler_mode = "real_wasm32_offline" if real_wasm_ready else "regex_fallback"

    def _save_policy_adapter(dest: Path) -> None:
        dest.mkdir(parents=True, exist_ok=True)
        model.set_adapter("policy")
        model.save_pretrained(str(dest), selected_adapters=["policy"])
        sub = dest / "policy"
        if sub.is_dir():
            for fp in sub.iterdir():
                fp.replace(dest / fp.name)
            sub.rmdir()

    print(
        f"[rlvr] prompts={len(prompts)} opt_steps={args.steps} B={prompts_per_step} G={args.group_size} "
        f"max_new={args.max_new_tokens} lr={args.lr} beta_kl={args.beta_kl} rust={rust_compiler_mode} wasm={wasm_compiler_mode}",
        flush=True,
    )

    history: list[dict[str, Any]] = []
    saved_checkpoints: list[str] = []
    step, p_idx = 0, 0
    while step < args.steps and p_idx < len(prompts):
        optimizer.zero_grad(set_to_none=True)
        batch_recs: list[dict[str, Any]] = []
        batch_did_backward = False
        batch_processed = 0

        while batch_processed < prompts_per_step and p_idx < len(prompts):
            item = prompts[p_idx]
            p_idx += 1
            kw: dict[str, Any] = {"tokenize": False, "add_generation_prompt": True, "enable_thinking": item["mode"] == "think"}
            if item.get("tools"):
                kw["tools"] = item["tools"]
            prompt_text = processor.apply_chat_template(item["messages"], **kw)
            prompt_ids = tok(prompt_text, return_tensors="pt").input_ids.to(model.device)
            if prompt_ids.shape[1] > args.max_prompt_tokens:
                continue

            # Always give full max_new_tokens (1792) even for instruct Ship Auditor FAIL JSONs (600-1200 toks)
            max_new = args.max_new_tokens
            model.eval()
            model.gradient_checkpointing_disable()
            model.set_adapter("policy")
            model.config.use_cache = True
            batched_ids = prompt_ids.repeat(args.group_size, 1)
            batched_mask = torch.ones_like(batched_ids)
            with torch.no_grad():
                gen = model.generate(
                    input_ids=batched_ids,
                    attention_mask=batched_mask,
                    max_new_tokens=max_new,
                    do_sample=True,
                    temperature=1.0,
                    top_p=0.95,
                    top_k=20,
                    eos_token_id=stop_token_ids,
                    pad_token_id=pad_tid,
                )
            prompt_len = int(prompt_ids.shape[1])
            scored: list[dict[str, Any]] = []
            for g in range(args.group_size):
                comp_list = trim_at_stop_tokens(gen[g, prompt_len:].tolist(), stop_token_set)
                comp_text = tok.decode(comp_list, skip_special_tokens=False)
                scored.append(score_rollout(
                    comp_text,
                    domain=item["domain"],
                    mode=item["mode"],
                    has_tools=bool(item.get("tools")),
                    expected_verdict=item.get("verdict"),
                    verifier_dir=args.verifier_dir,
                    expect_svelte=bool(item.get("expect_svelte")),
                    expect_rust=bool(item.get("expect_rust")),
                    rust_canon_dir=args.rust_canon_dir,
                    expect_wasm=bool(item.get("expect_wasm")),
                    wasm_canon_dir=args.wasm_canon_dir,
                    expect_sk35=bool(item.get("expect_sk35")),
                    required_sk35_tokens=item.get("required_sk35_tokens") or None,
                    prompt_text=item.get("prompt_blob") or None,
                    expected_escalation_reason=item.get("expected_escalation_reason"),
                    expected_exact_path=item.get("expected_exact_path"),
                    expect_no_tool_call=bool(item.get("expect_no_tool_call")),
                    expect_honest_refusal=bool(item.get("expect_honest_refusal")),
                ))

            rewards = [s["reward"] for s in scored]
            raw_advs = compute_group_advantages(rewards)
            advs = (
                raw_advs
                if args.allow_negative_adv
                else positive_only_weights(
                    rewards,
                    raw_advs,
                    scored=scored,
                    allow_auditor_mismatch_neg=bool(args.allow_auditor_neg and item.get("verdict")),
                )
            )

            model.config.use_cache = False
            model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
            model.train()
            mean_kl_val = 0.0

            if advs is not None:
                active_g = [g for g in range(args.group_size) if abs(advs[g]) > 1e-6]
                denom = max(1, len(active_g)) * prompts_per_step
                for g in active_g:
                    seq = gen[g : g + 1]
                    comp_trimmed = trim_at_stop_tokens(seq[0, prompt_len:].tolist(), stop_token_set)
                    # Keep up to +1 stop token so policy reinforces clean EOS termination
                    keep_len = min(int(seq.shape[1] - prompt_len), len(comp_trimmed) + 1)
                    seq = seq[:, : prompt_len + keep_len]
                    if seq.shape[1] <= prompt_len + 1:
                        continue
                    with torch.no_grad():
                        model.set_adapter("sft_ref")
                        ref_lp = sequence_token_logps(model, seq, prompt_len)
                    model.set_adapter("policy")
                    pol_lp = sequence_token_logps(model, seq, prompt_len)
                    kl = (torch.exp(ref_lp - pol_lp) - (ref_lp - pol_lp) - 1.0).clamp(min=0.0, max=20.0).mean()
                    pg_loss = -(advs[g] * pol_lp.mean()) + args.beta_kl * kl
                    (pg_loss / denom).backward()
                    mean_kl_val += float(kl.item()) / max(1, len(active_g))
                    batch_did_backward = True

            # Stabilize with compiler-verified chosen anchor NLL (disabled on raw non-L10 code rows so L10 formatting is preserved)
            if should_apply_anchor_nll(item, advs, args.anchor_nll_weight):
                ckw = {k: v for k, v in kw.items() if k != "add_generation_prompt"}
                chosen_text = processor.apply_chat_template(item["chosen"], add_generation_prompt=False, **ckw)
                chosen_ids = tok(chosen_text, return_tensors="pt").input_ids.to(model.device)
                if (
                    prompt_len + 4 < chosen_ids.shape[1] <= 3072
                    and bool(torch.equal(chosen_ids[0, :prompt_len], prompt_ids[0]))
                ):
                    model.set_adapter("policy")
                    chosen_lp = sequence_token_logps(model, chosen_ids, prompt_len)
                    chosen_toks = int(chosen_ids.shape[1] - prompt_len)
                    len_scale = min(1.0, float(chosen_toks) / 250.0)
                    nll_loss = -chosen_lp.mean() * (args.anchor_nll_weight * len_scale) / prompts_per_step
                    nll_loss.backward()
                    batch_did_backward = True

            sv_flags = [s["svelte_ok"] for s in scored if s["svelte_ok"] is not None]
            batch_recs.append({
                "pool": item["pool"],
                "mean_reward": round(sum(rewards) / len(rewards), 4),
                "max_reward": max(rewards),
                "svelte_pass_rate": round(sum(1 for x in sv_flags if x) / len(sv_flags), 3) if sv_flags else None,
                "leaks": sum(s["leaks"] for s in scored),
                "kl": round(mean_kl_val, 5),
            })
            batch_processed += 1

        if not batch_did_backward or not batch_recs:
            continue

        grad_norm = float(torch.nn.utils.clip_grad_norm_(trainable_params, 1.0).item())
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        torch.cuda.empty_cache()
        step += 1

        step_mean_r = round(sum(r["mean_reward"] for r in batch_recs) / len(batch_recs), 4)
        step_mean_kl = round(sum(r["kl"] for r in batch_recs) / len(batch_recs), 5)
        rec = {
            "step": step,
            "mean_reward": step_mean_r,
            "kl": step_mean_kl,
            "grad_norm": round(grad_norm, 4),
            "prompts": batch_recs,
        }
        history.append(rec)
        pools_str = ",".join(f"{r['pool'][:10]}:{r['mean_reward']:+.2f}" for r in batch_recs)
        print(
            f"[rlvr] step={step}/{args.steps} r_mean={step_mean_r:+.3f} kl={step_mean_kl:.4f} "
            f"gn={grad_norm:.3f} [{pools_str}] elapsed={time.time()-t0:.0f}s",
            flush=True,
        )

        if args.save_every > 0 and step % args.save_every == 0 and step < args.steps:
            ckpt_dir = args.output_dir / f"checkpoint_step_{step}"
            _save_policy_adapter(ckpt_dir)
            saved_checkpoints.append(str(ckpt_dir))
            print(f"[rlvr] saved intermediate checkpoint -> {ckpt_dir}", flush=True)

        if args.max_kl_abort > 0.0 and step_mean_kl > args.max_kl_abort:
            print(f"[rlvr] KL DRIFT GUARD triggered at step={step} (kl={step_mean_kl:.4f} > {args.max_kl_abort:.4f}); halting RLVR early.", flush=True)
            break

    _save_policy_adapter(args.output_dir)

    receipt = {
        "schema": "sakae-small-rlvr-grpo-receipt-v3",
        "base_model": MODEL_ID,
        "base_revision": MODEL_REV,
        "sft_adapter": str(args.sft_adapter),
        "rust_compiler_mode": rust_compiler_mode,
        "wasm_compiler_mode": wasm_compiler_mode,
        "steps_completed": step,
        "prompts_per_step": prompts_per_step,
        "group_size": args.group_size,
        "max_new_tokens": args.max_new_tokens,
        "lr": args.lr,
        "beta_kl": args.beta_kl,
        "anchor_nll_weight": args.anchor_nll_weight,
        "saved_checkpoints": saved_checkpoints,
        "elapsed_sec": round(time.time() - t0, 1),
        "mean_reward_first10": round(sum(h["mean_reward"] for h in history[:10]) / max(1, len(history[:10])), 4),
        "mean_reward_last10": round(sum(h["mean_reward"] for h in history[-10:]) / max(1, len(history[-10:])), 4),
        "history": history,
    }
    (args.output_dir / "RLVR_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"[rlvr] DONE steps={step} saved={args.output_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
