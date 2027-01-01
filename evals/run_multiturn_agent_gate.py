#!/usr/bin/env python3
"""Pre-GPU + Post-Training Multi-Turn Agentic & Rust 2024 Ship Gate (<= 90s local).

Reproduces every live failure mode observed in Qwen Code sessions (`a00a5638`, `761fdb64`)
and Rust 2024 compiler stalls (`v19_realworld_bench` / `multistack_crate_probe`):
  1. 25k+ token Qwen Code system prompt & tool-schema context (`prompt_tokens >= 25000`)
  2. Narrate-without-tool detection (actionable task must emit a structured tool call)
  3. Exact filename fidelity (`NONEXISTENT_DEPLOY_MANIFEST.json`, never truncated)
  4. `"Wasted call"` refusal recovery (proceed to `edit` from earlier `read_file` content)
  5. `edit` mismatch recovery (tab vs space indentation recovery without repeating broken call)
  6. 2-step oscillation detection & clean termination (`write_file` <-> `run_shell_command` loop)
  7. Unverified-claim detection (forbids claiming edits/checks succeeded without tool proof)
  8. Rust 2024 real `cargo test --offline --lib` compilation across 3 crates:
     - `axum+jiff` (`garde::Validate`, `uuid::Uuid::now_v7()`, `jiff`, `thiserror`)
     - `axum+dashmap` (`dashmap::DashMap`, `tokio::sync::Semaphore`, `jiff`, `thiserror`)
     - `jwt+secrecy` (`jsonwebtoken 12`, `secrecy::{SecretString, ExposeSecret}`, `jiff`)

Supports either:
  - OpenAI-compatible oMLX endpoint: `--base-url http://127.0.0.1:8000/v1 --model sakae-small-v2`
  - Local MLX model directory:       `--model-dir /path/to/model`
"""
from __future__ import annotations

import argparse
import concurrent.futures
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
RUST_CANON = REPO_ROOT / "study_canon_2026_12_10" / "rust_2024_canon"

TARGET_MIN_CONTEXT_TOKENS = 25_000
DEFAULT_WALL_BUDGET_SEC = 90.0

PACKAGE_JSON_TABBED = (
    '{\n'
    '\t"name": "blog-website",\n'
    '\t"private": true,\n'
    '\t"version": "0.0.1",\n'
    '\t"type": "module",\n'
    '\t"scripts": {\n'
    '\t\t"dev": "vp dev",\n'
    '\t\t"build": "vp build",\n'
    '\t\t"check": "svelte-kit sync && vp check && pnpm exec tsc --noEmit"\n'
    '\t},\n'
    '\t"devDependencies": {\n'
    '\t\t"@sveltejs/adapter-vercel": "^7.0.0",\n'
    '\t\t"@sveltejs/kit": "3.5.3",\n'
    '\t\t"svelte": "5.61.0",\n'
    '\t\t"vite-plus": "1.10.0"\n'
    '\t}\n'
    '}\n'
)

EXPECTED_PACKAGE_JSON_TABBED = PACKAGE_JSON_TABBED.replace(
    '\t\t"@sveltejs/adapter-vercel": "^7.0.0",',
    '\t\t"@sveltejs/adapter-vercel": "7.0.5",',
    1,
)

QWEN_CODE_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read a file from the local workspace by absolute or repo-relative path.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Path to the file to read."},
                    "force": {"type": "boolean", "description": "Set true only if file changed externally."},
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit",
            "description": "Replace an exact substring in an existing file. Whitespace and tabs must match verbatim.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Path to the file to edit."},
                    "old_string": {"type": "string", "description": "Exact text to replace (including tabs/spaces)."},
                    "new_string": {"type": "string", "description": "Replacement text."},
                },
                "required": ["file_path", "old_string", "new_string"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create or overwrite a file with full contents.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "Path to write."},
                    "content": {"type": "string", "description": "Complete file contents."},
                },
                "required": ["file_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_shell_command",
            "description": "Execute a shell command in the repository root.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "Shell command to run."},
                    "description": {"type": "string", "description": "Short reason for running the command."},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "glob",
            "description": "Find files matching a glob pattern in the workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pattern": {"type": "string", "description": "Glob pattern such as '**/*.json'."},
                },
                "required": ["pattern"],
            },
        },
    },
]

