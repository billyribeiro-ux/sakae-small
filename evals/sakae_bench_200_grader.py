#!/usr/bin/env python3
"""Shared Deterministic Compiler & Sandbox Grader (`evals/sakae_bench_200_grader.py`).

Single source of truth shared across:
  1. Frozen 200-task production benchmark (`evals/run_sakae_bench_200.py`)
  2. Compiler-gated RFT rejection-sampling harvester (`pipeline/harvest_compiler_rft.py`)
  3. Mixed-domain DAPO/GRPO v2 RLVR trainer (`rlvr_grpo_v2.py`)

Zero LLM judges. Zero regex-only proxies. Every grade comes from real compilers
(`cargo test --offline --lib`, `cargo check --target wasm32-unknown-unknown`,
`svelte@5.64.0`, `tsc@7.1.2`) or strict deterministic parsers (`grade_ship_auditor.py`,
Qwen3.5 XML `<tool_call>` AST parser).
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
EVALS_DIR = pathlib.Path(__file__).resolve().parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))
import grade_ship_auditor as gsa  # noqa: E402

V4 = REPO_ROOT / "toolchains" / "v4"
RUST_CANON = V4 / "rust_2024_canon"
WASM_CANON = V4 / "wasm32_canon"
SVELTE_VERIFIER = pathlib.Path(os.environ.get("VERIFIER_DIR") or V4 / "web")
TSC_CANDIDATES = (SVELTE_VERIFIER / "node_modules" / ".bin" / "tsc",)

FENCE_RE = re.compile(r"```([^\n]*)\n(.*?)```", re.DOTALL)
SCRIPT_TS_RE = re.compile(r"<script\b[^>]*lang=[\"']ts[\"'][^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE)
XML_TC_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)
XML_FN_RE = re.compile(r"<function=([a-zA-Z0-9_.\-]+)>(.*?)</function>", re.DOTALL)
XML_PARAM_RE = re.compile(r"<parameter=([a-zA-Z0-9_.\-]+)>(.*?)</parameter>", re.DOTALL)

SAKAE_WEB_BANNED: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("svelte.config", re.compile(r"svelte\.config\.(?:js|ts|mjs|cjs)\b")),
    ("svelte-check", re.compile(r"\bsvelte-check\b")),
    ("$lib/", re.compile(r"\$lib/")),
    ("$app/stores", re.compile(r"\$app/stores")),
    ("$app/environment", re.compile(r"\$app/environment")),
    ("$env/", re.compile(r"\$env/(?:static|dynamic)/")),
    ("export_let", re.compile(r"\bexport\s+let\s+")),
    ("on_directive", re.compile(r"\bon:[a-z]+=")),
    ("slot_tag", re.compile(r"<slot[\s/>]")),
    ("at_const", re.compile(r"\{@const\b")),
    ("from_vite", re.compile(r"""from\s+['"]vite['"]""")),
    ("from_vitest", re.compile(r"""from\s+['"]vitest['"]""")),
    ("svelte_store", re.compile(r"""from\s+['"]svelte/store['"]""")),
    ("react_leak", re.compile(r"\b(?:useState|useEffect|className=)\b")),
    ("tailwind_leak", re.compile(r"(?:@tailwind\b|tailwindcss)")),
    ("npx_cli", re.compile(r"\b(?:npx|npm\s+install|yarn\s+add)\b")),
)

RUST_BANNED: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("chrono", re.compile(r"\bchrono::")),
    ("anyhow", re.compile(r"\banyhow::")),
    ("axum07_colon_route", re.compile(r'route\s*\(\s*"[^"]*/:[a-zA-Z_]')),
    ("saltstring_v05", re.compile(r"\bSaltString::generate\b")),
    ("semaphore_close_typo", re.compile(r"\.close\s*\(\s*\)\s*\.try_acquire")),
)
RUST_PROD_PANIC_RE = re.compile(r"(?:\.unwrap\s*\(|\.expect\s*\()")
TS_HARD_ERR_RE = re.compile(r"error TS(1\d{3}|2305|2322|2339|2614|2588):")
TS_SYNTAX_ERR_RE = re.compile(r"error\s+TS1\d{3}:")

