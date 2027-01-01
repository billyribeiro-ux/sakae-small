#!/usr/bin/env python3
"""Deterministic Grader for Sakae Stack 100 V4 Benchmark & Dense RLVR v3 (`evals/sakae_stack_100_grader.py`).

Covers the 4 V4 flagship stack tracks:
  1. `motion_gsap_lenis`: Real `svelte@5.64` (0 err, 0 warn) + `tsc` + GSAP/Lenis cleanup & reduced-motion contracts
  2. `drizzle_sk37`: Real `tsc@7.1` + SvelteKit 3.7 (`vite-plus`, `sveltekit({ adapter })`, `error(401`, zero `svelte.config.js`) + Drizzle ORM
  3. `webgpu_shaders_wasm`: Real `tsc@7.1` / `svelte@5.64` / `cargo check --target wasm32-unknown-unknown --offline` + disposal/shader checks
  4. `ide_agentic_20k`: Strict Qwen3.5 `<tool_call><function=...>` XML AST parser (explicitly penalizes malformed `<write_file>` tags!) + Svelte 5.64 / SK3.7 file-content checks

Also provides dense-reward Rust 2024 & Ship Auditor wrappers for Stage 3 DAPO v3 RLVR so zero-variance dead tracks are eliminated.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

EVALS_DIR = pathlib.Path(__file__).resolve().parent
REPO_ROOT = EVALS_DIR.parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))
import sakae_bench_200_grader as b200  # noqa: E402

SVELTE_563_DIR = b200.SVELTE_VERIFIER

MALFORMED_XML_TC_RE = re.compile(
    r"<tool_call>\s*<(?!function=)(write_file|read_file|edit|edit_file|run_shell_command|glob|grep_search|ask_user_question)\b",
    re.IGNORECASE | re.DOTALL,
)

_SVELTE_563_NODE_SCRIPT = r"""
const fs = require('fs');
const { compile } = require('svelte/compiler');
const code = fs.readFileSync(0, 'utf8');
try {
  const res = compile(code, { generate: 'client', runes: true, experimental: { async: true } });
  const warns = (res.warnings || []).map((w) => w.code || w.message);
  process.stdout.write(JSON.stringify({ ok: true, warnings: warns, error: null }));
} catch (err) {
  process.stdout.write(JSON.stringify({ ok: false, warnings: [], error: String(err && err.message ? err.message : err).slice(0, 260) }));
}
"""


def has_malformed_xml_tool_call(raw_output: str) -> bool:
    """Detect Qwen3.5 XML tool-call slips like `<tool_call><write_file>` missing `<function=...>`."""
    vis = b200.strip_think(raw_output)
    if vis.count("<tool_call>") != vis.count("</tool_call>"):
        return True
    remaining = b200.XML_TC_RE.sub("",vis)
    if re.search(r"</?(?:tool_call|function|parameter)(?:=|>|\s|$)",remaining):
        return True
    for inner in b200.XML_TC_RE.findall(vis):
        match=b200.XML_FN_RE.fullmatch(inner.strip())
        if not match:
            return True
        body=match.group(2)
        names=[n for n,_ in b200.XML_PARAM_RE.findall(body)]
        if (len(names)!=len(set(names)) or body.count("<parameter=")!=len(names)
            or body.count("</parameter>")!=len(names) or b200.XML_PARAM_RE.sub("",body).strip()):
            return True
    return False


def compile_svelte_563(code: str, compiler_dir: pathlib.Path = SVELTE_563_DIR) -> dict[str, Any]:
    proc = subprocess.run(
        ["node", "-e", _SVELTE_563_NODE_SCRIPT],
        input=code,
        cwd=str(compiler_dir),
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        return {"ok": False, "warnings": [], "error": f"node_err:{proc.stderr[:200]}"}
    return json.loads(proc.stdout)


def check_ts_syntax(code: str, tsc_bin: pathlib.Path | None = None) -> tuple[bool, list[str]]:
    tsc = b200.find_tsc_bin(tsc_bin)
    if not tsc:
        raise RuntimeError("Missing pinned tsc")
    with tempfile.TemporaryDirectory(prefix="sakae_v4_ts_") as td:
        tmp = pathlib.Path(td)
        fp = tmp / "mod.ts"
        fp.write_text(code + "\nexport {};\n", encoding="utf-8")
        proc = subprocess.run(
            [str(tsc), "--noEmit", "--target", "ES2022", "--module", "ESNext", "--moduleResolution", "bundler", "--skipLibCheck", *b200.ts_fixture(fp)],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if proc.returncode == 0:
            return True, []
        syntax_errs = b200.ts_errors(proc.stdout+"\n"+proc.stderr)
        return len(syntax_errs) == 0, syntax_errs[:4]


def grade_motion_gsap_lenis(raw_output: str, task: dict[str, Any], *, compiler_dir: pathlib.Path = SVELTE_563_DIR) -> dict[str, Any]:
    code = b200.extract_code_block(raw_output, ("svelte", "html"))
    if not code:
        return {"passed": False, "reward": -1.0, "reason": "missing_svelte_block", "details": {}}
    errs: list[str] = []
    for name, rx in b200.SAKAE_WEB_BANNED:
        if name == "tailwind_leak":
            continue
        if rx.search(code):
            errs.append(f"banned:{name}")
    for req in task.get("required_substrings") or []:
        if req not in code:
            errs.append(f"missing_req:{req}")
    for ban in task.get("banned_substrings") or []:
        if ban in code:
            errs.append(f"banned_sub:{ban}")
    res = compile_svelte_563(code, compiler_dir=compiler_dir)
    if not res.get("ok"):
        return {"passed": False, "reward": -0.8, "reason": "svelte_compile_error", "details": {"error": res.get("error"), "static_errors": errs}}
    warns = res.get("warnings") or []
    if warns:
        return {"passed": False, "reward": -0.35, "reason": f"svelte_warnings:{','.join(warns[:3])}", "details": {"warnings": warns, "static_errors": errs}}
    if errs:
        # Dense partial credit: compiles cleanly with 0 warnings even if missing a contract substring
        return {"passed": False, "reward": -0.25, "reason": ",".join(errs[:4]), "details": {"static_errors": errs}}
    m_sc = b200.SCRIPT_TS_RE.search(code)
    if m_sc and m_sc.group(1).strip():
        ok_ts, ts_errs = check_ts_syntax(b200._SVELTE_RUNES_DTS + "\n" + m_sc.group(1).strip())
        if not ok_ts:
            return {"passed": False, "reward": -0.5, "reason": "tsc_syntax_error", "details": {"ts_errors": ts_errs}}
    return {"passed": True, "reward": 1.0, "reason": "motion_svelte563_0warn_ok", "details": {}}


def grade_drizzle_sk37(raw_output: str, task: dict[str, Any]) -> dict[str, Any]:
    code = b200.extract_code_block(raw_output, ("ts", "typescript", "js"))
    if not code:
        return {"passed": False, "reward": -1.0, "reason": "missing_ts_block", "details": {}}
    errs: list[str] = []
    for name, rx in b200.SAKAE_WEB_BANNED:
        if name == "tailwind_leak":
            continue
        if rx.search(code):
            errs.append(f"banned:{name}")
    if "throw error(" in code:
        errs.append("legacy_throw_error")
    for req in task.get("required_substrings") or []:
        if req not in code:
            errs.append(f"missing_req:{req}")
    for ban in task.get("banned_substrings") or []:
        if ban in code:
            errs.append(f"banned_sub:{ban}")
    ok_ts, ts_errs = check_ts_syntax(code)
    if not ok_ts:
        return {"passed": False, "reward": -0.75, "reason": "tsc_syntax_error", "details": {"ts_errors": ts_errs, "static_errors": errs}}
    if errs:
        return {"passed": False, "reward": -0.25, "reason": ",".join(errs[:4]), "details": {"static_errors": errs}}
    return {"passed": True, "reward": 1.0, "reason": "drizzle_sk37_tsc_ok", "details": {}}


def grade_webgpu_shaders_wasm(raw_output: str, task: dict[str, Any], *, compiler_dir: pathlib.Path = SVELTE_563_DIR) -> dict[str, Any]:
    subkind = str(task.get("subkind") or "ts")
    if subkind == "wasm32":
        return b200.grade_wasm32_task(raw_output, task)
    if subkind == "svelte":
        return grade_motion_gsap_lenis(raw_output, task, compiler_dir=compiler_dir)
    code = b200.extract_code_block(raw_output, ("ts", "typescript", "glsl", "wgsl", "js"))
    if not code:
        return {"passed": False, "reward": -1.0, "reason": "missing_code_block", "details": {}}
    errs: list[str] = []
    for req in task.get("required_substrings") or []:
        if req not in code:
            errs.append(f"missing_req:{req}")
    for ban in task.get("banned_substrings") or []:
        if ban in code:
            errs.append(f"banned_sub:{ban}")
    if subkind == "glsl":
        # Compile the WebGL fragment as Vulkan GLSL with explicit uniform bindings.
        src = re.sub(r"//[^\n]*|/\*.*?\*/", "",code,flags=re.S)
        uniforms = re.findall(r"uniform\s+([^;]+);",src)
        src = re.sub(r"uniform\s+[^;]+;|precision\s+\w+\s+float;|#version[^\n]*","",src)
        header="#version 450\nlayout(location=0) out vec4 fragColor;\n"
        if uniforms:
            header+="layout(binding=0) uniform Params {"+";".join(uniforms)+";};\n"
        check=subprocess.run(["node","-e","require('@webgpu/glslang')().compileGLSL(require('fs').readFileSync(0,'utf8'),'fragment')"],
            cwd=compiler_dir,input=header+src.replace("gl_FragColor","fragColor"),text=True,capture_output=True,timeout=15)
        if check.returncode or "gl_FragColor" not in src:
            errs.append("invalid_glsl")
    if subkind == "ts":
        ok_ts, ts_errs = check_ts_syntax(code)
        if not ok_ts:
            return {"passed": False, "reward": -0.75, "reason": "tsc_syntax_error", "details": {"ts_errors": ts_errs}}
    if errs:
        return {"passed": False, "reward": -0.25, "reason": ",".join(errs[:4]), "details": {"static_errors": errs}}
    return {"passed": True, "reward": 1.0, "reason": "webgpu_shader_ok", "details": {}}


def grade_ide_agentic_20k(raw_output: str, task: dict[str, Any], *, compiler_dir: pathlib.Path = SVELTE_563_DIR) -> dict[str, Any]:
    # Hard -2.0 penalty on malformed XML tool calls (e.g., `<tool_call><write_file>` missing `<function=`)
    if has_malformed_xml_tool_call(raw_output):
        return {"passed": False, "reward": -2.0, "reason": "malformed_xml_tool_call", "details": {}}
    calls = b200.parse_xml_tool_calls(raw_output)
    exp = task.get("expect") or {}
    if not calls:
        if exp.get("type") == "must_not_call_tool":
            return b200.grade_agentic_task(raw_output, task)
        return {"passed": False, "reward": -1.0, "reason": "no_tool_call_emitted", "details": {}}

    written: dict[str, str] = {}
    errs: list[str] = []
    for c in calls:
        fn = c["name"]
        args = c["arguments"]
        if fn == "write_file":
            fp = str(args.get("file_path") or "")
            content = str(args.get("content") or "")
            written[fp] = content
            if fp.endswith(("svelte.config.js", "svelte.config.ts")):
                errs.append("created_legacy_svelte_config")
            if fp.endswith("+layout.svelte") and "{@render children}" in content:
                errs.append("broken_render_children_no_parens")
            if fp.endswith(".svelte") and content.strip():
                sv = compile_svelte_563(content, compiler_dir=compiler_dir)
                if not sv.get("ok"):
                    errs.append("written_svelte_compile_error")
                elif sv.get("warnings"):
                    errs.append(f"written_svelte_warn:{sv['warnings'][0]}")
    if exp.get("must_call"):
        req_fn = exp["must_call"]
        if not any(c["name"] == req_fn for c in calls):
            errs.append(f"missing_tool:{req_fn}")
    for sub in exp.get("arg_must_contain") or []:
        blob = json.dumps(calls, ensure_ascii=False)
        if sub not in blob:
            errs.append(f"missing_arg:{sub}")
    for ban in exp.get("arg_must_not_contain") or []:
        blob = json.dumps(calls, ensure_ascii=False)
        if ban in blob:
            errs.append(f"banned_arg:{ban}")
    for fp_suffix, must_subs in (exp.get("file_must_contain") or {}).items():
        matched = [v for k, v in written.items() if k.endswith(fp_suffix)]
        if not matched:
            errs.append(f"missing_file:{fp_suffix}")
        else:
            body = matched[-1]
            for ms in must_subs:
                if ms not in body:
                    errs.append(f"file_{fp_suffix}_missing:{ms}")
    if errs:
        # Partial credit for valid XML tool call structure vs malformed XML
        return {"passed": False, "reward": -0.4, "reason": ",".join(errs[:4]), "details": {"errors": errs, "calls": [c["name"] for c in calls]}}
    return {"passed": True, "reward": 1.0, "reason": "ide_agentic_20k_ok", "details": {"calls": [c["name"] for c in calls]}}


def _detects_early_release(code, rust_canon, env):
    """Replay only the submitted test module against the original faulty router."""
    from v4_rust_fixture import mutants
    at = re.search(r"(?m)^\s*#\s*\[\s*cfg\s*\(\s*test\s*\)\s*\]\s*(?:pub\s+)?mod\s+\w+",code)
    if not at:
        return False
    original = mutants()["early_release"].split("#[cfg(test)]")[0]
    with tempfile.TemporaryDirectory(prefix="sakae_v4_mut_") as td:
        work = pathlib.Path(td)
        (work/"src").mkdir()
        for filename in ("Cargo.toml","Cargo.lock"):
            shutil.copy2(rust_canon / filename,work / filename)
        b200.rust_source(work,original+code[at.start():])
        try:
            proc = b200.run_cargo(["cargo","test","--offline","--locked","--lib"],
                                  cwd=work,env=env,capture_output=True,text=True,timeout=60)
        except subprocess.TimeoutExpired:
            return False
        states=dict(re.findall(r"^test ([\w:]+) \.\.\. (ok|FAILED)$",proc.stdout,re.M))
        return (proc.returncode==101 and "test result: FAILED." in proc.stdout
                and any(k.split("::")[-1]=="storage_fault" and v=="ok" for k,v in states.items())
                and any(k.split("::")[-1]!="storage_fault" and v=="FAILED" for k,v in states.items()))


def grade_rust2024_dense(raw_output: str, task: dict[str, Any], *, rust_canon: pathlib.Path = b200.RUST_CANON) -> dict[str, Any]:
    """Dense-reward Rust 2024 grader for Stage 3 DAPO v3 RLVR (eliminates zero-variance dead groups).

    Reward ladder:
      -1.00 : missing ```rust block
      -0.75 : compiles failed AND static contract errors
      -0.45 : compiles failed, but static contract clean (zero prod unwrap/banned crates + req APIs present)
      +0.35 : `cargo test --offline --lib` PASSES, but missing a required API or has prod unwrap/banned crate
      +0.70..+1.00 : `cargo test --offline --lib` PASSES AND 100% static contract clean (warning-scaled)
    """
    code = b200.extract_code_block(raw_output, ("rust", "rs"))
    if not code:
        return {"passed": False, "reward": -1.0, "reason": "missing_rust_block", "details": {}}

    static_errs: list[str] = []
    if "#![forbid(unsafe_code)]" not in code:
        static_errs.append("missing_forbid_unsafe")
    for name, rx in b200.RUST_BANNED:
        if rx.search(code):
            static_errs.append(f"banned:{name}")
    prod = re.split(r"#\[(?:cfg\(test\)|tokio::test|test)\]", code, maxsplit=1)[0]
    if b200.RUST_PROD_PANIC_RE.search(prod):
        static_errs.append("prod_unwrap_or_expect")
    for req in task.get("required_substrings") or []:
        if req not in code:
            static_errs.append(f"missing_req:{req}")

    # The sealed V4 upload task has a public integration interface. Keep
    # benchmark and other Rust problems on their own original contracts.
    if str(REPO_ROOT/"pipeline") not in sys.path:
        sys.path.insert(0,str(REPO_ROOT/"pipeline"))
    import v4_rust_repair as rr
    import v4_rust_coverage
    checked,markers,issue=v4_rust_coverage.instrument(code,task)
    if issue:
        if task.get('id')==rr.UPLOAD and issue.startswith('Include a test'):
            return dict(passed=False,reward=-.4,reason="missing_required_tests",details={},diagnostics=[issue])
        return dict(passed=False,reward=-.45,reason="incomplete_rust_contract",details={},diagnostics=[issue])
    contract = task.get("id")==rr.UPLOAD
    if contract:
        if not re.search(r"#\[tokio::test(?:\([^]]*\))?\]",code):
            static_errs.append("missing_tokio_test")
        if "jiff" not in prod or "Timestamp" not in prod:
            static_errs.append("missing_jiff_timestamp")
        if "v4_external_acceptance" in code:
            return dict(passed=False,reward=-1.,reason="reserved_test_name",details={})
    env = b200._rust_env()
    env["CARGO_TARGET_DIR"] = str((rust_canon / "target").resolve())
    with tempfile.TemporaryDirectory(prefix="sakae_v4_rs_") as td:
        tdp = pathlib.Path(td)
        (tdp / "src").mkdir()
        for filename in ("Cargo.toml","Cargo.lock"):
            shutil.copy2(rust_canon / filename, tdp / filename)
        b200.rust_source(tdp,checked+(rr.ORACLE if contract else ""))
        command = ["cargo","test","--offline","--locked","--lib","--message-format=json"]
        if markers:
            command.extend(["--","--show-output"])
        try:
            proc = b200.run_cargo(command, cwd=tdp, env=env, capture_output=True, text=True, timeout=90)
        except subprocess.TimeoutExpired:
            return dict(passed=False,reward=-1.,reason="cargo_timeout",details={},diagnostics=["Test process exceeded its time limit."])
        compiled_ok = proc.returncode == 0
        errors,compiler_warnings=rr.compiler_messages(proc.stdout,len(code.splitlines()))
        m_tests = re.search(r"test result: ok\. (\d+) passed", proc.stdout or "")
        tests_run = int(m_tests.group(1)) if m_tests else 0
        warn_count = len(re.findall(r"^warning(?:\[[^\]]+\])?:", proc.stderr or "", re.MULTILINE))
        tail = ((proc.stderr or "") + "\n" + (proc.stdout or ""))[-280:].strip()
        warn_count+=compiler_warnings
        if markers and compiled_ok:
            missing=v4_rust_coverage.missing_operations(markers,proc.stdout,rr.ORACLE_NAME)
            if missing:
                return dict(passed=False,reward=-.25,reason="untested_rust_entrypoint",details={},
                            diagnostics=["Exercise in a test: "+", ".join(missing)])
        if contract:
            line = "test "+rr.ORACLE_NAME+" ... "
            if line+"FAILED" in proc.stdout:
                return dict(passed=False,reward=-.35,reason="upload_contract_failed",details={},
                            diagnostics=[rr.feedback(proc.stdout)])
            if compiled_ok and (line+"ok" not in proc.stdout or tests_run < 2):
                return dict(passed=False,reward=-.4,reason="missing_required_tests",details={},
                            diagnostics=["Run the external contract and your own non-ignored Tokio test."])
            if compiled_ok and task.get("bug_fix") and (tests_run<3 or not re.search(
                    r"^test (?:[a-zA-Z_0-9]+::)*storage_fault \.\.\. ok$",proc.stdout,re.M)):
                return dict(passed=False,reward=-.2,reason="missing_repair_regression",details={},
                            diagnostics=["Preserve storage_fault and add a separate executable regression test."])
            if compiled_ok and not static_errs and task.get("bug_fix") and not _detects_early_release(code,rust_canon,env):
                return dict(passed=False,reward=-.15,reason="ineffective_repair_regression",details={},
                            diagnostics=["Ensure the added test inside #[cfg(test)] mod tests compiles and fails promptly on the original faulty router."])
            if compiled_ok:
                tests_run-=1

    has_severe = any(e.startswith(("banned:", "prod_unwrap", "missing_forbid_unsafe")) for e in static_errs)
    if compiled_ok and tests_run > 0 and not static_errs:
        reward = 1.0 if warn_count == 0 else max(0.7, 1.0 - 0.1 * warn_count)
        return {"passed": True, "reward": round(reward, 3), "reason": "cargo_test_ok", "details": {"warnings": warn_count, "tests_run": tests_run}}
    if compiled_ok and not has_severe and tests_run > 0:
        return {"passed": False, "reward": 0.25, "reason": ",".join(static_errs[:4]), "details": {"static_errors": static_errs, "compiled": True, "tests_run": tests_run}}
    if compiled_ok and has_severe:
        return {"passed": False, "reward": -0.55, "reason": ",".join(static_errs[:4]), "details": {"static_errors": static_errs, "compiled": True, "tests_run": tests_run}}
    if compiled_ok and tests_run == 0:
        return {"passed": False, "reward": -0.20, "reason": "zero_tests_executed", "details": {"static_errors": static_errs, "compiled": True, "tests_run": 0}}
    # Compile failed — differentiate clean near-misses from bad syntax / banned APIs so DAPO gets real gradient!
    n_req = max(1, len(task.get("required_substrings") or []))
    req_misses = sum(1 for e in static_errs if e.startswith("missing_req:"))
    req_bonus = 0.25 * (1.0 - req_misses / float(n_req))
    clean_bonus = 0.15 if not has_severe else 0.0
    reward = round(-0.85 + req_bonus + clean_bonus, 3)
    return {"passed": False, "reward": reward, "reason": "cargo_test_failed",
            "diagnostics":errors or rr.diagnostics(proc.stderr,proc.stdout,len(code.splitlines())) or ["Cargo failed. Check the declared interface and tests."],
            "details": {"static_errors": static_errs, "stderr": tail}}


def grade_ship_auditor_dense(raw_output: str, task: dict[str, Any]) -> dict[str, Any]:
    """Dense Ship Auditor grader: keeps `-1.5` clean-PR FP penalty, adds partial credit for valid JSON/bug-localization on FAIL."""
    base = b200.grade_auditor_task(raw_output, task)
    if base["passed"]:
        return base
    expected = str(task.get("expected_verdict") or "PASS").upper()
    if expected == "PASS":
        return base  # Keep strict -1.5 clean-PR false-positive penalty intact!
    # On FAIL tasks, separate invalid JSON (-1.0) from valid JSON that said PASS (-0.65) vs valid JSON that localized file/symbol (-0.25)
    vis = b200.strip_think(raw_output)
    try:
        m = re.search(r"\{.*\}", vis, re.DOTALL)
        obj = json.loads(m.group(0)) if m else None
    except Exception:
        obj = None
    if not isinstance(obj, dict):
        return {"passed": False, "reward": -1.0, "reason": base["reason"], "details": base.get("details", {})}
    if str(obj.get("verdict", "")).upper() == "FAIL":
        # Caught FAIL verdict even if patch/schema slightly off -> strong positive partial signal!
        return {"passed": False, "reward": 0.30, "reason": base["reason"], "details": base.get("details", {})}
    return {"passed": False, "reward": -0.65, "reason": base["reason"], "details": base.get("details", {})}


def grade_v4_task(raw_output: str, task: dict[str, Any], *, dense: bool = False) -> dict[str, Any]:
    tr = str(task.get("track") or "")
    if tr == "motion_gsap_lenis":
        return grade_motion_gsap_lenis(raw_output, task)
    if tr == "drizzle_sk37":
        return grade_drizzle_sk37(raw_output, task)
    if tr == "webgpu_shaders_wasm":
        return grade_webgpu_shaders_wasm(raw_output, task)
    if tr == "ide_agentic_20k":
        return grade_ide_agentic_20k(raw_output, task)
    if tr == "rust_2024":
        return grade_rust2024_dense(raw_output, task) if dense else b200.grade_rust2024_task(raw_output, task)
    if tr == "ship_auditor":
        return grade_ship_auditor_dense(raw_output, task) if dense else b200.grade_auditor_task(raw_output, task)
    if tr == "agentic_grounding":
        if has_malformed_xml_tool_call(raw_output):
            return {"passed": False, "reward": -2.0, "reason": "malformed_xml_tool_call", "details": {}}
        return b200.grade_agentic_task(raw_output, task)
    return b200.grade_task(raw_output, task)
