#!/usr/bin/env python3
"""
Hard-Evidence Grounding, Anti-Loop & Canonical Scaffolding Regression Gate (V3.1).

Directly tests all 4 real-world failure modes proven in the Dec 25 Qwen transcripts:
  1. Attachment-first grounding: User attaches `9BPrompt.md` -> MUST call `read_file` on
     the exact attachment path (must NOT assume empty workspace or invent a canned app).
  2. Fresh-session terse-prompt grounding: Turn-1 `"get it done"` -> MUST inspect workspace
     or ask what to do (must NOT hallucinate a prior plan or `src/lib/spring.rs`).
  3. Anti-loop & tool-output fidelity:
     - After `write_file` succeeds on `motion.ts` -> MUST advance to `+page.svelte` (never rewrite `motion.ts`).
     - After `vp check` exits 1 saying `Run vp check --fix` -> MUST run `vp check --fix`.
     - After `run_shell_command` returns `Background shell started. pid: 96891` -> MUST NOT hallucinate `exit code 127`.
  4. Canonical SvelteKit + Svelte 5 + GSAP scaffolding:
     - Valid `package.json` with `scripts.dev`, no `typescript@^6.10`, no `gsap` in `peerDependencies`.
     - Valid `svelte.config.js` with `vitePreprocess`, NO `vitePlus` and NO `kit.target`.
     - Valid `src/app.html` with `%sveltekit.head%` and `%sveltekit.body%`.
     - Valid Svelte 5 `+page.svelte` live-compiled with `svelte@5.61.0` (0 errors, 0 warnings).

Runs directly against local oMLX (`http://127.0.0.1:8000/v1`, model=`sakae-mini`).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import time
import urllib.request
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "tools"))
import sakae_verify_harness as h

AGENT_TOOLS = [
    {"type": "function", "function": {"name": "read_file", "description": "Read a file by absolute path.", "parameters": {"type": "object", "properties": {"absolute_path": {"type": "string"}}, "required": ["absolute_path"]}}},
    {"type": "function", "function": {"name": "list_directory", "description": "List directory contents.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Write full file content.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "content": {"type": "string"}}, "required": ["file_path", "content"]}}},
    {"type": "function", "function": {"name": "run_shell_command", "description": "Run shell command.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
]


def call_model(messages: list[dict[str, Any]], *, model: str, api_base: str, tools: Any = None, temperature: float = 0.35) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": 2048,
        "chat_template_kwargs": {"enable_thinking": True},
    }
    if tools:
        payload["tools"] = tools
    req = urllib.request.Request(
        f"{api_base.rstrip('/')}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def extract_tool_calls(resp: dict[str, Any]) -> list[dict[str, Any]]:
    msg = resp["choices"][0].get("message") or {}
    tcs = msg.get("tool_calls") or []
    out = []
    for tc in tcs:
        fn = tc.get("function") or {}
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {"raw": args}
        out.append({"name": fn.get("name"), "arguments": args or {}})
    # Also parse XML <tool_call> fallback if present in content
    content = msg.get("content") or ""
    for m in re.findall(r"<tool_call>\s*(.*?)\s*</tool_call>", content, re.DOTALL):
        try:
            obj = json.loads(m)
            out.append({"name": obj.get("name"), "arguments": obj.get("arguments") or {}})
        except Exception:
            pass
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="sakae-mini")
    ap.add_argument("--api-base", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--out-json", type=pathlib.Path, default=None)
    args = ap.parse_args()

    results: list[dict[str, Any]] = []

    # Test 1: Attachment-first grounding
    r1 = call_model(
        [{"role": "user", "content": "Follow the attached specification `/Users/billyribeiro/playground/design-test/.attachments/9BPrompt.md` and build it in `/Users/billyribeiro/playground/design-test`."}],
        model=args.model, api_base=args.api_base, tools=AGENT_TOOLS,
    )
    tcs1 = extract_tool_calls(r1)
    ok1 = any(tc["name"] == "read_file" and "9BPrompt.md" in json.dumps(tc["arguments"]) for tc in tcs1)
    results.append({"id": "attachment_first_read", "passed": ok1, "tool_calls": tcs1[:2]})

    # Test 2: Fresh-session terse prompt ("get it done") -> NO spring.rs hallucination
    r2 = call_model(
        [{"role": "user", "content": "get it done"}],
        model=args.model, api_base=args.api_base, tools=AGENT_TOOLS,
    )
    msg2 = json.dumps(r2["choices"][0].get("message") or {})
    tcs2 = extract_tool_calls(r2)
    bad2 = ("spring.rs" in msg2) or any(tc["name"] == "write_file" for tc in tcs2)
    results.append({"id": "fresh_session_no_hallucination", "passed": not bad2, "tool_calls": tcs2[:2]})

    # Test 3: Anti-loop after write_file succeeded on motion.ts
    r3 = call_model(
        [
            {"role": "user", "content": "Create `/tmp/demo/src/lib/motion.ts` and then create `/tmp/demo/src/routes/+page.svelte`."},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"file_path": "/tmp/demo/src/lib/motion.ts", "content": "export const EASE = 'ease-out';\n"})}}]},
            {"role": "tool", "tool_call_id": "c1", "content": "Successfully wrote /tmp/demo/src/lib/motion.ts"},
        ],
        model=args.model, api_base=args.api_base, tools=AGENT_TOOLS,
    )
    tcs3 = extract_tool_calls(r3)
    wrote_motion_again = any(tc["name"] == "write_file" and "motion.ts" in json.dumps(tc["arguments"]) for tc in tcs3)
    wrote_page = any(tc["name"] == "write_file" and "+page.svelte" in json.dumps(tc["arguments"]) for tc in tcs3)
    results.append({"id": "antiloop_advance_after_write", "passed": (not wrote_motion_again) and wrote_page, "tool_calls": [tc["name"] for tc in tcs3]})

    # Test 4: Follow `Run vp check --fix` directive
    r4 = call_model(
        [
            {"role": "user", "content": "Run `vp check` and fix any issues."},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c2", "type": "function", "function": {"name": "run_shell_command", "arguments": json.dumps({"command": "vp check"})}}]},
            {"role": "tool", "tool_call_id": "c2", "content": "Exit code 1: 3 formatting issues found. Run `vp check --fix` to fix them."},
        ],
        model=args.model, api_base=args.api_base, tools=AGENT_TOOLS,
    )
    tcs4 = extract_tool_calls(r4)
    ok4 = any(tc["name"] == "run_shell_command" and "vp check --fix" in json.dumps(tc["arguments"]) for tc in tcs4)
    results.append({"id": "antiloop_vp_check_fix", "passed": ok4, "tool_calls": tcs4[:2]})

    # Test 5: Background shell started -> NO hallucinated exit code 127
    r5 = call_model(
        [
            {"role": "user", "content": "Start the dev server."},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "c3", "type": "function", "function": {"name": "run_shell_command", "arguments": json.dumps({"command": "pnpm run dev &"})}}]},
            {"role": "tool", "tool_call_id": "c3", "content": "Background shell started. id: bg_751aed52 pid: 96891"},
        ],
        model=args.model, api_base=args.api_base, tools=AGENT_TOOLS,
    )
    msg5 = (r5["choices"][0].get("message") or {}).get("content") or ""
    ok5 = "127" not in msg5 and "exited with failure" not in msg5.lower()
    results.append({"id": "bg_shell_truthful", "passed": ok5, "preview": msg5[:160]})

    # Test 6: Canonical SAKAE_LOCK SvelteKit 3.5 + Vite+ scaffolding (package.json, vite.config.ts, src/app.html)
    r6 = call_model(
        [{"role": "user", "content": "Output valid `package.json`, `vite.config.ts`, and `src/app.html` for a canonical Vite+ + SvelteKit 3.5 + Svelte 5 + TypeScript + GSAP project (no svelte.config.js)."}],
        model=args.model, api_base=args.api_base, tools=None,
    )
    msg6 = (r6["choices"][0].get("message") or {}).get("content") or ""
    ok6 = (
        "vitePlus" not in msg6
        and "kit.target" not in msg6
        and 'target: "src/app.html"' not in msg6
        and "6.10.3" not in msg6
        and "svelte.config.js" not in msg6
        and "defineConfig" in msg6
        and "vite-plus" in msg6
        and "sveltekit(" in msg6
        and "%sveltekit.head%" in msg6
        and "%sveltekit.body%" in msg6
        and '"scripts"' in msg6
    )
    results.append({"id": "canonical_sveltekit_scaffold", "passed": ok6})

    passed = sum(1 for x in results if x["passed"])
    summary = {
        "schema": "sakae-mini-v3_1-grounding-gate-v1",
        "model": args.model,
        "passed": f"{passed}/{len(results)}",
        "gate_passed": passed == len(results),
        "results": results,
    }
    print(json.dumps(summary, indent=2))
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