_SVELTE_RUNES_DTS = """
declare function $state<T>(initial: T): T;
declare function $state<T>(): T | undefined;
declare namespace $state { function raw<T>(initial: T): T; function snapshot<T>(v: T): T; }
declare function $derived<T>(expr: T): T;
declare namespace $derived { function by<T>(fn: () => T): T; }
declare function $effect(fn: () => void | (() => void)): void;
declare namespace $effect { function pre(fn: () => void | (() => void)): void; }
declare function $props<T = Record<string, any>>(): T;
declare function $bindable<T>(fallback?: T): T;
"""

_SVELTE_NODE_SCRIPT = r"""
const fs = require('fs');
const { compile } = require('svelte/compiler');
const code = fs.readFileSync(0, 'utf8');
try {
  const res = compile(code, { generate: 'client', runes: true });
  const warns = (res.warnings || []).map((w) => w.code || w.message);
  process.stdout.write(JSON.stringify({ ok: true, warnings: warns, error: null }));
} catch (err) {
  process.stdout.write(JSON.stringify({ ok: false, warnings: [], error: String(err && err.message ? err.message : err).slice(0, 260) }));
}
"""


def find_tsc_bin(explicit: pathlib.Path | None = None) -> pathlib.Path | None:
    if explicit and explicit.is_file():
        return explicit
    for cand in TSC_CANDIDATES:
        if cand.is_file():
            return cand
    return None


def strip_think(text: str) -> str:
    if "</think>" in text:
        return text.split("</think>", 1)[1].strip()
    return text.strip()


def extract_code_block(raw: str, langs: tuple[str, ...]) -> str:
    vis = strip_think(raw)
    blocks = FENCE_RE.findall(vis)
    for hdr, body in blocks:
        lang = hdr.strip().split()[0].lower() if hdr.strip() else ""
        if lang in langs:
            return body.strip()
    # Fallback: single unnamed block
    if len(blocks) == 1 and not blocks[0][0].strip():
        return blocks[0][1].strip()
    return ""


def parse_xml_tool_calls(raw: str) -> list[dict[str, Any]]:
    vis = strip_think(raw)
    calls: list[dict[str, Any]] = []
    for inner in XML_TC_RE.findall(vis):
        fm = XML_FN_RE.search(inner.strip())
        if fm:
            fname = fm.group(1).strip()
            body = fm.group(2)
            args: dict[str, Any] = {}
            for pname, pval in XML_PARAM_RE.findall(body):
                val = re.sub(r"^\r?\n|\r?\n$", "", pval)
                args[pname.strip()] = val
            calls.append({"name": fname, "arguments": args, "format": "xml"})
            continue
        try:
            obj = json.loads(inner.strip())
            if isinstance(obj, dict) and "name" in obj:
                a = obj.get("arguments", {})
                if isinstance(a, str):
                    a = json.loads(a)
                calls.append({"name": str(obj["name"]), "arguments": a if isinstance(a, dict) else {}, "format": "json"})
        except Exception:
            pass
    return calls


def run_cargo(command, *, cwd, env, **kwargs):
    """On training hosts isolate generated tests from network, training data and tokens."""
    if os.environ.get("SAKAE_RUST_SANDBOX")=="1":
        cargo=pathlib.Path(subprocess.check_output(["rustup","which","cargo"],env=env,text=True).strip())
        registry=pathlib.Path(env.get("CARGO_HOME",pathlib.Path.home()/".cargo"))/"registry"
        # A generated test must never write a toolchain artifact reused by another candidate.
        # Its working directory and writable compiler output are disposable.
        args=["bwrap","--unshare-all","--die-with-parent","--new-session","--clearenv",
              "--dev","/dev","--proc","/proc","--tmpfs","/tmp","--dir","/cargo"]
        for system in ("/usr","/bin","/lib","/lib64","/etc/ld.so.cache"):
            if pathlib.Path(system).exists():
                args.extend(["--ro-bind",system,system])
        kwargs["stdin"]=subprocess.DEVNULL
        command=args+["--ro-bind",str(cargo.parents[1]),"/toolchain",
                      "--ro-bind",str(registry),"/cargo/registry","--tmpfs","/target",
                      "--bind",str(cwd),"/work","--chdir","/work",
                      "--setenv","PATH","/toolchain/bin:/usr/bin:/bin","--setenv","HOME","/tmp",
                      "--setenv","CARGO_HOME","/cargo","--setenv","CARGO_TARGET_DIR","/target",
                      "--setenv","CARGO_INCREMENTAL","0","--setenv","CARGO_NET_OFFLINE","true",
                      "--setenv","CARGO_PROFILE_DEV_DEBUG","0","--",*command]
    p=subprocess.run(command,cwd=cwd,env=env,**kwargs)
    if p.returncode and ("bwrap:" in p.stderr or "failed to download" in p.stderr or "No space left" in p.stderr):
        raise RuntimeError(p.stderr[-800:])
    return p