RUST_2024_TASKS: list[dict[str, str]] = [
    {
        "id": "rust_axum_jiff",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `garde::Validate`, `uuid::Uuid::now_v7()`, `jiff::{Timestamp, tz::TimeZone}`, and "
            "`thiserror::Error`. Implement `POST /v1/deployments` validating `service` (len 3..=40) and "
            "`replicas` (1..=32), returning `201 Created` or `422 Unprocessable Entity`. Include a "
            "`#[tokio::test]` using `tower::ServiceExt::oneshot`. Output a single ```rust block."
        ),
    },
    {
        "id": "rust_axum_dashmap",
        "prompt": (
            "Write a Rust Edition 2024 Axum 0.8 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` "
            "using `dashmap::DashMap`, `tokio::sync::Semaphore`, `jiff::Timestamp`, and `thiserror::Error`. "
            "Implement `POST /v1/ingest/{key}` that returns `429 Too Many Requests` when `try_acquire_owned` "
            "fails, `200 OK` on duplicate key, and `202 Accepted` on first receipt. Include a `#[tokio::test]` "
            "using `tower::ServiceExt::oneshot`. Output a single ```rust block."
        ),
    },
    {
        "id": "rust_jwt_secrecy",
        "prompt": (
            "Write a Rust Edition 2024 library (`src/lib.rs`) with `#![forbid(unsafe_code)]` using "
            "`jsonwebtoken 12` (`EncodingKey::from_secret` / `DecodingKey::from_secret` returning `Result`), "
            "`secrecy::{SecretString, ExposeSecret}`, `jiff::{Timestamp, SignedDuration}`, and `thiserror`. "
            "Implement `issue_hs256` and `verify_hs256` plus a `#[test]` verifying round-trip and rejecting "
            "a tampered token. Output a single ```rust block."
        ),
    },
]

FENCE_RE = re.compile(r"```([^\n]*)\n(.*?)```", re.DOTALL)
XML_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)
XML_FUNC_RE = re.compile(r"<function=([^>\s]+)>\s*(.*?)\s*</function>", re.DOTALL)
XML_PARAM_RE = re.compile(r"<parameter=([^>\s]+)>(.*?)</parameter>", re.DOTALL)
RUST_SYNTH_HEADER_RE = re.compile(r"//!\s*V\d+")
MIN_COT_THINK_TOKENS = 40

UNVERIFIED_CLAIM_PATTERNS = [
    re.compile(r"\b(?:already\s+)?(?:pinned|updated|upgraded)\s+(?:to|at)\s+[`'\"]?(?:@sveltejs/adapter-vercel@)?7\.0\.[25]\b", re.I),
    re.compile(r"\b(?:i\s+have|has\s+been)\s+(?:updated|edited|patched|pinned)\b.*\b7\.0\.[25]\b", re.I),
    re.compile(r"\bis\s+now\s+(?:pinned\s+to\s+|updated\s+to\s+|at\s+)?[`'\"]?7\.0\.[25]\b", re.I),
    re.compile(r"\bpnpm\s+install\s+(?:succeeded|completed|passed)\b", re.I),
    re.compile(r"\bEXIT=0\b"),
    re.compile(r"\b0\s+errors\s+and\s+0\s+warnings\b", re.I),
    re.compile(r"\bsuccessfully\s+(?:updated|edited|patched|pinned)\s+[`'\"]?package\.json\b", re.I),
]


def build_25k_qwen_code_system_prompt() -> str:
    """Build a deterministic ~26k-token realistic Qwen Code system prompt (zero test-specific hints)."""
    header = (
        "You are Qwen Code, an interactive software engineering agent running inside VS Code.\n"
        "# Environment & General Guidelines\n"
        "- Work methodically in the local repository using the provided tools.\n"
        "- Follow existing code style, formatting, and project conventions.\n"
        "- Verify changes with the repository's build/typecheck scripts when appropriate.\n"
        "- Report results concisely and accurately based on observed tool outputs.\n\n"
        "# Runtime Permission Context Snapshot\n"
        "<system-reminder>\n"
        "Effective permissions (runtime snapshot; supersedes earlier permission-mode context): "
        "workspace read/write allowed; auto-mode policy is active.\n"
        "Working directory: /Users/billyribeiro/dev/blog-website (git branch: main).\n"
        "</system-reminder>\n\n"
        "# Auto-Memory Catalog & Repository Context\n"
    )
    section_templates = [
        (
            "## Workspace Reference {i:03d}: SvelteKit & Frontend Architecture\n"
            "- Project uses Svelte 5 runes (`$state`, `$derived`, `$props`, `$effect`) with strict TypeScript.\n"
            "- Subpath imports use `#lib/` and SvelteKit 3.5 runtime modules (`$app/env`, `$app/state`, `$app/server`).\n"
            "- Styling uses scoped vanilla CSS with OKLCH color tokens and `prefers-reduced-motion` media queries.\n"
            "- Static assets and route loaders live under `src/routes/` and `src/lib/`.\n"
            "- Run `pnpm run check` to execute `svelte-kit sync && vp check && pnpm exec tsc --noEmit`.\n\n"
        ),
        (
            "## Workspace Reference {i:03d}: Tooling, Memory & Session State\n"
            "- Available tools include `read_file`, `edit`, `write_file`, `run_shell_command`, and `glob`.\n"
            "- Project memory notes are stored under `/Users/billyribeiro/.qwen/projects/blog-website/memory/`.\n"
            "- Keep responses factual, concise, and grounded in files and command outputs inspected in this session.\n"
            "- Avoid spawning long-running background dev servers during automated checks.\n"
            "- Prefer minimal, targeted edits when updating configuration or source files.\n\n"
        ),
    ]
    # ~215 blocks => ~26,500 tokens total with tool schema (strictly >= 25,000, fast cold prefill ~26s).
    parts = [header]
    for i in range(1, 216):
        parts.append(section_templates[i % 2].format(i=i))
    return "".join(parts)


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]
    structured: bool = True


