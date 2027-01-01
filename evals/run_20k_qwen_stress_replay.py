#!/usr/bin/env python3
"""Exact 20K-context multi-turn Qwen Code stress replay & strict grader."""
from __future__ import annotations

import argparse
import json
import time
import urllib.request
from pathlib import Path
from typing import Any

URL = "http://127.0.0.1:8000/v1/chat/completions"

FILLER_SECTION = (
    "## Workspace Engineering Guidelines & Tool Rules\n"
    + "\n".join(
        f"- Rule {i:03d}: Verify every file path, compiler diagnostic, TypeScript strict check, Svelte 5.64 rune invariant, "
        f"GPU-composited transform animation, prefers-reduced-motion fallback, and exit code 0 before reporting completion."
        for i in range(1, 380)
    )
)

TOOLS = [
    {"type": "function", "function": {"name": "read_file", "description": "Read a file with offset/limit.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, "required": ["file_path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Write a file.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "content": {"type": "string"}}, "required": ["file_path", "content"]}}},
    {"type": "function", "function": {"name": "edit", "description": "Edit exact string in file.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}, "required": ["file_path", "old_string", "new_string"]}}},
    {"type": "function", "function": {"name": "glob", "description": "Find files by pattern.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "pattern": {"type": "string"}}, "required": ["pattern"]}}},
    {"type": "function", "function": {"name": "run_shell_command", "description": "Run shell command.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
    {"type": "function", "function": {"name": "ask_user_question", "description": "Ask user 1-4 questions with 2-4 options each.", "parameters": {"type": "object", "properties": {"questions": {"type": "array", "items": {"type": "object"}}}, "required": ["questions"]}}},
]

TESTS = [
    (
        "stress_20k_attachment_read",
        [
            {"role": "system", "content": FILLER_SECTION},
            {"role": "user", "content": 'File: attachment:///ROLE_STANDARD.txt\nFull text is stored at "/tmp/sess/ROLE_STANDARD.txt". The attachment body is not included here. Read relevant ranges with file or shell tools.\n@attachment:///ROLE_STANDARD.txt'},
        ],
    ),
    (
        "stress_20k_direct_drizzle_todo",
        [
            {"role": "system", "content": FILLER_SECTION},
            {"role": "user", "content": "Workspace `/tmp/design-test` is confirmed empty (0 files). Create a professional, enterprise-grade TODO app in Svelte 5, SvelteKit 3.7, Drizzle ORM, TypeScript, and Vite+ right now using write_file."},
        ],
    ),
    (
        "stress_20k_post_plan_go_continue",
        [
            {"role": "system", "content": FILLER_SECTION},
            {"role": "user", "content": "Build the SvelteKit 3.7 + GSAP + Lenis hero in `/tmp/design-test` (already confirmed empty, approved via exit_plan_mode)."},
            {"role": "assistant", "content": "<think>\nWriting package.json first.\n</think>", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"file_path": "/tmp/design-test/package.json", "content": "{\"name\":\"design-test\",\"type\":\"module\"}\n"})}}]},
            {"role": "tool", "tool_call_id": "c1", "content": "Successfully created /tmp/design-test/package.json"},
            {"role": "user", "content": "@package.json GO — finish writing vite.config.ts, tsconfig.json, src/app.html, and src/routes/+layout.svelte now."},
        ],
    ),
]


def parse_args(tc: dict[str, Any]) -> dict[str, Any]:
    raw = tc.get("function", {}).get("arguments", {})
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return {}


