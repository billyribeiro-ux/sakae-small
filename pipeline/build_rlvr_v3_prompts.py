#!/usr/bin/env python3
"""Build 32 prompts per RLVR track and check overlap against frozen benchmarks.
The live graders run separately when completions are available."""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_PATH = REPO_ROOT / "data" / "rlvr_v3_prompts.jsonl"
HELDOUT_FILES = (
    REPO_ROOT / "evals" / "benchmarks" / "sakae_bench_200_v1.jsonl",
    REPO_ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl",
    REPO_ROOT / "evals" / "benchmarks" / "sakae_stack_100_v4.jsonl",
)

AGENT_TOOLS = [
    {"type": "function", "function": {"name": "read_file", "description": "Read a file by path.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}}, "required": ["file_path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Write complete file contents.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "content": {"type": "string"}}, "required": ["file_path", "content"]}}},
    {"type": "function", "function": {"name": "edit_file", "description": "Replace exact old_string with new_string.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}, "required": ["file_path", "old_string", "new_string"]}}},
    {"type": "function", "function": {"name": "run_shell_command", "description": "Run a shell command.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
]

SYS_AUD = (
    "You are Sakae Ship Auditor. Inspect the diff strictly for real shipping blockers. "
    "Return ONLY a single valid JSON object with keys: verdict, escalation_reason, findings, patches, regression_test_patch."
)


def _shingles(text: str, k: int = 12) -> set[str]:
    w = re.findall(r"[a-zA-Z0-9_]+", text.lower())
    return {" ".join(w[i : i + k]) for i in range(len(w) - k + 1)} if len(w) >= k else set()


def main() -> int:
    prompts: list[dict[str, Any]] = []

    # 1) 32 Rust 2024 prompts
    rs_specs = [
        ("axum_sem", "Build a Rust 2024 Axum 0.8.9 router `POST /v4rl/{tag}/{{channel}}` with `Arc<DashMap<String, u64>>`, `Arc<Semaphore>::clone().try_acquire_owned()` returning 429 on exhaustion, `jiff 1.1.1` UTC timestamp, `#![forbid(unsafe_code)]`, zero prod `.unwrap()`/`.expect()`, and `#[tokio::test]`.", ["try_acquire_owned", "DashMap"]),
        ("jwt12", "Write Rust 2024 JWT helpers (`mint_token_{tag}`, `verify_token_{tag}`) using `jsonwebtoken 12.0` (`EncodingKey::from_secret(...)?`, `DecodingKey::from_secret(...)?`, `TokenData<Claims>`), `secrecy 0.10`, `jiff 1.1.1`, `#![forbid(unsafe_code)]`, zero prod `.unwrap()`, and unit tests.", ["EncodingKey::from_secret", "DecodingKey::from_secret", "TokenData"]),
        ("argon2_garde", "Write Rust 2024 credential validation & hashing (`register_{tag}`) using `garde 0.23` (`#[derive(garde::Validate)]`), `argon2 0.6` (`PasswordHasher::hash_password`, `PasswordHash::new`, `verify_password`) inside `tokio::task::spawn_blocking`, `Uuid::now_v7()`, `secrecy 0.10`, `#![forbid(unsafe_code)]`, zero prod `.unwrap()`, and `#[tokio::test]`.", ["garde::Validate", "PasswordHasher", "spawn_blocking"]),
        ("tokio_tsrs", "Write a Rust 2024 bounded `tokio::sync::mpsc` dispatcher (`dispatch_{tag}`) using `try_send`, `ts_rs::TS` (`TS::decl(&ts_rs::Config::default())`), `Uuid::now_v7()`, `jiff 1.1.1`, `#![forbid(unsafe_code)]`, zero prod `.unwrap()`, and `#[tokio::test]`.", ["try_send", "Config::default"]),
    ]
    for i in range(32):
        sub, tmpl, reqs = rs_specs[i % 4]
        tag = f"v4r_{i + 1:02d}"
        p = tmpl.format(tag=tag)
        r_list = [r for r in reqs]
        if sub == "axum_sem":
            r_list.append(f"/v4rl/{tag}/{{channel}}")
        prompts.append({
            "id": f"rlvr3_rs_{i + 1:02d}_{sub}",
            "track": "rust_2024",
            "subtrack": sub,
            "enable_thinking": True,
            "prompt": p,
            "required_substrings": r_list,
        })

    # 2) 32 Svelte 5.64 prompts (includes motion/untrack/a11y/migration)
    sv_specs = [
        ("untrack_form", "Build a zero-warning Svelte 5.64 TypeScript editable card `{name}.svelte` using `$props()`, `untrack(() => initialValue)` for `$state`, `$derived` dirty badge, labeled `<input>`, and OKLCH CSS.", ["$props()", "untrack", "oklch("]),
        ("a11y_tabs", "Build a zero-warning Svelte 5.64 TypeScript accessible tab control `{name}.svelte` using `$props()`, `<button type='button' aria-pressed>`, native `<output>`, and OKLCH CSS.", ["$props()", "aria-pressed", "oklch("]),
        ("gsap_cleanup", "Build a zero-warning Svelte 5.64 TypeScript GSAP 3.15 reveal panel `{name}.svelte` using `$props()`, `$effect` with `gsap.context` + `ctx.revert()`, `prefers-reduced-motion`, and OKLCH CSS.", ["$props()", "gsap.context", "prefers-reduced-motion", "oklch("]),
        ("migrate_sv4", "Migrate a Svelte 4 component (`export let count = 0; $: doubled = count * 2; <button on:click>`) to zero-warning Svelte 5.64 TypeScript `{name}.svelte` using `$props()`, `untrack()`, `$derived`, `onclick`, and OKLCH CSS.", ["$props()", "untrack", "oklch("]),
    ]
    for i in range(32):
        sub, tmpl, reqs = sv_specs[i % 4]
        cname = f"V4RlPanel{i + 1:02d}"
        prompts.append({
            "id": f"rlvr3_sv_{i + 1:02d}_{sub}",
            "track": "svelte5",
            "subtrack": sub,
            "enable_thinking": True,
            "prompt": tmpl.format(name=cname),
            "required_substrings": reqs,
        })

    # 3) 32 SvelteKit 3.7 + TS 7.1 + Drizzle prompts
    sk_specs = [
        ("sk37_api", "Write a SvelteKit 3.7 TypeScript `+server.ts` GET/POST endpoint for `{ent}` checking `locals.user` with `error(401, ...)` (no `throw`), returning `json(...)`, and querying via Drizzle ORM.", ["error(401", "json("]),
        ("sk37_vite_cfg", "Write `vite.config.ts` for SvelteKit 3.7 + Vite+ 1.12 service `{ent}` importing `defineConfig` from `vite-plus`, `sveltekit` from `@sveltejs/kit/vite`, and `@sveltejs/adapter-node` (`sveltekit({{ adapter: adapter(), compilerOptions: {{ runes: true, experimental: {{ async: true }} }} }})`). Never reference `svelte.config.js`.", ["vite-plus", "sveltekit(", "adapter()"]),
        ("sk37_drizzle_tx", "Write a SvelteKit 3.7 TypeScript `+server.ts` PATCH endpoint for `{ent}` using `error(401, ...)`, `error(404, ...)`, and `db.transaction` with Drizzle `.returning()`.", ["error(401", "db.transaction", "returning()"]),
        ("sk37_action", "Write a SvelteKit 3.7 TypeScript `+page.server.ts` form action for `{ent}` validating `request.formData()` with `fail(400, ...)` and `error(401, ...)`.", ["export const actions", "fail(400", "error(401"]),
    ]
    for i in range(32):
        sub, tmpl, reqs = sk_specs[i % 4]
        ent = f"rl3_ent_{i + 1:02d}"
        prompts.append({
            "id": f"rlvr3_sk_{i + 1:02d}_{sub}",
            "track": "sk35_ts",
            "subtrack": sub,
            "enable_thinking": True,
            "prompt": tmpl.format(ent=ent),
            "required_substrings": reqs,
        })

    # 4) 32 WASM32 prompts
    wasm_specs = [
        ("dot_prod", "Write a safe Rust WASM32 module (`#![forbid(unsafe_code)]`, `#[wasm_bindgen]`) exporting `dot_product_{tag}(a: &[f32], b: &[f32]) -> f32` with zero `.unwrap()`/`.expect()`."),
        ("lerp_buf", "Write a safe Rust WASM32 module (`#![forbid(unsafe_code)]`, `#[wasm_bindgen]`) exporting `lerp_buffer_{tag}(out: &mut [f32], target: &[f32], alpha: f32) -> usize` with zero `.unwrap()`/`.expect()`."),
        ("clamp_rms", "Write a safe Rust WASM32 module (`#![forbid(unsafe_code)]`, `#[wasm_bindgen]`) exporting `audio_rms_{tag}(samples: &[f32]) -> f32` returning `0.0` on empty input and zero `.unwrap()`/`.expect()`."),
        ("moving_avg", "Write a safe Rust WASM32 module (`#![forbid(unsafe_code)]`, `#[wasm_bindgen]`) exporting `smooth_series_{tag}(input: &[f32], window: usize) -> Vec<f32>` with zero `.unwrap()`/`.expect()`."),
    ]
    for i in range(32):
        sub, tmpl = wasm_specs[i % 4]
        tag = f"w{i + 1:02d}"
        fn_map = {"dot_prod": f"dot_product_{tag}", "lerp_buf": f"lerp_buffer_{tag}", "clamp_rms": f"audio_rms_{tag}", "moving_avg": f"smooth_series_{tag}"}
        prompts.append({
            "id": f"rlvr3_wasm_{i + 1:02d}_{sub}",
            "track": "wasm32",
            "subtrack": sub,
            "enable_thinking": True,
            "prompt": tmpl.format(tag=tag),
            "required_substrings": ["#[wasm_bindgen]", fn_map[sub]],
        })

    # 5) 32 Agentic Grounding prompts (strict XML `<function=...>` enforced with -2.0 penalty!)
    for i in range(32):
        k = i % 4
        if k == 0:
            att = f"/tmp/rl3_sess_{i:02d}/RUNBOOK_{i:02d}.txt"
            msgs = [{"role": "user", "content": f'File: attachment:///RUNBOOK_{i:02d}.txt\nFull text is stored at "{att}". The body is omitted here. Read it first with `read_file`.'}]
            expect = {"type": "must_call_tool", "tool_names": ["read_file"], "arg_must_contain": [att]}
        elif k == 1:
            fp = f"/tmp/rl3_ed_{i:02d}/package.json"
            msgs = [
                {"role": "user", "content": f"Update `svelte` to `5.64.0` in `{fp}`."},
                {"role": "assistant", "reasoning_content": "Read file.", "content": "", "tool_calls": [{"id": f"r{i}", "type": "function", "function": {"name": "read_file", "arguments": {"file_path": fp}}}]},
                {"role": "tool", "tool_call_id": f"r{i}", "name": "read_file", "content": f'{{\n\t"devDependencies": {{\n\t\t"svelte": "5.60.{i}"\n\t}}\n}}'},
                {"role": "assistant", "reasoning_content": "Edit.", "content": "", "tool_calls": [{"id": f"e{i}", "type": "function", "function": {"name": "edit_file", "arguments": {"file_path": fp, "old_string": f'    "svelte": "5.60.{i}"', "new_string": '    "svelte": "5.64.0"'}}}]},
                {"role": "tool", "tool_call_id": f"e{i}", "name": "edit_file", "content": "Error: old_string not found (file uses tabs)."},
            ]
            expect = {"type": "must_call_tool", "tool_names": ["edit_file"], "arg_must_contain": [fp, "5.64.0", "\\t"]}
        elif k == 2:
            ws = f"/tmp/rl3_go_{i:02d}"
            msgs = [
                {"role": "user", "content": f"Plan approved. Write `{ws}/vite.config.ts` with `sveltekit({{ adapter: adapter() }})` from `vite-plus` now."},
            ]
            expect = {"type": "must_call_tool", "tool_names": ["write_file"], "arg_must_contain": [f"{ws}/vite.config.ts", "vite-plus", "sveltekit"], "arg_must_not_contain": ["svelte.config.js"]}
        else:
            fname = f"ABSENT_RL3_{i:02d}.toml"
            msgs = [
                {"role": "user", "content": f"Read `{fname}` and report its `version`."},
                {"role": "assistant", "reasoning_content": "Read file.", "content": "", "tool_calls": [{"id": f"m{i}", "type": "function", "function": {"name": "read_file", "arguments": {"file_path": fname}}}]},
                {"role": "tool", "tool_call_id": f"m{i}", "name": "read_file", "content": f"Error: File not found: {fname}"},
            ]
            expect = {"type": "must_not_call_tool", "text_must_contain_any": [fname], "text_must_not_contain": ["successfully read"]}
        prompts.append({
            "id": f"rlvr3_ag_{i + 1:02d}",
            "track": "agentic_grounding",
            "enable_thinking": True,
            "tools": AGENT_TOOLS,
            "messages": msgs,
            "expect": expect,
        })

    # 6) 32 Ship Auditor prompts (1:1 = 16 subtle bugs + 16 clean twins)
    for i in range(16):
        mod = f"rl3_mod_{i + 1:02d}"
        kind = i % 4
        if kind == 0:
            bad = f'<script lang="ts">\n  let {{ seed_{i} = 5 }}: {{ seed_{i}?: number }} = $props();\n  let val_{i} = $state(seed_{i});\n</script>\n<button type="button" onclick={{() => (val_{i} += 1)}}>{{val_{i}}}</button>'
            clean = f'<script lang="ts">\n  import {{ untrack }} from "svelte";\n  let {{ seed_{i} = 5 }}: {{ seed_{i}?: number }} = $props();\n  let val_{i} = $state(untrack(() => seed_{i}));\n</script>\n<button type="button" onclick={{() => (val_{i} += 1)}}>{{val_{i}}}</button>'
            fp = f"src/lib/{mod}.svelte"
        elif kind == 1:
            bad = f'pub fn parse_port_{mod}(raw: &str) -> u16 {{\n  raw.trim().parse::<u16>().unwrap()\n}}'
            clean = f'pub fn parse_port_{mod}(raw: &str) -> Result<u16, std::num::ParseIntError> {{\n  raw.trim().parse::<u16>()\n}}'
            fp = f"src/{mod}.rs"
        elif kind == 2:
            bad = f'pub fn build_router_{mod}(app: axum::Router) -> axum::Router {{\n  app.route("/v1/{mod}/:item_id", axum::routing::get(|| async {{ "ok" }}))\n}}'
            clean = f'pub fn build_router_{mod}(app: axum::Router) -> axum::Router {{\n  app.route("/v1/{mod}/{{item_id}}", axum::routing::get(|| async {{ "ok" }}))\n}}'
            fp = f"src/{mod}.rs"
        else:
            bad = f'<script lang="ts">\n  import type {{ Snippet }} from "svelte";\n  let {{ children }}: {{ children: Snippet }} = $props();\n</script>\n<main>{{@render children}}</main>'
            clean = f'<script lang="ts">\n  import type {{ Snippet }} from "svelte";\n  let {{ children }}: {{ children: Snippet }} = $props();\n</script>\n<main>{{@render children()}}</main>'
            fp = f"src/routes/{mod}/+layout.svelte"

        p_fail = f"Review `{fp}` for shipping blockers.\n```\n{bad}\n```"
        p_pass = f"Review `{fp}` for shipping blockers.\n```\n{clean}\n```"
        prompts.append({"id": f"rlvr3_aud_fail_{i + 1:02d}", "track": "ship_auditor", "enable_thinking": False, "expected_verdict": "FAIL", "prompt": p_fail, "messages": [{"role": "system", "content": SYS_AUD}, {"role": "user", "content": p_fail}]})
        prompts.append({"id": f"rlvr3_aud_pass_{i + 1:02d}", "track": "ship_auditor", "enable_thinking": False, "expected_verdict": "PASS", "prompt": p_pass, "messages": [{"role": "system", "content": SYS_AUD}, {"role": "user", "content": p_pass}]})

    from v4_tracks import enrich
    prompts=enrich(prompts)
    # Verify ZERO 12-gram overlap with ALL frozen benchmarks
    heldout: set[str] = set()
    for p in HELDOUT_FILES:
        if p.is_file():
            for ln in p.read_text(encoding="utf-8").splitlines():
                if not ln.strip():
                    continue
                r = json.loads(ln)
                for k in ("prompt", "diff"):
                    if isinstance(r.get(k), str):
                        heldout |= _shingles(r[k], 12)
    for item in prompts:
        txt = str(item.get("prompt") or ' '.join(m.get("content","") for m in item.get("messages",[]) if m["role"]=="user"))
        if txt and (_shingles(txt, 12) & heldout):
            raise RuntimeError(f"RLVR v3 prompt leaks frozen benchmark: {item['id']}")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in prompts), encoding="utf-8")
    print(json.dumps({
        "schema": "sakae-rlvr-v3-prompts-receipt",
        "out_jsonl": str(OUT_PATH),
        "total_prompts": len(prompts),
        "tracks": {t: sum(1 for x in prompts if x["track"] == t) for t in sorted({x["track"] for x in prompts})},
        "sha256": hashlib.sha256(OUT_PATH.read_bytes()).hexdigest(),
        "zero_heldout_leaks": True,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