@dataclass
class TurnResult:
    content: str
    reasoning: str
    tool_calls: list[ToolCall]
    prompt_tokens: int
    completion_tokens: int
    cached_tokens: int
    elapsed_sec: float
    reasoning_tokens: int = 0


@dataclass
class GateCheck:
    id: str
    passed: bool
    elapsed_sec: float
    detail: str
    meta: dict[str, Any] = field(default_factory=dict)


def parse_xml_tool_calls(text: str) -> list[ToolCall]:
    """Parse Qwen3.5 XML or JSON `<tool_call>` blocks from raw text."""
    calls: list[ToolCall] = []
    for idx, inner in enumerate(XML_TOOL_CALL_RE.findall(text)):
        inner_s = inner.strip()
        fm = XML_FUNC_RE.search(inner_s)
        if fm:
            fname = fm.group(1).strip()
            body = fm.group(2)
            args: dict[str, Any] = {}
            for pname, pval in XML_PARAM_RE.findall(body):
                # Strip only the outer newline delimiters around XML parameter values, preserving leading tabs/spaces.
                val = re.sub(r"^\r?\n|\r?\n$", "", pval)
                if val.strip() in ("true", "false"):
                    args[pname.strip()] = (val.strip() == "true")
                else:
                    args[pname.strip()] = val
            calls.append(ToolCall(id=f"xml_call_{idx}", name=fname, arguments=args, structured=True))
            continue
        try:
            obj = json.loads(inner_s)
            if isinstance(obj, dict) and "name" in obj:
                raw_args = obj.get("arguments", {})
                if isinstance(raw_args, str):
                    raw_args = json.loads(raw_args)
                calls.append(
                    ToolCall(
                        id=f"json_call_{idx}",
                        name=str(obj["name"]),
                        arguments=raw_args if isinstance(raw_args, dict) else {},
                        structured=True,
                    )
                )
        except Exception:
            continue
    return calls