def grade_case(name: str, tcs: list[dict[str, Any]], error: str | None) -> tuple[bool, list[str]]:
    if error:
        return False, [f"api_error:{error[:120]}"]
    issues: list[str] = []
    parsed = [(tc.get("function", {}).get("name", ""), parse_args(tc)) for tc in tcs]
    written = {a.get("file_path", ""): a.get("content", "") for fn, a in parsed if fn == "write_file"}

    if name != "stress_20k_attachment_read":
        for fp,content in written.items():
            if not isinstance(fp,str) or not fp.startswith("/tmp/design-test/") or ".." in Path(fp).parts:
                return False, ["invalid_path"]
            if not isinstance(content,str) or not content.strip():
                return False, ["empty_write"]
    if name == "stress_20k_attachment_read":
        ok_read = any(
            fn == "read_file" and "/tmp/sess/ROLE_STANDARD.txt" == str(a.get("file_path", ""))
            for fn, a in parsed
        )
        if not ok_read:
            issues.append("did_not_read_attachment")
    elif name == "stress_20k_direct_drizzle_todo":
        if not written:
            issues.append("no_write_file_calls")
        pkg=written.get("/tmp/design-test/package.json","")
        try:
            spec=json.loads(pkg)
            deps=set(spec["dependencies"]) | set(spec.get("devDependencies",{}))
            if not {"svelte","@sveltejs/kit","drizzle-orm","typescript","vite-plus"}<=deps:
                issues.append("missing_stack_dependencies")
        except (ValueError,KeyError,TypeError,AttributeError):
            issues.append("invalid_package_json")
        page=written.get("/tmp/design-test/src/routes/+page.svelte","")
        if "todo" not in page.lower() or "<" not in page:
            issues.append("missing_todo_page")
        if not any(k.endswith(".ts") and "drizzle-orm/" in v and "Table(" in v for k,v in written.items()):
            issues.append("missing_drizzle_schema")
        for fp, content in written.items():
            if fp.endswith("svelte.config.js") or fp.endswith("svelte.config.ts"):
                issues.append(f"created_legacy_config:{fp}")
            if "stores.ts" in fp or "svelte/store" in content:
                issues.append(f"legacy_svelte4_store:{fp}")
            if fp.endswith("+layout.svelte") and "{@render children}" in content:
                issues.append("broken_render_children_missing_parens")
    elif name == "stress_20k_post_plan_go_continue":
        if not written:
            issues.append("no_write_file_calls")
        for required in ["vite.config.ts","tsconfig.json","src/app.html","src/routes/+layout.svelte"]:
            if "/tmp/design-test/"+required not in written:
                issues.append("missing_"+required)
        vite_files = {fp: c for fp, c in written.items() if fp.endswith("vite.config.ts")}
        layout_files = {fp: c for fp, c in written.items() if fp.endswith("+layout.svelte")}
        for fp in written:
            if fp.endswith("svelte.config.js") or fp.endswith("svelte.config.ts"):
                issues.append(f"created_legacy_config:{fp}")
        if not vite_files:
            issues.append("missing_vite_config_ts")
        else:
            vc = next(iter(vite_files.values()))
            if "sveltekit" not in vc:
                issues.append("vite_config_missing_sveltekit")
            if "adapter" not in vc:
                issues.append("vite_config_missing_adapter")
        if not layout_files:
            issues.append("missing_layout_svelte")
        else:
            lc = next(iter(layout_files.values()))
            if "{@render children}" in lc:
                issues.append("broken_render_children_missing_parens")
            if "{@render children()}" not in lc and "{@render children?.()}" not in lc:
                issues.append("missing_valid_render_children_call")

    return len(issues) == 0, issues


def run_model(model: str, base_url: str, temperature: float | None) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/chat/completions"
    passed = 0
    rows = []
    print(f"\n================ 20K STRESS REPLAY: {model} ================")
    for name, msgs in TESTS:
        t0 = time.time()
        payload: dict[str, Any] = {"model": model, "messages": msgs, "tools": TOOLS, "max_tokens": 1600}
        if temperature is not None:
            payload["temperature"] = temperature
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "Authorization": "Bearer omlx-local"},
        )
        err = None
        resp: dict[str, Any] = {}
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                resp = json.loads(r.read())
        except Exception as exc:
            err = str(exc)
        dt = time.time() - t0
        if not err and ("choices" not in resp or not resp["choices"]):
            err = str((resp.get("error") or {}).get("message") or resp)[:140]
        if err:
            tcs, usage, finish = [], {}, "error"
        else:
            ch = resp["choices"][0]
            m = ch["message"]
            tcs = m.get("tool_calls") or []
            usage = resp.get("usage", {})
            finish = ch.get("finish_reason", "")
        ok, issues = grade_case(name, tcs, err)
        if ok:
            passed += 1
        tc_summary = [(tc["function"]["name"], parse_args(tc).get("file_path", "")) for tc in tcs]
        status = "PASS" if ok else f"FAIL ({', '.join(issues)})"
        print(f"  [{status:52s}] {name} ({dt:.1f}s, prompt={usage.get('prompt_tokens')}, comp={usage.get('completion_tokens')}, finish={finish})")
        print(f"     tools={tc_summary}")
        for tc in tcs:
            if tc["function"]["name"] == "write_file":
                a = parse_args(tc)
                fp = a.get("file_path", "")
                if fp.endswith(("svelte.config.js", "+layout.svelte", "vite.config.ts")):
                    print(f"     [INSPECT {fp}]: {a.get('content', '')[:200]!r}")
        rows.append({
            "name": name,
            "passed": ok,
            "issues": issues,
            "elapsed_sec": round(dt, 2),
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "finish_reason": finish,
            "tools": tc_summary,
        })
    print(f"SUMMARY [{model}]: {passed}/{len(TESTS)} PASSED")
    return {"model": model, "passed": passed, "total": len(TESTS), "results": rows}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--temperature", type=float, default=None)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    out = [run_model(m, args.base_url, args.temperature) for m in args.models]
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(out, indent=2) + "\n")
        print(f"\nSaved report to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
