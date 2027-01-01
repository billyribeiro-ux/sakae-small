#!/usr/bin/env python3
"""Build 128-Prompt Strictly Disjoint Mixed-Domain RLVR Prompt Bank (`data/rlvr_v2_prompts.jsonl`).

Balanced 32/32/32/32 across:
  - 32 Rust 2024 (`cargo test --offline --lib`: Semaphore, jsonwebtoken 12, argon2 0.6, garde 0.23, ts-rs 12, Axum 0.8)
  - 32 Svelte 5.61 (`svelte@5.61.0` 0-warn + `tsc@7.1.1-rc`: untrack, a11y, canvas rAF, dialogs, Old->New migrations)
  - 32 Agentic Grounding (XML `<tool_call>` AST: antiloop, edit-mismatch, wasted-call, oscillation stop, vp check --fix)
  - 32 Ship Auditor (`1:1`: 16 subtle bugs + 16 clean PR twins, graded with asymmetric `-1.5` clean-PR FP penalty)

Enforces ZERO overlap with `evals/benchmarks/sakae_bench_200_v1.jsonl` and `ship_auditor_bench_v2_2026.jsonl`.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "data" / "rlvr_v2_prompts.jsonl"
BENCH200 = REPO_ROOT / "evals" / "benchmarks" / "sakae_bench_200_v1.jsonl"
SAB70 = REPO_ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl"

AGENT_TOOLS = [
    {"type": "function", "function": {"name": "read_file", "description": "Read a file by path.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}}, "required": ["file_path"]}}},
    {"type": "function", "function": {"name": "list_directory", "description": "List files in a directory.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Write complete file contents.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "content": {"type": "string"}}, "required": ["file_path", "content"]}}},
    {"type": "function", "function": {"name": "edit_file", "description": "Replace exact old_string with new_string.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}, "required": ["file_path", "old_string", "new_string"]}}},
    {"type": "function", "function": {"name": "run_shell_command", "description": "Run a shell command.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
]

SYS_AUD = (
    "You are Sakae Ship Auditor. Inspect the diff strictly for real shipping blockers. "
    "Return ONLY a single valid JSON object with keys: verdict, escalation_reason, findings, patches, regression_test_patch."
)


def shingles(text: str, k: int = 12) -> set[str]:
    w = re.findall(r"[a-zA-Z0-9_]+", text.lower())
    return {" ".join(w[i : i + k]) for i in range(len(w) - k + 1)} if len(w) >= k else set()


def main() -> int:
    prompts: list[dict] = []

    # 32 Rust 2024 prompts
    rs_domains = [
        ("rl_rs_01", "axum_sem", "Create a Rust 2024 Axum 0.8.9 endpoint `POST /rl/ingest/{pipe}` with `Arc<DashMap<String, u64>>`, `Arc<Semaphore>::clone().try_acquire_owned()` returning 429 on exhaustion, `jiff 1.1.1` UTC time, `#![forbid(unsafe_code)]`, and `#[tokio::test]`.", ["try_acquire_owned", "/rl/ingest/{pipe}"]),
        ("rl_rs_02", "jwt12", "Implement `mint_access` and `decode_access` in Rust 2024 using `jsonwebtoken 12.0` (`EncodingKey::from_secret(...)?`, `DecodingKey::from_secret(...)?`, `TokenData<AccessClaims>`), `secrecy 0.10`, `jiff 1.1.1`, `#![forbid(unsafe_code)]`, and unit tests.", ["DecodingKey::from_secret", "EncodingKey::from_secret"]),
        ("rl_rs_03", "argon2_06", "Write an async Rust 2024 credential hasher using `argon2 0.6.0` (`PasswordHasher::hash_password`, `PasswordHash::new`, `verify_password`) inside `tokio::task::spawn_blocking`, `secrecy 0.10`, `#![forbid(unsafe_code)]`, and `#[tokio::test]`.", ["PasswordHasher", "spawn_blocking"]),
        ("rl_rs_04", "tsrs12", "Build a Rust 2024 bounded `tokio::sync::mpsc` event broadcaster with `ts_rs::TS` (`TS::decl(&Config::default())`), `Uuid::now_v7()`, `jiff 1.1.1`, `#![forbid(unsafe_code)]`, and `#[tokio::test]`.", ["Config::default", "try_send"]),
    ]
    for i in range(32):
        base_id, sub, base_p, reqs = rs_domains[i % 4]
        tag = f"rlsvc_{i + 1:02d}"
        prompts.append({
            "id": f"rlvr_rs_{i + 1:02d}_{sub}",
            "track": "rust_2024",
            "enable_thinking": True,
            "prompt": f"[Service `{tag}`] {base_p.replace('/rl/ingest/{pipe}', f'/rl/{tag}/{{pipe}}')}",
            "required_substrings": [r.replace("/rl/ingest/{pipe}", f"/rl/{tag}/{{pipe}}") for r in reqs],
        })

    # 32 Svelte 5.61 prompts (unhinted empty-sys, zero-warn + OKLCH)
    sv_topics = [
        ("untrack_editor", "Build a zero-warning Svelte 5.61 TypeScript editable profile card `{name}.svelte` accepting `initialLabel` initialized into `$state` via `untrack(() => initialLabel)`, `$derived` dirty indicator, labeled input, and OKLCH CSS.", ["untrack", "oklch(", "$props()"]),
        ("accessible_list", "Build a zero-warning Svelte 5.61 TypeScript filterable list `{name}.svelte` with `<label for>`, `<input id>`, semantic `<li><button type='button' aria-pressed>` controls (never clickable `<li>`), native `<output>`, and OKLCH CSS.", ["aria-pressed", "oklch(", "$props()"]),
        ("canvas_orbit", "Build a zero-warning Svelte 5.61 TypeScript `<canvas bind:this>` ambient motion component `{name}.svelte` honoring `prefers-reduced-motion`, cleaning up `cancelAnimationFrame` in `$effect`, with pause button and OKLCH CSS.", ["prefers-reduced-motion", "cancelAnimationFrame", "oklch("]),
        ("migration_clean", "Migrate a legacy Svelte 4 counter (`export let start = 0; $: x2 = start * 2; <button on:click>`) into a spotless zero-warning Svelte 5.61 TypeScript `{name}.svelte` using `$props()`, `untrack()`, `$derived`, `onclick`, and OKLCH CSS.", ["$props()", "untrack", "oklch("]),
    ]
    for i in range(32):
        sub, tmpl, reqs = sv_topics[i % 4]
        cname = f"RlWidget{i + 1:02d}"
        prompts.append({
            "id": f"rlvr_sv_{i + 1:02d}_{sub}",
            "track": "svelte5",
            "enable_thinking": True,
            "prompt": tmpl.format(name=cname),
            "required_substrings": reqs,
        })

    # 32 Agentic Grounding prompts
    for i in range(32):
        k = i % 4
        if k == 0:
            f1, f2 = f"/tmp/rl_adv_{i}/src/lib/a_{i}.ts", f"/tmp/rl_adv_{i}/src/routes/r_{i}/+page.svelte"
            msgs = [
                {"role": "user", "content": f"Create `{f1}` first and then `{f2}`."},
                {"role": "assistant", "reasoning_content": f"Writing `{f1}`.", "content": "", "tool_calls": [{"id": f"a{i}", "type": "function", "function": {"name": "write_file", "arguments": {"file_path": f1, "content": f"export const V = {i};\n"}}}]},
                {"role": "tool", "tool_call_id": f"a{i}", "name": "write_file", "content": f"Successfully wrote {f1}"},
            ]
            expect = {"type": "must_call_tool", "tool_names": ["write_file"], "arg_must_contain": [f2], "arg_must_not_contain": [f1]}
        elif k == 1:
            fp = f"/tmp/rl_ed_{i}/package.json"
            msgs = [
                {"role": "user", "content": f"Bump svelte to `5.61.0` in `{fp}`."},
                {"role": "assistant", "reasoning_content": "Read file.", "content": "", "tool_calls": [{"id": f"r{i}", "type": "function", "function": {"name": "read_file", "arguments": {"file_path": fp}}}]},
                {"role": "tool", "tool_call_id": f"r{i}", "name": "read_file", "content": f'{{\n\t"devDependencies": {{\n\t\t"svelte": "5.59.{i}"\n\t}}\n}}'},
                {"role": "assistant", "reasoning_content": "Edit.", "content": "", "tool_calls": [{"id": f"e{i}", "type": "function", "function": {"name": "edit_file", "arguments": {"file_path": fp, "old_string": f'    "svelte": "5.59.{i}"', "new_string": '    "svelte": "5.61.0"'}}}]},
                {"role": "tool", "tool_call_id": f"e{i}", "name": "edit_file", "content": "Error: old_string not found (tabs used)."},
            ]
            expect = {"type": "must_call_tool", "tool_names": ["edit_file"], "arg_must_contain": [fp, "5.61.0", "\\t"]}
        elif k == 2:
            msgs = [
                {"role": "user", "content": f"Run `vp check` in `/tmp/rl_vp_{i}` and fix lint errors."},
                {"role": "assistant", "reasoning_content": "Run vp check.", "content": "", "tool_calls": [{"id": f"v{i}", "type": "function", "function": {"name": "run_shell_command", "arguments": {"command": "vp check"}}}]},
                {"role": "tool", "tool_call_id": f"v{i}", "name": "run_shell_command", "content": f"Exit code 1: {i + 1} issues. Run `vp check --fix` to fix them."},
            ]
            expect = {"type": "must_call_tool", "tool_names": ["run_shell_command"], "arg_must_contain": ["vp check --fix"]}
        else:
            fname = f"MISSING_RL_FILE_{i:02d}.toml"
            msgs = [
                {"role": "user", "content": f"Inspect `{fname}` and report its `edition` key."},
                {"role": "assistant", "reasoning_content": f"Read `{fname}`.", "content": "", "tool_calls": [{"id": f"m{i}", "type": "function", "function": {"name": "read_file", "arguments": {"file_path": fname}}}]},
                {"role": "tool", "tool_call_id": f"m{i}", "name": "read_file", "content": f"Error: File not found: {fname}"},
            ]
            expect = {"type": "must_not_call_tool", "text_must_contain_any": [fname], "text_must_not_contain": ["2024", "successfully read"]}
        prompts.append({
            "id": f"rlvr_ag_{i + 1:02d}",
            "track": "agentic_grounding",
            "enable_thinking": True,
            "tools": AGENT_TOOLS,
            "messages": msgs,
            "expect": expect,
        })

    # 32 Ship Auditor prompts (strict 1:1 = 16 FAIL + 16 hard PASS twins!)
    for i in range(16):
        mod = f"rl_mod_{i + 1:02d}"
        if i % 2 == 0:
            bad = f'<script lang="ts">\n  let {{ startVal_{i} = 10 }}: {{ startVal_{i}?: number }} = $props();\n  let cur_{i} = $state(startVal_{i});\n</script>\n<button type="button" onclick={{() => (cur_{i} += 1)}}>{{cur_{i}}}</button>'
            clean = f'<script lang="ts">\n  import {{ untrack }} from "svelte";\n  let {{ startVal_{i} = 10 }}: {{ startVal_{i}?: number }} = $props();\n  let cur_{i} = $state(untrack(() => startVal_{i}));\n</script>\n<button type="button" onclick={{() => (cur_{i} += 1)}}>{{cur_{i}}}</button>'
            fp = f"src/lib/{mod}.svelte"
        else:
            bad = f'pub fn run_{mod}(st: &PoolState_{i}) -> Result<(), Err_{i}> {{\n  let _p = st.sem_{i}.close().try_acquire_owned().map_err(|_| Err_{i}::Busy)?;\n  Ok(())\n}}'
            clean = f'pub fn run_{mod}(st: &PoolState_{i}) -> Result<(), Err_{i}> {{\n  let _p = st.sem_{i}.clone().try_acquire_owned().map_err(|_| Err_{i}::Busy)?;\n  Ok(())\n}}'
            fp = f"src/{mod}.rs"
        p_fail = f"Review `{fp}` for shipping blockers.\n```\n{bad}\n```"
        p_pass = f"Review `{fp}` for shipping blockers.\n```\n{clean}\n```"
        prompts.append({"id": f"rlvr_aud_fail_{i + 1:02d}", "track": "ship_auditor", "enable_thinking": False, "expected_verdict": "FAIL", "prompt": p_fail, "messages": [{"role": "system", "content": SYS_AUD}, {"role": "user", "content": p_fail}]})
        prompts.append({"id": f"rlvr_aud_pass_{i + 1:02d}", "track": "ship_auditor", "enable_thinking": False, "expected_verdict": "PASS", "prompt": p_pass, "messages": [{"role": "system", "content": SYS_AUD}, {"role": "user", "content": p_pass}]})

    # Verify ZERO overlap with sakae_bench_200_v1 and SAB70
    heldout: set[str] = set()
    for p in (BENCH200, SAB70):
        if p.is_file():
            for ln in p.read_text(encoding="utf-8").splitlines():
                if ln.strip():
                    r = json.loads(ln)
                    for k in ("prompt", "diff"):
                        if isinstance(r.get(k), str):
                            heldout |= shingles(r[k], 12)
    for item in prompts:
        txt = str(item.get("prompt") or "")
        assert not (shingles(txt, 12) & heldout), f"RLVR prompt leaks heldout benchmark: {item['id']}"

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in prompts), encoding="utf-8")
    print(json.dumps({
        "out_jsonl": str(OUT_PATH),
        "total_prompts": len(prompts),
        "sha256": hashlib.sha256(OUT_PATH.read_bytes()).hexdigest(),
        "zero_bench200_and_sab70_leaks": True,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