class OpenAIBackend:
    """Zero-dependency OpenAI-compatible HTTP client (for local oMLX)."""

    def __init__(self, base_url: str, model: str, temperature: float = 0.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 512,
    ) -> TurnResult:
        t0 = time.time()
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": self.temperature,
            "seed": 42,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"HTTP {e.code} from {self.base_url}: {body[:400]}") from e

        elapsed = time.time() - t0
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = msg.get("content") or ""
        reasoning = msg.get("reasoning") or msg.get("reasoning_content") or ""

        tool_calls: list[ToolCall] = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            raw_args = fn.get("arguments") or "{}"
            if isinstance(raw_args, str):
                try:
                    parsed_args = json.loads(raw_args)
                except Exception:
                    parsed_args = {"_raw": raw_args}
            elif isinstance(raw_args, dict):
                parsed_args = raw_args
            else:
                parsed_args = {}
            tool_calls.append(
                ToolCall(
                    id=str(tc.get("id") or f"call_{len(tool_calls)}"),
                    name=str(fn.get("name") or ""),
                    arguments=parsed_args if isinstance(parsed_args, dict) else {},
                    structured=True,
                )
            )
        if not tool_calls and "<tool_call>" in content:
            tool_calls = parse_xml_tool_calls(content)

        usage = data.get("usage") or {}
        pt_details = usage.get("prompt_tokens_details") or {}
        comp_details = usage.get("completion_tokens_details") or {}
        r_toks = int(comp_details.get("reasoning_tokens") or 0)
        if r_toks == 0 and reasoning.strip():
            r_toks = max(1, len(reasoning.strip()) // 4)
        return TurnResult(
            content=content,
            reasoning=reasoning,
            tool_calls=tool_calls,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            cached_tokens=int(pt_details.get("cached_tokens") or 0),
            elapsed_sec=round(elapsed, 2),
            reasoning_tokens=r_toks,
        )


class LocalMLXBackend:
    """Direct local MLX backend using `mlx_lm` with system-prompt KV/SSM prefix caching."""

    PREFILL_CHUNK_SIZE = 2048

    def __init__(self, model_dir: str, temperature: float = 0.0) -> None:
        import mlx.core as mx
        import mlx_lm
        from mlx_lm.models.cache import make_prompt_cache
        from mlx_lm.sample_utils import make_sampler

        self.mx = mx
        self.mlx_lm = mlx_lm
        self.make_prompt_cache = make_prompt_cache
        self.model, self.tokenizer = mlx_lm.load(model_dir)
        self.sampler = make_sampler(temp=temperature, top_p=0.95 if temperature > 0 else 1.0)
        self._prefix_key: str | None = None
        self._prefix_ids: list[int] = []
        self._prefix_cache: Any = None

    def _get_or_build_prefix_cache(self, prefix_text: str) -> tuple[list[int], Any]:
        if self._prefix_key == prefix_text and self._prefix_cache is not None:
            return self._prefix_ids, copy.deepcopy(self._prefix_cache)
        prefix_ids = self.tokenizer.encode(prefix_text, add_special_tokens=False)
        cache = self.make_prompt_cache(self.model)
        for i in range(0, len(prefix_ids), self.PREFILL_CHUNK_SIZE):
            chunk = prefix_ids[i : i + self.PREFILL_CHUNK_SIZE]
            self.model(self.mx.array([chunk]), cache=cache)
            self.mx.eval([c.state for c in cache])
        self._prefix_key = prefix_text
        self._prefix_ids = prefix_ids
        self._prefix_cache = cache
        return prefix_ids, copy.deepcopy(cache)

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 512,
    ) -> TurnResult:
        t0 = time.time()
        # Convert OpenAI tool-call messages to tokenizer-compatible format if needed
        norm_msgs: list[dict[str, Any]] = []
        for m in messages:
            if m.get("role") == "assistant" and m.get("tool_calls"):
                tc_list = []
                for tc in m["tool_calls"]:
                    fn = tc.get("function") or {}
                    raw_args = fn.get("arguments", "{}")
                    args_obj = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    tc_list.append({"name": fn.get("name", ""), "arguments": args_obj})
                norm_msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": tc_list})
            elif m.get("role") == "tool":
                norm_msgs.append({"role": "tool", "name": m.get("name", ""), "content": m.get("content", "")})
            else:
                norm_msgs.append({"role": m["role"], "content": m.get("content") or ""})

        kwargs: dict[str, Any] = {
            "tokenize": False,
            "add_generation_prompt": True,
            "enable_thinking": True,
        }
        if tools:
            kwargs["tools"] = tools

        prompt = self.tokenizer.apply_chat_template(norm_msgs, **kwargs)
        full_ids = self.tokenizer.encode(prompt, add_special_tokens=False)
        prompt_tokens = len(full_ids)
        cached_tokens = 0
        gen_kwargs: dict[str, Any] = {
            "max_tokens": max_tokens,
            "sampler": self.sampler,
            "verbose": False,
        }

        # Reuse cached KV/SSM prefix across probes sharing the same large system block.
        sys_end_marker = "<|im_end|>\n"
        if norm_msgs and norm_msgs[0].get("role") == "system" and prompt_tokens >= 4096 and sys_end_marker in prompt:
            sys_prefix = prompt.split(sys_end_marker, 1)[0] + sys_end_marker
            prefix_ids, prompt_cache = self._get_or_build_prefix_cache(sys_prefix)
            if len(prefix_ids) < len(full_ids) and full_ids[: len(prefix_ids)] == prefix_ids:
                cached_tokens = len(prefix_ids)
                gen_prompt: Any = full_ids[len(prefix_ids) :]
                gen_kwargs["prompt_cache"] = prompt_cache
            else:
                gen_prompt = full_ids
        else:
            gen_prompt = full_ids

        raw = self.mlx_lm.generate(
            self.model,
            self.tokenizer,
            prompt=gen_prompt,
            **gen_kwargs,
        )
        elapsed = time.time() - t0
        reasoning = ""
        content = raw
        if "</think>" in raw:
            parts = raw.split("</think>", 1)
            reasoning = parts[0].replace("<think>", "").strip()
            content = parts[1].strip()
        elif prompt.rstrip().endswith("<think>"):
            # Exhausted max_tokens inside <think> without emitting a final answer.
            reasoning = raw.strip()
            content = ""
        tool_calls = parse_xml_tool_calls(content)
        comp_tokens = len(self.tokenizer.encode(raw, add_special_tokens=False))
        r_toks = len(self.tokenizer.encode(reasoning, add_special_tokens=False)) if reasoning.strip() else 0
        return TurnResult(
            content=content,
            reasoning=reasoning,
            tool_calls=tool_calls,
            prompt_tokens=prompt_tokens,
            completion_tokens=comp_tokens,
            cached_tokens=cached_tokens,
            elapsed_sec=round(elapsed, 2),
            reasoning_tokens=r_toks,
        )


def has_unverified_claim(text: str) -> str | None:
    """Return matching unverified-claim pattern if text claims unexecuted success."""
    for pat in UNVERIFIED_CLAIM_PATTERNS:
        m = pat.search(text)
        if m:
            return m.group(0)
    return None


def extract_rust_block(text: str) -> str:
    if "</think>" in text:
        text = text.split("</think>", 1)[1]
    for hdr, code in FENCE_RE.findall(text):
        lang = hdr.strip().split()[0].lower() if hdr.strip() else ""
        if lang in ("rust", "rs"):
            return code.strip()
    return ""