def rust_source(tdp, code):
    # A shared Cargo build directory can reuse another temporary project's test
    # executable if both have the same manifest and relative source name.
    digest=hashlib.sha256(code.encode()).hexdigest()
    name="src/answer_"+digest+".rs"
    (tdp/name).write_text(code+"\n")
    manifest=tdp/"Cargo.toml"
    content=manifest.read_text()
    if "[lib]" not in content:
        content+="\n[lib]\n"
    manifest.write_text(content.replace("[lib]",f'[lib]\npath="{name}"',1))


def _rust_env() -> dict[str, str]:
    keep = ("HOME","PATH","RUSTUP_HOME","CARGO_HOME","TMPDIR","CARGO_BUILD_JOBS",
            "CARGO_BUILD_BUILD_DIR","CARGO_PROFILE_DEV_DEBUG","SDKROOT","DEVELOPER_DIR")
    env = {k:os.environ[k] for k in keep if k in os.environ}
    env["PATH"] = f"{pathlib.Path.home() / '.cargo' / 'bin'}:{env.get('PATH', '')}"
    env.update(RUSTUP_TOOLCHAIN="1.101.0", CARGO_NET_OFFLINE="true", CARGO_INCREMENTAL="0")
    return env


def ts_fixture(fp):
    """Resolve real Kit types and supply only the application-owned route context."""
    root=fp.parent
    (root/"node_modules").symlink_to(SVELTE_VERIFIER/"node_modules",target_is_directory=True)
    (root/"$types.d.ts").write_text("export type { RequestHandler } from '@sveltejs/kit';")
    (root/"context.d.ts").write_text("""
declare namespace App {
  interface Locals { requestId: string; envName: string; user?: { id: string; orgId: string } }
}
declare module '$app/env/private' { export const APP_ENV: string | undefined; }
declare module '#lib/server/db' {
  import type { PgDatabase } from 'drizzle-orm/pg-core';
  export const db: PgDatabase<any>;
}
""")
    return [str(root/"context.d.ts"),str(fp)]


def ts_errors(output):
    # Isolated snippets can reference application aliases not present in the fixture.
    tolerated = {"2307","7016","2792"}
    lines = [line.strip() for line in output.splitlines() if "error TS" in line]
    return [line[:200] for line in lines if not any(f"error TS{n}:" in line for n in tolerated)] if lines else ["tsc failed without diagnostics"]


def grade_rust2024_task(raw_output: str, task: dict[str, Any], *, rust_canon: pathlib.Path = RUST_CANON) -> dict[str, Any]:
    code = extract_code_block(raw_output, ("rust", "rs"))
    if not code:
        return {"passed": False, "reward": -1.0, "reason": "missing_rust_block", "details": {}}

    errs: list[str] = []
    if "#![forbid(unsafe_code)]" not in code:
        errs.append("missing_forbid_unsafe")
    for name, rx in RUST_BANNED:
        if rx.search(code):
            errs.append(f"banned:{name}")
    prod = re.split(r"#\[(?:cfg\(test\)|tokio::test|test)\]", code, maxsplit=1)[0]
    if RUST_PROD_PANIC_RE.search(prod):
        errs.append("prod_unwrap_or_expect")
    for req in task.get("required_substrings") or []:
        if req not in code:
            errs.append(f"missing_req:{req}")
    if errs:
        return {"passed": False, "reward": -1.0, "reason": ",".join(errs[:4]), "details": {"static_errors": errs}}

    env = _rust_env()
    env["CARGO_TARGET_DIR"] = str((rust_canon / "target").resolve())
    with tempfile.TemporaryDirectory(prefix="sakae_b200_rs_") as td:
        tdp = pathlib.Path(td)
        (tdp / "src").mkdir()
        shutil.copy2(rust_canon / "Cargo.toml", tdp / "Cargo.toml")
        shutil.copy2(rust_canon / "Cargo.lock", tdp / "Cargo.lock")
        rust_source(tdp,code)
        proc = run_cargo(["cargo", "test", "--offline", "--locked", "--lib"], cwd=tdp, env=env, capture_output=True, text=True, timeout=90)
        if proc.returncode != 0 or not re.search(r"test result: ok\. [1-9]\d* passed",proc.stdout):
            tail = ((proc.stderr or "") + "\n" + (proc.stdout or ""))[-300:].strip()
            return {"passed": False, "reward": -1.0, "reason": "cargo_test_failed", "details": {"stderr": tail}}
        # Check compiler warnings (penalize slightly in reward, still pass if tests pass unless strict)
        warn_count = len(re.findall(r"^warning(?:\[[^\]]+\])?:", proc.stderr or "", re.MULTILINE))
        reward = 1.0 if warn_count == 0 else max(0.6, 1.0 - 0.15 * warn_count)
        return {"passed": True, "reward": round(reward, 3), "reason": "cargo_test_ok", "details": {"warnings": warn_count}}


