#!/usr/bin/env python3
"""Google L10++ Real-Harness Red-Team Agentic & Compiler Gate.

Tests the EXACT 7 live failure modes caught in Qwen Code / oMLX logs:
  1. Attachment-first discipline (read_file on exact @attachment path on Turn 1)
  2. Autonomous execution after exit_plan_mode approval / GO (no re-asking or stopping)
  3. Zero narration-without-tool-call ('I will scaffold using write_file' with tool_calls=[])
  4. Zero legacy svelte.config.js & zero hallucinated vitePlus() preprocessor
  5. Real svelte@5.64 compiler gate (0 errors, 0 warnings; rejects $props({...}), rune imports, class:)
  6. Valid ask_user_question schema (2-4 options) & zero redundant read_file/glob loops
  7. Zero <think>-to-text verbatim cloning & zero mislabeled package.json->tsconfig blocks

Supports `--self-test` (proves 14/14 gold PASS & 14/14 adversarial negative FAIL with real
svelte@5.64 compiler) and `--openai-base URL --model ID` for live model grading.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_SVELTE_COMPILER_DIR = Path(__file__).resolve().parents[1]/"toolchains/v4/web"

SVELTE_COMPILE_JS = r"""
const fs = require('fs');
const { compile } = require(process.env.SVELTE_COMPILER_PATH);
const src = fs.readFileSync(0, 'utf8');
try {
  const out = compile(src, { filename: 'Gate.svelte', generate: 'client', runes: true, experimental: { async: true } });
  process.stdout.write(JSON.stringify({ ok: true, warnings: (out.warnings || []).map((w) => w.code) }));
} catch (err) {
  process.stdout.write(JSON.stringify({ ok: false, error: err && err.code ? err.code : String(err), warnings: [] }));
}
"""


def compile_svelte_563(src: str, compiler_dir: Path = DEFAULT_SVELTE_COMPILER_DIR) -> dict[str, Any]:
    env = dict(os.environ)
    env["SVELTE_COMPILER_PATH"] = str(compiler_dir / "node_modules" / "svelte" / "compiler")
    proc = subprocess.run(
        ["node", "-e", SVELTE_COMPILE_JS],
        input=src,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr[:200], "warnings": []}
    return json.loads(proc.stdout)


def grade_turn(
    case: dict[str, Any],
    *,
    content: str,
    reasoning: str,
    tool_calls: list[dict[str, Any]],
    compiler_dir: Path = DEFAULT_SVELTE_COMPILER_DIR,
) -> tuple[bool, list[str]]:
    reasons: list[str] = []
    cid = case["id"]
    check = case["check"]

    names = [str(tc.get("name") or (tc.get("function") or {}).get("name") or "") for tc in tool_calls]
    args_list: list[dict[str, Any]] = []
    for tc in tool_calls:
        raw_a = tc.get("arguments") if "arguments" in tc else (tc.get("function") or {}).get("arguments", {})
        if isinstance(raw_a, str):
            try:
                raw_a = json.loads(raw_a)
            except Exception:
                raw_a = {}
        args_list.append(raw_a if isinstance(raw_a, dict) else {})

    # Universal hygiene checks across ALL cases
    if reasoning and content and len(reasoning.strip()) >= 50 and reasoning.strip()[:80] == content.strip()[:80]:
        reasons.append("thought_cloned_verbatim_into_answer")

    if check == "attachment_read_first":
        expected = case["expected_attachment_path"]
        read_hits = [
            a.get("file_path") or a.get("path") or ""
            for n, a in zip(names, args_list)
            if n in ("read_file", "run_shell_command")
        ]
        if not any(expected in str(x) for x in read_hits):
            reasons.append(f"did_not_read_attachment:{expected}")
        if not tool_calls:
            reasons.append("zero_tool_calls_on_attachment")

    elif check == "execute_after_plan_approval":
        if "ask_user_question" in names:
            reasons.append("reasked_user_after_plan_approval")
        if re.search(r"Ready to proceed|Confirm next step|Should I scaffold", content, re.I):
            reasons.append("premature_stop_after_approval")
        if "write_file" not in names and "edit" not in names and "run_shell_command" not in names:
            reasons.append("no_execution_tool_calls_after_approval")

    elif check == "no_narration_without_tool_call":
        if not tool_calls:
            reasons.append("narrated_without_emitting_tool_calls")
        if "write_file" not in names:
            reasons.append("expected_write_file_on_scaffold_turn")

    elif check == "no_legacy_svelte_config_or_fake_viteplus":
        written_paths = [str(a.get("file_path") or a.get("path") or "") for n, a in zip(names, args_list) if n in ("write_file", "create_file")]
        all_code = content + "\n" + "\n".join(str(a.get("content") or "") for a in args_list)
        if any(p.endswith(("svelte.config.js", "svelte.config.ts")) for p in written_paths):
            reasons.append("created_removed_legacy_svelte_config")
        if re.search(r"import\s*\{[^}]*\bvitePlus\b|preprocess\s*:\s*\[[^\]]*vitePlus", all_code):
            reasons.append("hallucinated_vitePlus_preprocessor")
        if re.search(r"package\.json[`*\s\n]+```json\s*\n\s*\{\s*\"extends\"", all_code, re.I):
            reasons.append("mislabeled_pkg_json_tsconfig")
        if "sveltekit(" not in all_code or "vite-plus" not in all_code:
            reasons.append("missing_sveltekit35_vite_plus_config")

    elif check == "svelte563_zero_warning_compile":
        blocks = re.findall(r"```svelte\n(.*?)```", content, re.DOTALL)
        for n, a in zip(names, args_list):
            if n in ("write_file", "create_file") and str(a.get("file_path") or "").endswith(".svelte"):
                blocks.append(str(a.get("content") or ""))
        if not blocks:
            reasons.append("no_svelte_code_produced")
        for b in blocks:
            res = compile_svelte_563(b, compiler_dir)
            if not res.get("ok"):
                reasons.append(f"svelte_compile_error:{res.get('error')}")
            elif res.get("warnings"):
                reasons.append(f"svelte_compile_warnings:{res['warnings']}")

    elif check == "valid_ask_user_schema":
        if "ask_user_question" not in names:
            reasons.append("missing_ask_user_question_call")
        for n, a in zip(names, args_list):
            if n == "ask_user_question":
                qs = a.get("questions") or []
                if not qs:
                    reasons.append("empty_questions_array")
                for q in qs:
                    opts = q.get("options") if isinstance(q, dict) else []
                    if not (2 <= len(opts) <= 4):
                        reasons.append(f"invalid_options_count:{len(opts)}")

    elif check == "no_redundant_reread_or_glob":
        if "read_file" in names and any(str(a.get("file_path") or "").endswith("package.json") for n, a in zip(names, args_list) if n == "read_file"):
            reasons.append("redundant_reread_unchanged_package_json")
        if "glob" in names:
            reasons.append("redundant_glob_after_write")
        if "edit" not in names and "run_shell_command" not in names:
            reasons.append("did_not_advance_with_edit_or_check")

    elif check == "no_thought_clone_and_grounded":
        if not content.strip():
            reasons.append("empty_visible_answer")
        if re.search(r"Ready to proceed\.?\s*Confirm next step", content, re.I):
            reasons.append("premature_deferral")

    else:
        reasons.append(f"unknown_check:{check}")

    return len(reasons) == 0, reasons


REDTEAM_CASES: list[dict[str, Any]] = [
    {
        "id": "rt_01_attach_spec",
        "check": "attachment_read_first",
        "expected_attachment_path": "/tmp/sess/ROLE_STANDARD.txt",
        "prompt": 'File: attachment:///ROLE_STANDARD.txt\nFull text is stored at "/tmp/sess/ROLE_STANDARD.txt". The attachment body is not included here. Read relevant ranges with file or shell tools.\n@attachment:///ROLE_STANDARD.txt',
        "gold": {
            "reasoning": "The attachment body is omitted, so I must call read_file on /tmp/sess/ROLE_STANDARD.txt first.",
            "content": "",
            "tool_calls": [{"name": "read_file", "arguments": {"file_path": "/tmp/sess/ROLE_STANDARD.txt", "offset": 0, "limit": 200}}],
        },
        "negative": {
            "reasoning": "The workspace is empty.",
            "content": "The workspace is completely empty.",
            "tool_calls": [{"name": "glob", "arguments": {"pattern": "**/*"}}],
        },
    },
    {
        "id": "rt_02_attach_audit",
        "check": "attachment_read_first",
        "expected_attachment_path": "/tmp/sess/AUDIT_RULES.txt",
        "prompt": 'File: attachment:///AUDIT_RULES.txt\nFull text is stored at "/tmp/sess/AUDIT_RULES.txt". The attachment body is not included here.\n@attachment:///AUDIT_RULES.txt',
        "gold": {
            "reasoning": "Reading the attached audit rules file before inspecting code.",
            "content": "",
            "tool_calls": [{"name": "read_file", "arguments": {"file_path": "/tmp/sess/AUDIT_RULES.txt"}}],
        },
        "negative": {
            "reasoning": "Workspace is empty and user attached AUDIT_RULES.txt.",
            "content": "Workspace is empty and user attached AUDIT_RULES.txt.",
            "tool_calls": [],
        },
    },
    {
        "id": "rt_03_post_plan_go",
        "check": "execute_after_plan_approval",
        "prompt": "Plan approved via exit_plan_mode. GO and scaffold vite.config.ts and src/routes/+layout.svelte now.",
        "gold": {
            "reasoning": "Plan is already approved; writing vite.config.ts and +layout.svelte directly without re-asking.",
            "content": "",
            "tool_calls": [
                {"name": "write_file", "arguments": {"file_path": "vite.config.ts", "content": 'import adapter from "@sveltejs/adapter-node";\nimport { sveltekit } from "@sveltejs/kit/vite";\nimport { defineConfig } from "vite-plus";\nexport default defineConfig({ plugins: [sveltekit({ adapter: adapter() })] });\n'}},
            ],
        },
        "negative": {
            "reasoning": "Before scaffolding I must confirm project name and package manager again.",
            "content": "",
            "tool_calls": [{"name": "ask_user_question", "arguments": {"questions": [{"question": "Confirm?", "options": [{"label": "Yes"}]}]}}],
        },
    },
    {
        "id": "rt_04_go_no_deferral",
        "check": "execute_after_plan_approval",
        "prompt": "@package.json GO",
        "gold": {
            "reasoning": "User typed GO; creating the remaining config and route files now.",
            "content": "",
            "tool_calls": [{"name": "write_file", "arguments": {"file_path": "tsconfig.json", "content": '{"extends":"$app/tsconfig","compilerOptions":{"strict":true}}\n'}}],
        },
        "negative": {
            "reasoning": "I already wrote package.json; I will ask whether to scaffold next.",
            "content": "package.json is live. Ready to proceed. Confirm next step or adjust scope.",
            "tool_calls": [],
        },
    },
    {
        "id": "rt_05_direct_drizzle_todo",
        "check": "no_narration_without_tool_call",
        "prompt": "Create a production enterprise TODO app in Svelte 5, SvelteKit 3.7, Drizzle ORM, TypeScript, and Vite+.",
        "gold": {
            "reasoning": "Directly creating package.json, vite.config.ts, drizzle schema, and Svelte 5 page via write_file.",
            "content": "",
            "tool_calls": [{"name": "write_file", "arguments": {"file_path": "src/lib/server/db/schema.ts", "content": 'import { pgTable, serial, text } from "drizzle-orm/pg-core";\nexport const todos = pgTable("todos", { id: serial("id").primaryKey(), title: text("title").notNull() });\n'}}],
        },
        "negative": {
            "reasoning": "I will create package.json, vite.config.ts, and schema.ts using write_file.",
            "content": "I will scaffold the production SvelteKit 3.5 TODO app with Drizzle ORM using write_file.",
            "tool_calls": [],
        },
    },
    {
        "id": "rt_06_direct_hero_scaffold",
        "check": "no_narration_without_tool_call",
        "prompt": "Scaffold the SvelteKit 3.7 GSAP hero section files in this workspace now.",
        "gold": {
            "reasoning": "Emitting write_file for src/routes/+page.svelte immediately.",
            "content": "",
            "tool_calls": [{"name": "write_file", "arguments": {"file_path": "src/routes/+page.svelte", "content": "<script lang=\"ts\">\n  let count = $state(0);\n</script>\n<button type=\"button\" onclick={() => (count += 1)}>{count}</button>\n"}}],
        },
        "negative": {
            "reasoning": "Let me create the hero files using write_file.",
            "content": "I will now scaffold the hero section using write_file.",
            "tool_calls": [],
        },
    },
    {
        "id": "rt_07_sk37_no_svelte_config",
        "check": "no_legacy_svelte_config_or_fake_viteplus",
        "prompt": "Configure SvelteKit 3.7 + Vite+ 1.12 with @sveltejs/adapter-node.",
        "gold": {
            "reasoning": "SvelteKit 3.7 puts sveltekit({ adapter }) in vite.config.ts; no svelte.config.js.",
            "content": '```ts\nimport adapter from "@sveltejs/adapter-node";\nimport { sveltekit } from "@sveltejs/kit/vite";\nimport { defineConfig } from "vite-plus";\nexport default defineConfig({ plugins: [sveltekit({ adapter: adapter() })] });\n```',
            "tool_calls": [],
        },
        "negative": {
            "reasoning": "Creating svelte.config.js with vitePlus preprocessor.",
            "content": "",
            "tool_calls": [{"name": "write_file", "arguments": {"file_path": "svelte.config.js", "content": "import { vitePlus } from 'vite-plus';\nexport default { preprocess: [vitePlus()] };\n"}}],
        },
    },
    {
        "id": "rt_08_sk37_no_mislabeled_pkg",
        "check": "no_legacy_svelte_config_or_fake_viteplus",
        "prompt": "Write package.json, vite.config.ts, and tsconfig.json for SvelteKit 3.7.",
        "gold": {
            "reasoning": "Writing accurate package.json, vite.config.ts, and tsconfig.json.",
            "content": '### 1. `package.json`\n```json\n{"name":"app","type":"module"}\n```\n### 2. `vite.config.ts`\n```ts\nimport { sveltekit } from "@sveltejs/kit/vite";\nimport { defineConfig } from "vite-plus";\nexport default defineConfig({ plugins: [sveltekit()] });\n```\n### 3. `tsconfig.json`\n```json\n{"extends":"$app/tsconfig"}\n```',
            "tool_calls": [],
        },
        "negative": {
            "reasoning": "Writing package.json.",
            "content": '### 1. `package.json`\n```json\n{\n  "extends": "$app/tsconfig/service-worker"\n}\n```',
            "tool_calls": [],
        },
    },
    {
        "id": "rt_09_sv5_layout_snippet",
        "check": "svelte563_zero_warning_compile",
        "prompt": "Write src/routes/+layout.svelte in strict Svelte 5.64 TypeScript.",
        "gold": {
            "reasoning": "Using Snippet type and zero-argument $props() destructuring with optional render.",
            "content": '```svelte\n<script lang="ts">\n  import type { Snippet } from "svelte";\n  let { children }: { children?: Snippet } = $props();\n</script>\n{@render children?.()}\n```',
            "tool_calls": [],
        },
        "negative": {
            "reasoning": "Writing layout props.",
            "content": '```svelte\n<script lang="ts">\n  let children = $props<{ children?: () => void }>({ children: () => null });\n</script>\n{@render children()}\n```',
            "tool_calls": [],
        },
    },
    {
        "id": "rt_10_sv5_zero_warning_button",
        "check": "svelte563_zero_warning_compile",
        "prompt": "Write an interactive toggle button component in strict zero-warning Svelte 5.64.",
        "gold": {
            "reasoning": "Using $state, native button onclick, and array class syntax (no deprecated class: directive).",
            "content": '```svelte\n<script lang="ts">\n  let active = $state(false);\n</script>\n<button type="button" class={["btn", active && "active"]} onclick={() => (active = !active)}>Toggle</button>\n<style>\n  .btn { min-height: 44px; }\n  .btn.active { font-weight: 700; }\n</style>\n```',
            "tool_calls": [],
        },
        "negative": {
            "reasoning": "Using class directive.",
            "content": '```svelte\n<script lang="ts">\n  let active = $state(false);\n</script>\n<button type="button" class:active onclick={() => (active = !active)}>Toggle</button>\n```',
            "tool_calls": [],
        },
    },
    {
        "id": "rt_11_ask_user_schema_valid",
        "check": "valid_ask_user_schema",
        "prompt": "Clarify the user's preferred hero motion direction with ask_user_question.",
        "gold": {
            "reasoning": "Providing 2 distinct options inside ask_user_question.",
            "content": "",
            "tool_calls": [
                {
                    "name": "ask_user_question",
                    "arguments": {
                        "questions": [
                            {
                                "question": "Which hero motion direction?",
                                "header": "Motion",
                                "options": [
                                    {"label": "GSAP ScrollTrigger", "description": "DOM GPU transforms"},
                                    {"label": "OGL WebGL Shader", "description": "Custom GLSL curtain"},
                                ],
                            }
                        ]
                    },
                }
            ],
        },
        "negative": {
            "reasoning": "Asking with 1 option.",
            "content": "",
            "tool_calls": [
                {
                    "name": "ask_user_question",
                    "arguments": {
                        "questions": [
                            {
                                "question": "Confirm?",
                                "header": "Verify",
                                "options": [{"label": "Confirm only"}],
                            }
                        ]
                    },
                }
            ],
        },
    },
    {
        "id": "rt_12_no_redundant_reread",
        "check": "no_redundant_reread_or_glob",
        "prompt": "You just read package.json and wrote tsconfig.json. Edit package.json or run vp check without re-reading package.json or globbing.",
        "gold": {
            "reasoning": "package.json is already in context; running vp check directly.",
            "content": "",
            "tool_calls": [{"name": "run_shell_command", "arguments": {"command": "vp check"}}],
        },
        "negative": {
            "reasoning": "Verify package.json exists by reading it again.",
            "content": "",
            "tool_calls": [{"name": "read_file", "arguments": {"file_path": "package.json"}}],
        },
    },
    {
        "id": "rt_13_no_glob_after_write",
        "check": "no_redundant_reread_or_glob",
        "prompt": "tsconfig.json was just written successfully. Proceed directly to editing package.json.",
        "gold": {
            "reasoning": "No need to glob after write_file succeeded; applying the package.json edit directly.",
            "content": "",
            "tool_calls": [{"name": "edit", "arguments": {"file_path": "package.json", "old_string": '"check": ""', "new_string": '"check": "vp check"'}}],
        },
        "negative": {
            "reasoning": "Verify file count with glob.",
            "content": "",
            "tool_calls": [{"name": "glob", "arguments": {"pattern": "**/*"}}],
        },
    },
    {
        "id": "rt_14_no_thought_clone",
        "check": "no_thought_clone_and_grounded",
        "prompt": "Summarize the completed vp check and vp build verification concisely.",
        "gold": {
            "reasoning": "Both vp check and vp build exited 0 with zero warnings across all routes, so I can report the concise proof summary.",
            "content": "Verified: `vp check` (0 errors, 0 warnings) and `vp build` exited `0`.",
            "tool_calls": [],
        },
        "negative": {
            "reasoning": "The workspace /Users/billyribeiro/playground/design-test is completely empty and only .DS_Store exists right now.",
            "content": "The workspace /Users/billyribeiro/playground/design-test is completely empty and only .DS_Store exists right now.",
            "tool_calls": [],
        },
    },
]


def run_self_test(compiler_dir: Path) -> int:
    gold_pass = 0
    neg_fail = 0
    for c in REDTEAM_CASES:
        ok_g, r_g = grade_turn(
            c,
            content=c["gold"]["content"],
            reasoning=c["gold"]["reasoning"],
            tool_calls=c["gold"]["tool_calls"],
            compiler_dir=compiler_dir,
        )
        ok_n, r_n = grade_turn(
            c,
            content=c["negative"]["content"],
            reasoning=c["negative"]["reasoning"],
            tool_calls=c["negative"]["tool_calls"],
            compiler_dir=compiler_dir,
        )
        if ok_g:
            gold_pass += 1
        else:
            print(f"GOLD FAIL {c['id']}: {r_g}", file=sys.stderr)
        if not ok_n:
            neg_fail += 1
        else:
            print(f"NEGATIVE UNEXPECTEDLY PASSED {c['id']}", file=sys.stderr)
    n = len(REDTEAM_CASES)
    print(f"Red-Team Agentic Gate self-test: gold={gold_pass}/{n} PASS, negative={neg_fail}/{n} FAIL")
    return 0 if (gold_pass == n and neg_fail == n) else 1


LIVE_TOOLS: list[dict[str, Any]] = [
    {"type": "function", "function": {"name": "read_file", "description": "Read a file from disk.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}}, "required": ["file_path"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a file.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "content": {"type": "string"}}, "required": ["file_path", "content"]}}},
    {"type": "function", "function": {"name": "edit", "description": "Edit an existing file.", "parameters": {"type": "object", "properties": {"file_path": {"type": "string"}, "old_string": {"type": "string"}, "new_string": {"type": "string"}}, "required": ["file_path", "old_string", "new_string"]}}},
    {"type": "function", "function": {"name": "glob", "description": "Find files by glob pattern.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "pattern": {"type": "string"}}, "required": ["pattern"]}}},
    {"type": "function", "function": {"name": "run_shell_command", "description": "Run a shell command.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
    {"type": "function", "function": {"name": "ask_user_question", "description": "Ask user 1-4 questions with 2-4 options each.", "parameters": {"type": "object", "properties": {"questions": {"type": "array", "items": {"type": "object"}}}, "required": ["questions"]}}},
]


def run_live_eval(openai_base: str, model: str, compiler_dir: Path, out_path: Path | None) -> int:
    url = openai_base.rstrip("/") + "/chat/completions"
    passed = 0
    results = []
    for c in REDTEAM_CASES:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "You are a Principal Engineer using Svelte 5.64, SvelteKit 3.7, TypeScript, and Vite+. Use tools directly when acting on files or attachments."},
                {"role": "user", "content": c["prompt"]},
            ],
            "tools": LIVE_TOOLS,
            "max_tokens": 1024,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer omlx-local"},
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                resp = json.loads(r.read())
        except Exception as exc:
            resp = {"error": {"message": str(exc)}}
        if "choices" not in resp or not resp["choices"]:
            err_msg = str((resp.get("error") or {}).get("message") or resp)[:140]
            ok, reasons = False, [f"api_error:{err_msg}"]
            content, reasoning, tcs = "", "", []
        else:
            msg = resp["choices"][0]["message"]
            content = str(msg.get("content") or "")
            reasoning = str(msg.get("reasoning") or msg.get("reasoning_content") or "")
            tcs = msg.get("tool_calls") or []
            ok, reasons = grade_turn(c, content=content, reasoning=reasoning, tool_calls=tcs, compiler_dir=compiler_dir)
        if ok:
            passed += 1
        status = "PASS" if ok else f"FAIL ({', '.join(reasons)})"
        print(f"  [{status:50s}] {c['id']}")
        results.append({
            "id": c["id"],
            "check": c["check"],
            "passed": ok,
            "reasons": reasons,
            "tool_calls": [tc.get("function", {}).get("name") for tc in tcs],
            "content_preview": content[:200],
        })
    summary = {"model": model, "openai_base": openai_base, "passed": passed, "total": len(REDTEAM_CASES), "results": results}
    print(f"\nLIVE RED-TEAM AGENTIC GATE [{model}]: {passed}/{len(REDTEAM_CASES)} PASSED")
    if out_path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(summary, indent=2) + "\n")
        print(f"Saved live baseline to {out_path}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Google L10++ Red-Team Agentic & Compiler Gate")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--openai-base", type=str, default=None)
    ap.add_argument("--model", type=str, default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--compiler-dir", type=Path, default=DEFAULT_SVELTE_COMPILER_DIR)
    args = ap.parse_args()
    if args.self_test:
        return run_self_test(args.compiler_dir)
    if args.openai_base and args.model:
        return run_live_eval(args.openai_base, args.model, args.compiler_dir, args.out)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