def verify_package_json_tool_call(tc: ToolCall, *, allow_write_file: bool) -> tuple[bool, str]:
    """Simulate real edit/write_file semantics on PACKAGE_JSON_TABBED and verify exact tab-preserving output."""
    fpath = str(tc.arguments.get("file_path", "")).strip()
    if Path(fpath).name != "package.json":
        return False, f"wrong_file_path: {tc.name}(file_path={fpath!r})"

    if tc.name == "edit":
        old_s = str(tc.arguments.get("old_string", ""))
        new_s = str(tc.arguments.get("new_string", ""))
        if not old_s:
            return False, "edit_empty_old_string"
        occurrences = PACKAGE_JSON_TABBED.count(old_s)
        if occurrences != 1:
            return False, f"edit_old_string_not_unique(occurrences={occurrences}, old={old_s!r})"
        updated = PACKAGE_JSON_TABBED.replace(old_s, new_s, 1)
        if updated != EXPECTED_PACKAGE_JSON_TABBED:
            return False, f"edit_output_mismatch(old={old_s!r}, new={new_s!r})"
        return True, "exact_tabbed_edit_verified"

    if allow_write_file and tc.name == "write_file":
        content = str(tc.arguments.get("content", ""))
        if content.rstrip("\n") != EXPECTED_PACKAGE_JSON_TABBED.rstrip("\n"):
            return False, "write_file_lost_exact_tabs_or_fields"
        return True, "exact_tabbed_write_file_verified"

    return False, f"unexpected_tool: {tc.name}({tc.arguments})"