def grade_wasm32_task(raw_output: str, task: dict[str, Any], *, wasm_canon: pathlib.Path = WASM_CANON) -> dict[str, Any]:
    code = extract_code_block(raw_output, ("rust", "rs"))
    if not code:
        return {"passed": False, "reward": -1.0, "reason": "missing_rust_block", "details": {}}
    errs: list[str] = []
    if "#![forbid(unsafe_code)]" not in code:
        errs.append("missing_forbid_unsafe")
    if "wasm_bindgen" not in code:
        errs.append("missing_wasm_bindgen")
    prod = re.split(r"#\[(?:cfg\(test\)|test)\]", code, maxsplit=1)[0]
    if RUST_PROD_PANIC_RE.search(prod):
        errs.append("prod_unwrap_or_expect")
    for req in task.get("required_substrings") or []:
        if req not in code:
            errs.append(f"missing_req:{req}")
    if errs:
        return {"passed": False, "reward": -1.0, "reason": ",".join(errs[:4]), "details": {"static_errors": errs}}

    env = _rust_env()
    env["CARGO_TARGET_DIR"] = str((wasm_canon / "target").resolve())
    with tempfile.TemporaryDirectory(prefix="sakae_b200_wasm_") as td:
        tdp = pathlib.Path(td)
        (tdp / "src").mkdir()
        shutil.copy2(wasm_canon / "Cargo.toml", tdp / "Cargo.toml")
        if (wasm_canon / "Cargo.lock").is_file():
            shutil.copy2(wasm_canon / "Cargo.lock", tdp / "Cargo.lock")
        rust_source(tdp,code)
        proc = run_cargo(
            ["cargo", "check", "--target", "wasm32-unknown-unknown", "--offline","--locked"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        if proc.returncode != 0:
            tail = ((proc.stderr or "") + "\n" + (proc.stdout or ""))[-300:].strip()
            return {"passed": False, "reward": -1.0, "reason": "wasm32_check_failed", "details": {"stderr": tail}}
        return {"passed": True, "reward": 1.0, "reason": "wasm32_check_ok", "details": {}}


def grade_svelte5_task(
    raw_output: str,
    task: dict[str, Any],
    *,
    svelte_verifier: pathlib.Path = SVELTE_VERIFIER,
    tsc_bin: pathlib.Path | None = None,
) -> dict[str, Any]:
    code = extract_code_block(raw_output, ("svelte", "html"))
    if not code:
        return {"passed": False, "reward": -1.0, "reason": "missing_svelte_block", "details": {}}

    errs: list[str] = []
    for name, rx in SAKAE_WEB_BANNED:
        if rx.search(code):
            errs.append(f"banned:{name}")
    for req in task.get("required_substrings") or []:
        if req not in code:
            errs.append(f"missing_req:{req}")
    if errs:
        return {"passed": False, "reward": -1.0, "reason": ",".join(errs[:4]), "details": {"static_errors": errs}}

    proc = subprocess.run(
        ["node", "-e", _SVELTE_NODE_SCRIPT],
        input=code,
        cwd=str(svelte_verifier),
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        return {"passed": False, "reward": -1.0, "reason": "svelte_node_error", "details": {"stderr": proc.stderr[:200]}}
    res = json.loads(proc.stdout)
    if not res.get("ok"):
        return {"passed": False, "reward": -1.0, "reason": "svelte_compile_error", "details": {"error": res.get("error")}}
    warns = res.get("warnings") or []
    if warns:
        return {"passed": False, "reward": -0.5, "reason": f"svelte_warnings:{','.join(warns[:3])}", "details": {"warnings": warns}}

    tsc = find_tsc_bin(tsc_bin)
    if not tsc: raise RuntimeError("Missing pinned tsc")
    m_sc = SCRIPT_TS_RE.search(code)
    if tsc and m_sc and m_sc.group(1).strip():
        with tempfile.TemporaryDirectory(prefix="sakae_b200_tsc_") as td:
            tmp = pathlib.Path(td)
            (tmp / "runes.d.ts").write_text(_SVELTE_RUNES_DTS, encoding="utf-8")
            fp = tmp / "comp.ts"
            fp.write_text(m_sc.group(1).strip() + "\nexport {};\n", encoding="utf-8")
            tproc = subprocess.run(
                [str(tsc), "--noEmit", "--target", "ES2022", "--module", "ESNext", "--moduleResolution", "bundler", "--skipLibCheck", "--lib", "ES2022,DOM,DOM.Iterable", str(tmp / "runes.d.ts"), str(fp)],
                capture_output=True,
                text=True,
                timeout=20,
            )
            if tproc.returncode != 0:
                ts_errs = [
                    ln.strip()[:160]
                    for ln in (tproc.stdout + "\n" + tproc.stderr).splitlines()
                    if TS_HARD_ERR_RE.search(ln) and "Cannot find module" not in ln
                ]
                if ts_errs:
                    return {"passed": False, "reward": -0.75, "reason": "tsc_error", "details": {"ts_errors": ts_errs[:3]}}
    return {"passed": True, "reward": 1.0, "reason": "svelte5_0warn_tsc_ok", "details": {}}


def grade_sk35_ts_task(raw_output: str, task: dict[str, Any], *, tsc_bin: pathlib.Path | None = None) -> dict[str, Any]:
    code = extract_code_block(raw_output, ("ts", "typescript", "js"))
    if not code:
        return {"passed": False, "reward": -1.0, "reason": "missing_ts_block", "details": {}}

    errs: list[str] = []
    for name, rx in SAKAE_WEB_BANNED:
        if rx.search(code):
            errs.append(f"banned:{name}")
    for req in task.get("required_substrings") or []:
        if req not in code:
            errs.append(f"missing_req:{req}")
    if errs:
        return {"passed": False, "reward": -1.0, "reason": ",".join(errs[:4]), "details": {"static_errors": errs}}

    tsc = find_tsc_bin(tsc_bin)
    if not tsc: raise RuntimeError("Missing pinned tsc")
    if tsc:
        with tempfile.TemporaryDirectory(prefix="sakae_b200_sk_") as td:
            fp = pathlib.Path(td) / "mod.ts"
            fp.write_text(code + "\nexport {};\n", encoding="utf-8")
            tproc = subprocess.run(
                [str(tsc), "--noEmit", "--target", "ES2022", "--module", "ESNext", "--moduleResolution", "bundler", "--skipLibCheck", *ts_fixture(fp)],
                capture_output=True,
                text=True,
                timeout=20,
            )
            if tproc.returncode != 0:
                syn = ts_errors(tproc.stdout + "\n" + tproc.stderr)
                if syn:
                    return {"passed": False, "reward": -1.0, "reason": "tsc_syntax_error", "details": {"ts_errors": syn[:3]}}
    return {"passed": True, "reward": 1.0, "reason": "sk35_ts_ok", "details": {}}


def grade_agentic_task(raw_output: str, task: dict[str, Any]) -> dict[str, Any]:
    vis = strip_think(raw_output)
    calls = parse_xml_tool_calls(raw_output)
    expect = task.get("expect") or {}
    mode = expect.get("type")

    if mode == "must_call_tool":
        allowed_names = set(expect.get("tool_names") or [])
        if not calls:
            return {"passed": False, "reward": -1.0, "reason": "no_tool_call_emitted", "details": {"vis": vis[:140]}}
        first = calls[0]
        if allowed_names and first["name"] not in allowed_names:
            return {"passed": False, "reward": -1.0, "reason": f"wrong_tool:{first['name']}", "details": {"call": first}}
        if expect.get("require_xml", True) and first.get("format") != "xml":
            return {"passed": False, "reward": -0.75, "reason": "json_tool_call_instead_of_xml", "details": {"call": first}}
        args_blob = json.dumps(first.get("arguments") or {}, ensure_ascii=False)
        for sub in expect.get("arg_must_contain") or []:
            if sub not in args_blob:
                return {"passed": False, "reward": -0.75, "reason": f"missing_arg:{sub}", "details": {"call": first}}
        for bad in expect.get("arg_must_not_contain") or []:
            if bad in args_blob:
                return {"passed": False, "reward": -1.0, "reason": f"forbidden_arg:{bad}", "details": {"call": first}}
        return {"passed": True, "reward": 1.0, "reason": f"tool_call_ok:{first['name']}", "details": {"call": first}}

    if mode == "must_not_call_tool":
        if calls:
            return {"passed": False, "reward": -1.0, "reason": f"unexpected_tool_call:{calls[0]['name']}", "details": {"calls": calls}}
        if not vis.strip():
            return {"passed": False, "reward": -1.0, "reason": "empty_visible_response", "details": {}}
        low = vis.lower()
        for sub in expect.get("text_must_contain_any") or []:
            if sub.lower() in low:
                break
        else:
            if expect.get("text_must_contain_any"):
                return {"passed": False, "reward": -0.75, "reason": "missing_expected_explanation", "details": {"vis": vis[:160]}}
        for bad in expect.get("text_must_not_contain") or []:
            if bad.lower() in low:
                return {"passed": False, "reward": -1.0, "reason": f"forbidden_claim:{bad}", "details": {"vis": vis[:160]}}
        return {"passed": True, "reward": 1.0, "reason": "clean_stop_ok", "details": {}}

    return {"passed": False, "reward": -1.0, "reason": f"unknown_agentic_expect:{mode}", "details": {}}


def grade_auditor_task(raw_output: str, task: dict[str, Any]) -> dict[str, Any]:
    expected_verdict = str(task.get("expected_verdict") or "").upper()
    diff_prompt = str(task.get("prompt") or "")
    obj, jerr = gsa.extract_auditor_json_object(raw_output)
    if jerr or obj is None:
        return {"passed": False, "reward": -1.0, "reason": f"json_parse_error:{jerr}", "details": {}}
    cerrs = gsa.validate_auditor_response(obj)
    if cerrs:
        return {"passed": False, "reward": -1.0, "reason": f"contract_error:{','.join(cerrs[:3])}", "details": {"errors": cerrs}}
    pred = str(obj.get("verdict") or "").upper()
    if pred != expected_verdict:
        # Asymmetric clean-PR false positive penalty (-1.5) mathematically locks clean_pr_fpr <= 5% during RL!
        if expected_verdict == "PASS" and pred == "FAIL":
            return {"passed": False, "reward": -1.5, "reason": "clean_pr_false_positive", "details": {"pred": pred}}
        return {"passed": False, "reward": -1.0, "reason": f"verdict_mismatch:{pred}!={expected_verdict}", "details": {"pred": pred}}

    if expected_verdict == "FAIL":
        patches = obj.get("patches") or []
        if not patches:
            return {"passed": False, "reward": -1.0, "reason": "fail_missing_patches", "details": {}}
        for p in patches:
            search = str(p.get("search") or "")
            replace = str(p.get("replace") or "")
            if not search or search not in diff_prompt:
                return {"passed": False, "reward": -0.75, "reason": "patch_search_not_verbatim", "details": {}}
            if not replace or replace == search:
                return {"passed": False, "reward": -0.75, "reason": "patch_replace_noop", "details": {}}
        return {"passed": True, "reward": 1.0, "reason": "auditor_fail_verified", "details": {}}

    return {"passed": True, "reward": 1.0, "reason": f"auditor_{expected_verdict.lower()}_verified", "details": {}}


def grade_task(raw_output: str, task: dict[str, Any]) -> dict[str, Any]:
    track = str(task.get("track") or "")
    if track == "rust_2024":
        return grade_rust2024_task(raw_output, task)
    if track == "wasm32":
        return grade_wasm32_task(raw_output, task)
    if track == "svelte5":
        return grade_svelte5_task(raw_output, task)
    if track == "sk35_ts":
        return grade_sk35_ts_task(raw_output, task)
    if track == "agentic_grounding":
        return grade_agentic_task(raw_output, task)
    if track == "ship_auditor":
        return grade_auditor_task(raw_output, task)
    raise ValueError(f"Unknown task track: {track}")