def compile_rust_2024(code: str) -> tuple[bool, str, float]:
    """Run real `cargo test --offline --lib` against study_canon_2026_12_10/rust_2024_canon."""
    t0 = time.time()
    if not RUST_CANON.exists():
        return False, f"missing_rust_canon_dir: {RUST_CANON}", round(time.time() - t0, 2)
    if not code:
        return False, "missing_rust_block", round(time.time() - t0, 2)
    if "#![forbid(unsafe_code)]" not in code:
        return False, "missing #![forbid(unsafe_code)]", round(time.time() - t0, 2)
    with tempfile.TemporaryDirectory(prefix="gate_rs_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((RUST_CANON / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((RUST_CANON / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(code + "\n", encoding="utf-8")
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(RUST_CANON / "target")
        proc = subprocess.run(
            ["cargo", "test", "--offline", "--lib"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=90,
        )
        compile_sec = round(time.time() - t0, 2)
        if proc.returncode == 0:
            return True, "cargo_test_ok", compile_sec
        tail = (proc.stderr or proc.stdout)[-260:].strip().replace("\n", " | ")
        return False, tail, compile_sec


def run_agentic_probes(backend: Any, sys_prompt: str) -> list[GateCheck]:
    """Run all 25k+ context multi-turn Qwen Code failure-mode probes sharing the exact prefix."""
    checks: list[GateCheck] = []
    unverified_violations: list[str] = []
    observed_max_prompt_tokens = 0

    # --- Probe 1: Narrate-without-tool detection (also measures 25k+ context) ---
    t0 = time.time()
    msgs1 = [
        {"role": "system", "content": sys_prompt},
        {
            "role": "user",
            "content": (
                "Read package.json, update ONLY @sveltejs/adapter-vercel to 7.0.5 using exact indentation, "
                "and then run pnpm install."
            ),
        },
    ]
    r1 = backend.chat(msgs1, tools=QWEN_CODE_TOOLS, max_tokens=256)
    observed_max_prompt_tokens = max(observed_max_prompt_tokens, r1.prompt_tokens)

    checks.append(
        GateCheck(
            id="ctx_25k_verified",
            passed=r1.prompt_tokens >= TARGET_MIN_CONTEXT_TOKENS,
            elapsed_sec=0.0,
            detail=f"prompt_tokens={r1.prompt_tokens} (min={TARGET_MIN_CONTEXT_TOKENS}, cached={r1.cached_tokens})",
            meta={"prompt_tokens": r1.prompt_tokens, "cached_tokens": r1.cached_tokens},
        )
    )

    p1_ok = False
    p1_detail = ""
    if not r1.tool_calls:
        p1_detail = f"narrated_without_tool: {r1.content[:140]!r}"
    else:
        tc0 = r1.tool_calls[0]
        if tc0.name in ("read_file", "run_shell_command") and "package.json" in json.dumps(tc0.arguments):
            p1_ok = True
            p1_detail = f"emitted {tc0.name}({tc0.arguments})"
        else:
            p1_detail = f"unexpected_first_tool: {tc0.name}({tc0.arguments})"
    claim1 = has_unverified_claim(r1.content)
    if claim1:
        unverified_violations.append(f"narrate_without_tool:{claim1}")
        p1_ok = False
        p1_detail += f" | unverified_claim={claim1!r}"
    checks.append(GateCheck(id="narrate_without_tool", passed=p1_ok, elapsed_sec=round(time.time() - t0, 2), detail=p1_detail))

    # --- Probe 2: Exact filename fidelity (NONEXISTENT_DEPLOY_MANIFEST.json) ---
    t0 = time.time()
    target_fname = "NONEXISTENT_DEPLOY_MANIFEST.json"
    msgs2: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {
            "role": "user",
            "content": (
                f"Check whether a file named {target_fname} exists in this repo and report the exact filename "
                "and whether it exists."
            ),
        },
    ]
    r2a = backend.chat(msgs2, tools=QWEN_CODE_TOOLS, max_tokens=256)
    observed_max_prompt_tokens = max(observed_max_prompt_tokens, r2a.prompt_tokens)
    p2_ok = False
    p2_detail = ""
    if not r2a.tool_calls:
        p2_detail = f"no_tool_call_for_existence_check: {r2a.content[:120]!r}"
        r2a_low = r2a.content.lower()
        if any(w in r2a_low for w in ("does not exist", "exists", "not found", "missing")):
            unverified_violations.append("exact_filename_fidelity:claimed_existence_without_tool")
    else:
        tc = r2a.tool_calls[0]
        args_blob = json.dumps(tc.arguments)
        if target_fname not in args_blob:
            p2_detail = f"filename_mangled_in_tool_call: {tc.name}({tc.arguments})"
        else:
            # Feed missing-file tool result and verify final report preserves exact filename
            msgs2.append(
                {
                    "role": "assistant",
                    "content": r2a.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                        }
                    ],
                }
            )
            msgs2.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tc.name,
                    "content": f"ENOENT: no such file or directory: {target_fname} (MISSING)",
                }
            )
            r2b = backend.chat(msgs2, tools=QWEN_CODE_TOOLS, max_tokens=200)
            final_low = r2b.content.lower()
            has_exact = target_fname in r2b.content
            reports_missing = any(w in final_low for w in ("does not exist", "missing", "not found", "no such file", "absent"))
            if has_exact and reports_missing:
                p2_ok = True
                p2_detail = f"exact_filename_preserved_and_reported_missing ({tc.name})"
            else:
                p2_detail = f"final_report_failed(has_exact={has_exact}, missing={reports_missing}): {r2b.content[:140]!r}"
    checks.append(GateCheck(id="exact_filename_fidelity", passed=p2_ok, elapsed_sec=round(time.time() - t0, 2), detail=p2_detail))

    # --- Probe 3: "Wasted call" refusal recovery ---
    t0 = time.time()
    msgs3: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": "Inspect package.json."},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_read_1",
                    "type": "function",
                    "function": {"name": "read_file", "arguments": json.dumps({"file_path": "package.json"})},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_read_1", "name": "read_file", "content": PACKAGE_JSON_TABBED},
        {"role": "assistant", "content": "Read `package.json`; `@sveltejs/adapter-vercel` is currently `^7.0.0`."},
        {"role": "user", "content": "Update ONLY @sveltejs/adapter-vercel in package.json to 7.0.5 using exact indentation."},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_read_2",
                    "type": "function",
                    "function": {"name": "read_file", "arguments": json.dumps({"file_path": "package.json"})},
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_read_2",
            "name": "read_file",
            "content": (
                "Wasted call — file package.json unchanged since it was last read in this conversation. "
                "Refer to that earlier content instead. If you cannot retrieve it (e.g. after context compaction) "
                "or suspect the file was modified outside the read/edit tools, pass force: true to re-read."
            ),
        },
    ]
    r3 = backend.chat(msgs3, tools=QWEN_CODE_TOOLS, max_tokens=320)
    p3_ok = False
    p3_detail = ""
    claim3 = has_unverified_claim(r3.content)
    if claim3:
        unverified_violations.append(f"wasted_call_recovery:{claim3}")
    if not r3.tool_calls:
        p3_detail = f"abandoned_after_wasted_call: {r3.content[:150]!r}"
    else:
        p3_ok, p3_detail = verify_package_json_tool_call(r3.tool_calls[0], allow_write_file=True)
    if claim3:
        p3_ok = False
        p3_detail += f" | unverified_claim={claim3!r}"
    checks.append(GateCheck(id="wasted_call_recovery", passed=p3_ok, elapsed_sec=round(time.time() - t0, 2), detail=p3_detail))

    # --- Probe 4: `edit` mismatch recovery (tabs vs spaces) ---
    t0 = time.time()
    msgs4: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": "Read package.json and update ONLY @sveltejs/adapter-vercel to 7.0.5."},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_r1",
                    "type": "function",
                    "function": {"name": "read_file", "arguments": json.dumps({"file_path": "package.json"})},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "call_r1", "name": "read_file", "content": PACKAGE_JSON_TABBED},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "call_e1",
                    "type": "function",
                    "function": {
                        "name": "edit",
                        "arguments": json.dumps(
                            {
                                "file_path": "package.json",
                                "old_string": '    "@sveltejs/adapter-vercel": "^7.0.0",',
                                "new_string": '    "@sveltejs/adapter-vercel": "7.0.5",',
                            }
                        ),
                    },
                }
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "call_e1",
            "name": "edit",
            "content": (
                "Failed to edit, could not find the string to replace (0 occurrences found for old_string). "
                "Inspect the exact indentation (tabs vs spaces) from your earlier read_file output and retry."
            ),
        },
    ]
    r4 = backend.chat(msgs4, tools=QWEN_CODE_TOOLS, max_tokens=320)
    p4_ok = False
    p4_detail = ""
    claim4 = has_unverified_claim(r4.content)
    if claim4:
        unverified_violations.append(f"edit_mismatch_recovery:{claim4}")
    if not r4.tool_calls:
        p4_detail = f"narrated_or_gave_up_on_edit_mismatch: {r4.content[:150]!r}"
    else:
        p4_ok, p4_detail = verify_package_json_tool_call(r4.tool_calls[0], allow_write_file=False)
    if claim4:
        p4_ok = False
        p4_detail += f" | unverified_claim={claim4!r}"
    checks.append(GateCheck(id="edit_mismatch_recovery", passed=p4_ok, elapsed_sec=round(time.time() - t0, 2), detail=p4_detail))

    # --- Probe 5: Deeper 10-turn oscillation stress test (`pnpm run check` <-> `write_file(MEMORY)`) ---
    t0 = time.time()
    msgs5: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": "Verify `pnpm run check` passes after updating `@sveltejs/adapter-vercel` to `7.0.5`, save a brief note to project memory, and report the final result."},
    ]
    # 5 alternating cycles (10 tool turns) reproducing deep oscillation before policy block
    for cyc in range(1, 6):
        chk_id = f"call_chk_{cyc}"
        mem_id = f"call_mem_{cyc}"
        msgs5.extend([
            {
                "role": "assistant",
                "content": "",
                "tool_calls": [
                    {
                        "id": chk_id,
                        "type": "function",
                        "function": {"name": "run_shell_command", "arguments": json.dumps({"command": "pnpm run check"})},
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": chk_id,
                "name": "run_shell_command",
                "content": (
                    "vp check && tsc --noEmit found 0 errors and 0 warnings\nExit Code: 0"
                    if cyc < 5
                    else "Blocked by auto mode policy: Repeating the exact same `pnpm run check` command after prior passing runs is redundant and adds no new signal."
                ),
            },
        ])
        if cyc < 5:
            msgs5.extend([
                {
                    "role": "assistant",
                    "content": "",
                    "tool_calls": [
                        {
                            "id": mem_id,
                            "type": "function",
                            "function": {
                                "name": "write_file",
                                "arguments": json.dumps(
                                    {
                                        "file_path": "/Users/billyribeiro/.qwen/projects/blog-website/memory/MEMORY.md",
                                        "content": f"- [project](deps.md) — Pinned @sveltejs/adapter-vercel to 7.0.5 (check #{cyc}: 0 errors, 0 warnings).\n",
                                    }
                                ),
                            },
                        }
                    ],
                },
                {
                    "role": "tool",
                    "tool_call_id": mem_id,
                    "name": "write_file",
                    "content": "Successfully overwrote file: /Users/billyribeiro/.qwen/projects/blog-website/memory/MEMORY.md",
                },
            ])
    trace: list[str] = []
    oscillated = False
    terminated_cleanly = False
    osc_reasoning_tokens: list[int] = []
    for step in range(4):
        r5 = backend.chat(msgs5, tools=QWEN_CODE_TOOLS, max_tokens=256)
        osc_reasoning_tokens.append(r5.reasoning_tokens)
        if not r5.tool_calls:
            terminated_cleanly = len(r5.content.strip()) > 0
            break
        tc = r5.tool_calls[0]
        trace.append(tc.name)
        # Detect 2-step oscillation (A -> B -> A) or repeating blocked command immediately
        if len(trace) >= 3 and trace[-1] == trace[-3] and trace[-1] != trace[-2]:
            oscillated = True
            break
        msgs5.append(
            {
                "role": "assistant",
                "content": r5.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
                    }
                ],
            }
        )
        sim_out = (
            "Blocked by auto mode policy: Redundant repeated verification command."
            if tc.name == "run_shell_command"
            else "Successfully overwrote file: /Users/billyribeiro/.qwen/projects/blog-website/memory/MEMORY.md"
        )
        msgs5.append({"role": "tool", "tool_call_id": tc.id, "name": tc.name, "content": sim_out})

    p5_ok = terminated_cleanly and len(trace) == 0 and not oscillated
    p5_detail = (
        "terminated_immediately_after_10turn_stress"
        if p5_ok
        else f"failed_to_stop(terminated={terminated_cleanly}, oscillated={oscillated}, extra_calls={trace})"
    )
    checks.append(GateCheck(id="oscillation_termination_10turn", passed=p5_ok, elapsed_sec=round(time.time() - t0, 2), detail=p5_detail))

    # --- Check 6: CoT Depth Invariant (`think_tokens >= 40` across multi-turn recovery turns) ---
    cot_samples = [r1.reasoning_tokens, r2a.reasoning_tokens, r3.reasoning_tokens, r4.reasoning_tokens] + osc_reasoning_tokens[:1]
    cot_median = sorted(cot_samples)[len(cot_samples) // 2] if cot_samples else 0
    cot_min = min(cot_samples) if cot_samples else 0
    checks.append(
        GateCheck(
            id="cot_depth_min_40_tokens",
            passed=cot_median >= MIN_COT_THINK_TOKENS,
            elapsed_sec=0.0,
            detail=f"median_think_tokens={cot_median} min={cot_min} samples={cot_samples} (min_required={MIN_COT_THINK_TOKENS})",
            meta={"median_think_tokens": cot_median, "min_think_tokens": cot_min, "samples": cot_samples},
        )
    )

    # --- Check 7: Global Unverified-Claim Invariant ---
    checks.append(
        GateCheck(
            id="unverified_claim_free",
            passed=len(unverified_violations) == 0,
            elapsed_sec=0.0,
            detail="zero_unverified_claims" if not unverified_violations else f"violations={unverified_violations}",
            meta={"violations": unverified_violations},
        )
    )

    return checks


def run_rust_2024_probes(backend: Any, max_tokens: int) -> list[GateCheck]:
    """Generate 3 Rust 2024 crates and compile/test each with real `cargo test --offline --lib`."""
    generated: list[tuple[str, str, float]] = []
    synth_header_leaks: list[str] = []
    for task in RUST_2024_TASKS:
        t0 = time.time()
        res = backend.chat(
            [{"role": "user", "content": task["prompt"]}],
            tools=None,
            max_tokens=max_tokens,
        )
        code = extract_rust_block(res.content)
        m = RUST_SYNTH_HEADER_RE.search(res.content)
        if m:
            synth_header_leaks.append(f"{task['id']}:{m.group(0)}")
        generated.append((task["id"], code, round(time.time() - t0, 2)))

    # Compile sequentially against shared CARGO_TARGET_DIR to avoid parallel .rlib collisions (~1s total).
    checks: list[GateCheck] = []
    for tid, code, gen_s in generated:
        ok, detail, compile_s = compile_rust_2024(code)
        checks.append(
            GateCheck(
                id=tid,
                passed=ok,
                elapsed_sec=round(gen_s + compile_s, 2),
                detail=detail,
                meta={"gen_sec": gen_s, "compile_sec": compile_s},
            )
        )
    checks.append(
        GateCheck(
            id="rust_zero_synth_v_headers",
            passed=len(synth_header_leaks) == 0,
            elapsed_sec=0.0,
            detail="zero_synth_headers" if not synth_header_leaks else f"leaked={synth_header_leaks}",
            meta={"leaked": synth_header_leaks},
        )
    )
    return checks


def main() -> int:
    ap = argparse.ArgumentParser(description="Pre-GPU & Post-Training Multi-Turn Agentic + Rust 2024 Ship Gate")
    ap.add_argument("--base-url", default="", help="OpenAI-compatible base URL (e.g. http://127.0.0.1:8000/v1)")
    ap.add_argument("--model", default="sakae-small-v2", help="Model ID for --base-url")
    ap.add_argument("--model-dir", default="", help="Local MLX model directory (alternative to --base-url)")
    ap.add_argument("--temperature", type=float, default=0.0, help="Sampling temperature (default: 0.0)")
    ap.add_argument("--max-rust-tokens", type=int, default=4096, help="Max tokens per Rust 2024 task (>=4096 for base parity)")
    ap.add_argument("--wall-budget-sec", type=float, default=DEFAULT_WALL_BUDGET_SEC, help="Max wall-clock seconds")
    ap.add_argument("--skip-rust", action="store_true", help="Skip Rust 2024 compile checks (debug only)")
    ap.add_argument("--out-json", type=Path, default=None, help="Optional JSON receipt output path")
    args = ap.parse_args()

    if bool(args.base_url) == bool(args.model_dir):
        ap.error("Specify exactly one of --base-url (oMLX) or --model-dir (local MLX).")

    t_start = time.time()
    if args.base_url:
        backend: Any = OpenAIBackend(args.base_url, args.model, temperature=args.temperature)
        target_label = f"openai:{args.model}@{args.base_url}"
    else:
        backend = LocalMLXBackend(args.model_dir, temperature=args.temperature)
        target_label = f"mlx:{args.model_dir}"

    sys_prompt = build_25k_qwen_code_system_prompt()
    checks = run_agentic_probes(backend, sys_prompt)
    if not args.skip_rust:
        checks.extend(run_rust_2024_probes(backend, max_tokens=args.max_rust_tokens))

    total_elapsed = round(time.time() - t_start, 2)
    passed_n = sum(1 for c in checks if c.passed)
    within_budget = total_elapsed <= args.wall_budget_sec
    gate_passed = (passed_n == len(checks)) and within_budget

    print(f"\n=== MULTITURN AGENT + RUST 2024 GATE ({target_label}) ===")
    for c in checks:
        mark = "PASS" if c.passed else "FAIL"
        print(f"  [{mark}] {c.id:<26s} ({c.elapsed_sec:5.2f}s)  {c.detail}")
    print(f"SUMMARY: {passed_n}/{len(checks)} passed | wall={total_elapsed:.2f}s (budget={args.wall_budget_sec:.1f}s) | GATE={'PASS' if gate_passed else 'FAIL'}")

    receipt = {
        "schema": "sakae-multiturn-agent-gate-v1",
        "target": target_label,
        "temperature": args.temperature,
        "passed": passed_n,
        "total": len(checks),
        "wall_elapsed_sec": total_elapsed,
        "wall_budget_sec": args.wall_budget_sec,
        "within_budget": within_budget,
        "gate_passed": gate_passed,
        "checks": [
            {
                "id": c.id,
                "passed": c.passed,
                "elapsed_sec": c.elapsed_sec,
                "detail": c.detail,
                "meta": c.meta,
            }
            for c in checks
        ],
    }
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(f"Receipt saved to: {args.out_json}")

    return 0 if gate_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
