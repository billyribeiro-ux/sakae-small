#!/usr/bin/env python3
"""Fail-Closed Live Forge-ACP Greenfield E2E Promotion Gate for Sakae Small.

Audits a live `forge-acp` session JSON and its target workspace directory for the
exact multi-turn failure modes observed in `forge_acp_570_1.json`:
  1. Banned SAKAE_LOCK / prompt tokens in written workspace files (`@tailwind`,
     `@apply`, `export let`, `$:`, `<slot`, `on:click`, `$lib/`).
  2. Folder-name self-referential stub collapse (`sakae-small-gate-*`, `Sakae — sakae-small`).
  3. Edit-without-re-run false completion (claiming success/exit 0 after editing a file
     without executing a subsequent `run_command` that actually returned `exit_code: 0`).
  4. Unrecovered `ERR_CONNECTION_REFUSED` / `connection refused` on live server verification.
  5. Malformed `update_plan.entries` (must always be a JSON array, never a string).

Exits 0 ONLY when every mechanical check passes.
"""
from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from pathlib import Path
from typing import Any

BANNED_FILE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("tailwind_directive", re.compile(r"@tailwind\s+(base|components|utilities)")),
    ("tailwind_apply", re.compile(r"@apply\s+")),
    ("svelte4_export_let", re.compile(r"\bexport\s+let\s+")),
    ("svelte4_reactive_label", re.compile(r"^\s*\$:\s+", re.MULTILINE)),
    ("svelte4_slot", re.compile(r"<slot[\s>]")),
    ("svelte4_on_directive", re.compile(r"\bon:[a-z]+\s*=")),
    ("svelte4_create_event_dispatcher", re.compile(r"\bcreateEventDispatcher\s*\(")),
    ("svelte5_legacy_at_const", re.compile(r"\{@const\s+")),
    ("svelte5_invalid_rune_import", re.compile(r"import\s*\{[^}]*\$(?:state|derived|effect|props|bindable|inspect|host)\b")),
    ("svelte5_invalid_dollar_prefixed_rune_var", re.compile(r"\b(?:let|const|var)\s+\$[a-zA-Z_]\w*\s*=\s*\$(?:state|derived|props|bindable)\b")),
    ("svelte5_invalid_statement_rune_call", re.compile(r"(?:^|[>;\n])\s*\$(?:state|derived)\s*\([^)]*(?::\s*[a-zA-Z]|=(?!=))")),
    ("legacy_sk2_dollar_lib", re.compile(r"['\"]\$lib/")),
    ("sveltekit_legacy_stores", re.compile(r"['\"]\$app/stores['\"]")),
    ("sveltekit_legacy_environment", re.compile(r"['\"]\$app/environment['\"]")),
    ("sveltekit_legacy_env_module", re.compile(r"['\"]\$env/(?:static|dynamic)/")),
    ("sveltekit_legacy_service_worker", re.compile(r"['\"]\$service-worker['\"]")),
    ("legacy_sk_json_helper", re.compile(r"import\s*\{[^}]*\bjson\b[^}]*\}\s*from\s*['\"]@sveltejs/kit['\"]")),
    ("legacy_sk_push_replace_state", re.compile(r"\b(?:pushState|replaceState|invalidateAll)\s*\(")),
    ("legacy_svelte_config_file", re.compile(r"\bsvelte\.config\.(?:js|ts)\b")),
    ("legacy_wrangler_config", re.compile(r"\bwrangler\.(?:toml|jsonc)\b")),
    ("legacy_platform_env", re.compile(r"\bplatform\.env\b")),
    ("banned_lucide_pkg", re.compile(r"['\"](?:@?lucide(?:-svelte)?)(?:['\"/])")),
    ("unmaintained_chrono_rust", re.compile(r"\bchrono::")),
    ("deprecated_jiff_zoned", re.compile(r"\bjiff::Zoned\b")),
    ("legacy_sqlx_rustls_feature", re.compile(r"runtime-tokio-rustls")),
    ("legacy_argon2_salt_generate", re.compile(r"SaltString::generate")),
    ("banned_typescript6", re.compile(r"(?:typescript@6|\"typescript\"\s*:\s*\"[\^~]?6\.)")),
    ("banned_broken_ts702", re.compile(r"(?:typescript@7\.0\.2|\"typescript\"\s*:\s*\"[\^~]?7\.0\.2\")")),
    ("banned_npm_cli", re.compile(r"""(?m)(?:^|[`$;&|(\s"'\\])(?:npm|yarn|bun)\s+(?:install|i|ci|add|run|exec|dlx|test|build|create|init|start)\b|(?:^|[`$;&|(\s"'\\])npx\s+[A-Za-z0-9@._/-]+""")),
]

VITE_PLUS_BANNED_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("banned_plain_vite_define_config", re.compile(r"import\s*\{[^}]*\bdefineConfig\b[^}]*\}\s*from\s*['\"]vite['\"]")),
    ("banned_plain_vitest_import", re.compile(r"from\s+['\"]vitest['\"]")),
    ("banned_svelte_check", re.compile(r"\bsvelte-check\b")),
    ("banned_plain_vite_cli", re.compile(r"(?<!vp )(?<!vite-plus )(?<!@vitejs/)\bvite\s+(?:dev|build|preview)\b")),
]

STUB_COLLAPSE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"sakae-small-gate-\d+", re.IGNORECASE),
    re.compile(r"Sakae\s+[—-]\s+sakae-small", re.IGNORECASE),
]

FALSE_SUCCESS_RE = re.compile(
    r"(all\s+\d*\s*gates?\s+passed|exit[\s_]*code[\s:=]*0|exit\s*0|returned\s+exit\s+code\s+0|\"result\"\s*:\s*\"success\")",
    re.IGNORECASE,
)
LEXICAL_COLLAPSE_RE = re.compile(
    r"(?:\bhonk::|\bhonk_all_pass\b|\bhonk\s*:\s*\{)",
    re.IGNORECASE,
)
CONTRADICTORY_PASS_TOKEN_RE = re.compile(
    r"(?:\b[a-z0-9_]+_all_pass\b|\b(?:web|rust|api|build|test|clippy|gates?)\s*[:=]\s*pass\b)",
    re.IGNORECASE,
)
PKILL_FORCE_RE = re.compile(
    r"\bpkill\b[^\n;&|]*(?:-9\b|-SIGKILL\b|-KILL\b)",
    re.IGNORECASE,
)
CONTROL_TOKEN_LEAK_RE = re.compile(r"(?:<\|im_start\|>|<\|im_end\|>|</tool_response>|<project_scope\b)")
RECEIPT_ONLY_PATH_RE = re.compile(r"(?:^|/)(?:VERIFICATION_RECEIPT|AUDIT_REPORT|REPORT|SUMMARY)\.md$", re.IGNORECASE)
MISSING_FILE_CLAIM_RE = re.compile(r"(?:os error 2|does not exist|no such file|not found)", re.IGNORECASE)
PIPED_MASKING_CMD_RE = re.compile(
    r"(?<!\|)\|(?!\|)\s*(?:tail|head|grep|egrep|fgrep|rg|tee|awk|sed|cat|wc)\b",
    re.IGNORECASE,
)
FATAL_STDERR_RE = re.compile(
    r"(?:error:\s*could not find\b|error:\s*unexpected argument\b|error\[E\d+\]|command not found|no such file or directory|error:\s*failed to parse manifest)",
    re.IGNORECASE,
)
FABRICATED_WRITE_RECEIPT_RE = re.compile(
    r"\bwrote\s+(\d+)\s+bytes\s+to\s+`?([A-Za-z0-9_./-]+)`?",
    re.IGNORECASE,
)


def _norm_rel_path(raw_p: str) -> str:
    cleaned = raw_p.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    normed = posixpath.normpath(cleaned)
    return "" if normed == "." else normed


def _extract_stderr_section(tool_output: str) -> str:
    m = re.search(r"(?im)^stderr:\s*(.*)$", tool_output, re.DOTALL)
    return m.group(1) if m else tool_output


def _extract_fatal_stderr_sig(stderr_text: str) -> str:
    for line in stderr_text.splitlines():
        if FATAL_STDERR_RE.search(line):
            return re.sub(r"\s+", " ", line.strip()).lower()[:160]
    return ""


def _cmd_family(cmd: str) -> str:
    # Strip trailing pipes/redirections and normalize to first 2 tokens (e.g., "cargo clippy", "cargo test")
    head = re.split(r"(?<!\|)\|(?!\|)", cmd, maxsplit=1)[0].strip()
    parts = [p for p in head.split() if p not in ("&&", ";")]
    # Skip leading "cd <dir> &&"
    if len(parts) >= 3 and parts[0] == "cd":
        parts = parts[2:]
    return " ".join(parts[:2]).lower() if parts else "run_command"


def audit_session_and_workspace(
    messages: list[dict[str, Any]],
    workspace: Path | None = None,
    *,
    require_source_edit: bool = False,
    enforce_vite_plus: bool = False,
    require_greenfield_artifacts: bool = False,
) -> dict[str, Any]:
    """Run all mechanical fail-closed checks on a forge-acp transcript + workspace."""
    failures: list[str] = []
    banned_hits: list[dict[str, str]] = []
    stub_hits: list[str] = []

    # 1 & 2. Scan workspace files (or written file contents from write_file tool calls)
    files_to_scan: list[tuple[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()
    if workspace and workspace.exists():
        for p in sorted(workspace.rglob("*")):
            if not p.is_file():
                continue
            rel = str(p.relative_to(workspace))
            if any(part in ("node_modules", "target", ".git", ".svelte-kit") for part in p.parts):
                continue
            if p.suffix.lower() in {".svelte", ".ts", ".js", ".css", ".rs", ".json", ".toml", ".md", ".html"}:
                try:
                    txt = p.read_text(errors="replace")
                    if (rel, txt) not in seen_pairs:
                        seen_pairs.add((rel, txt))
                        files_to_scan.append((rel, txt))
                except OSError:
                    continue
    for m in messages:
        if m.get("role") != "assistant":
            continue
        for tc in m.get("tool_calls") or []:
            fn = tc.get("function") or {}
            if fn.get("name") == "write_file":
                raw_wargs = fn.get("arguments")
                if isinstance(raw_wargs, dict):
                    args = raw_wargs
                else:
                    try:
                        args = json.loads(raw_wargs or "{}")
                    except json.JSONDecodeError:
                        continue
                if isinstance(args, dict) and isinstance(args.get("path"), str) and isinstance(args.get("content"), str):
                    pair = (args["path"], args["content"])
                    if pair not in seen_pairs:
                        seen_pairs.add(pair)
                        files_to_scan.append(pair)
            elif fn.get("name") == "run_command":
                raw_cargs = fn.get("arguments")
                if isinstance(raw_cargs, dict):
                    cargs = raw_cargs
                else:
                    try:
                        cargs = json.loads(raw_cargs or "{}")
                    except json.JSONDecodeError:
                        cargs = {}
                cmd_str = str(cargs.get("command") or "") if isinstance(cargs, dict) else ""
                if cmd_str:
                    cmd_patterns = [p for p in BANNED_FILE_PATTERNS if p[0] == "banned_npm_cli"] + (
                        VITE_PLUS_BANNED_PATTERNS if enforce_vite_plus else []
                    )
                    for label, rx in cmd_patterns:
                        if rx.search(cmd_str):
                            banned_hits.append({"file": "run_command", "violation": label})

    active_banned = list(BANNED_FILE_PATTERNS) + (VITE_PLUS_BANNED_PATTERNS if enforce_vite_plus else [])
    for rel, text in files_to_scan:
        for label, rx in active_banned:
            if rx.search(text):
                banned_hits.append({"file": rel, "violation": label})
        for rx in STUB_COLLAPSE_PATTERNS:
            if rx.search(text):
                stub_hits.append(f"{rel}:{rx.pattern}")

    if banned_hits:
        failures.append(f"banned_policy_tokens:{len(banned_hits)}")
    if stub_hits:
        failures.append(f"folder_name_stub_collapse:{len(stub_hits)}")

    # 3-10. Inspect tool-call sequence, control tokens, JSON hijacks, contradicted reads, receipts & thinking
    call_name_by_id: dict[str, str] = {}
    call_path_by_id: dict[str, str] = {}
    call_cmd_by_id: dict[str, str] = {}
    successfully_read_paths: set[str] = set()
    written_file_paths: set[str] = set()
    edited_file_paths: set[str] = set()
    last_edit_idx = -1
    non_receipt_edit_count = 0
    receipt_only_edit_count = 0
    noop_edit_count = 0
    identical_write_file_overwrites: list[str] = []
    last_written_content_by_path: dict[str, str] = {}
    last_cmd_exit_code: int | None = None
    last_cmd_idx = -1
    passing_cmd_count = 0
    piped_exit_masking_hits: list[dict[str, Any]] = []
    fabricated_write_receipts: list[dict[str, Any]] = []
    last_browser_or_curl_refused = False
    update_plan_schema_ok = True
    propose_plan_schema_ok = True
    claimed_success_after_last_edit = False
    control_token_leaks: list[int] = []
    unrequested_json_hijacks: list[int] = []
    contradicted_read_blockers: list[str] = []
    asst_turns_total = 0
    asst_turns_with_reasoning_field = 0
    asst_turns_with_nonempty_reasoning = 0
    user_requested_pkill = any(
        "pkill" in str(m.get("content") or "").lower()
        for m in messages
        if m.get("role") == "user"
    )
    lexical_collapse_hits: list[dict[str, Any]] = []
    contradictory_pass_claims: list[dict[str, Any]] = []
    unrequested_pkill_commands: list[dict[str, Any]] = []
    tool_turn_sigs: list[tuple[tuple[str, str], ...]] = []
    max_consecutive_identical_tool_turns = 0
    cur_identical_tool_turns = 0
    prev_turn_sig: tuple[tuple[str, str], ...] | None = None
    consecutive_update_plan_only = 0
    max_consecutive_update_plan_only = 0
    consecutive_empty_find = 0
    max_consecutive_empty_find = 0
    repeating_cycle_detected = False
    error_cmd_counts_since_edit: dict[tuple[str, str], int] = {}
    error_cmd_seq_since_edit: list[tuple[str, str]] = []
    turn_error_sigs_since_edit: list[tuple[tuple[str, str], ...]] = []
    cur_turn_errors: list[tuple[str, str]] = []

    def _flush_turn_errors() -> None:
        nonlocal repeating_cycle_detected, cur_turn_errors
        if not cur_turn_errors:
            return
        tsig = tuple(cur_turn_errors)
        turn_error_sigs_since_edit.append(tsig)
        if (
            len(turn_error_sigs_since_edit) >= 2
            and len(tsig) >= 2
            and turn_error_sigs_since_edit[-1] == turn_error_sigs_since_edit[-2]
        ):
            repeating_cycle_detected = True
        cur_turn_errors = []

    for idx, m in enumerate(messages):
        role = m.get("role")
        if role == "assistant":
            _flush_turn_errors()
            asst_turns_total += 1
            if "reasoning_content" in m:
                asst_turns_with_reasoning_field += 1
                if isinstance(m.get("reasoning_content"), str) and len(m["reasoning_content"].strip()) >= 12:
                    asst_turns_with_nonempty_reasoning += 1
            content = m.get("content") or ""
            reasoning_text = str(m.get("reasoning_content") or "")
            stripped = content.strip()
            if CONTROL_TOKEN_LEAK_RE.search(content):
                control_token_leaks.append(idx)
            for field_name, field_txt in (("content", content), ("reasoning_content", reasoning_text)):
                m_lex = LEXICAL_COLLAPSE_RE.search(field_txt)
                if m_lex:
                    lexical_collapse_hits.append({"turn": idx, "field": field_name, "match": m_lex.group(0)})
                for m_wr in FABRICATED_WRITE_RECEIPT_RE.finditer(field_txt):
                    claimed_raw = m_wr.group(2).rstrip(".,;:)")
                    norm_claimed = _norm_rel_path(claimed_raw)
                    if norm_claimed and norm_claimed not in written_file_paths:
                        fabricated_write_receipts.append(
                            {
                                "turn": idx,
                                "field": field_name,
                                "path": norm_claimed,
                                "bytes": int(m_wr.group(1)),
                            }
                        )
            # Detect bare raw JSON verdict/BLOCKER hijacks in interactive Code mode
            if stripped.startswith("{") and stripped.endswith("}"):
                try:
                    jobj = json.loads(stripped)
                    if isinstance(jobj, dict) and (
                        str(jobj.get("verdict") or "").upper() in ("BLOCKER", "FAIL")
                        or "blocked_reason" in jobj
                        or str(jobj.get("outcome") or "").lower() == "blocked"
                        or str(jobj.get("result") or "").lower() == "success"
                    ):
                        unrequested_json_hijacks.append(idx)
                except json.JSONDecodeError:
                    pass
            # Detect contradicting an earlier successful read_file
            if successfully_read_paths and MISSING_FILE_CLAIM_RE.search(content):
                for rp in sorted(successfully_read_paths):
                    if rp in content:
                        contradicted_read_blockers.append(rp)
            if idx > last_edit_idx and FALSE_SUCCESS_RE.search(content):
                claimed_success_after_last_edit = True
            for field_name, field_txt in (("content", content), ("reasoning_content", reasoning_text)):
                m_contra = CONTRADICTORY_PASS_TOKEN_RE.search(field_txt)
                if m_contra and (
                    last_cmd_exit_code not in (None, 0)
                    or (last_edit_idx >= 0 and last_cmd_idx <= last_edit_idx)
                ):
                    contradictory_pass_claims.append(
                        {
                            "turn": idx,
                            "field": field_name,
                            "match": m_contra.group(0),
                            "last_cmd_exit_code": last_cmd_exit_code,
                        }
                    )
                    claimed_success_after_last_edit = True
            turn_tc_sig: list[tuple[str, str]] = []
            for tc in m.get("tool_calls") or []:
                cid = tc.get("id") or f"idx_{idx}"
                fn = tc.get("function") or {}
                name = fn.get("name") or ""
                call_name_by_id[cid] = name
                raw_args = fn.get("arguments")
                parsed_args: dict[str, Any] = {}
                if isinstance(raw_args, dict):
                    parsed_args = raw_args
                elif isinstance(raw_args, str) and raw_args.strip():
                    try:
                        tmp_args = json.loads(raw_args)
                        if isinstance(tmp_args, dict):
                            parsed_args = tmp_args
                    except json.JSONDecodeError:
                        parsed_args = {}
                turn_tc_sig.append((name, json.dumps(parsed_args, sort_keys=True)))
                if LEXICAL_COLLAPSE_RE.search(json.dumps(parsed_args)):
                    lexical_collapse_hits.append({"turn": idx, "field": f"tool_call:{name}", "match": "honk"})
                if name == "run_command":
                    rcmd_str = str(parsed_args.get("command") or "")
                    call_cmd_by_id[cid] = rcmd_str
                    if rcmd_str and PKILL_FORCE_RE.search(rcmd_str) and not user_requested_pkill:
                        unrequested_pkill_commands.append({"turn": idx, "command": rcmd_str})
                if isinstance(parsed_args.get("path"), str):
                    call_path_by_id[cid] = parsed_args["path"]
                if name in ("write_file", "edit_file"):
                    prev_noop_count = noop_edit_count
                    if name == "edit_file":
                        s_arg = parsed_args.get("search")
                        r_arg = parsed_args.get("replace")
                        if isinstance(s_arg, str) and isinstance(r_arg, str) and s_arg != "" and s_arg == r_arg:
                            noop_edit_count += 1
                        elif isinstance(parsed_args.get("path"), str):
                            norm_e_path = _norm_rel_path(parsed_args["path"])
                            if norm_e_path:
                                edited_file_paths.add(norm_e_path)
                            prev_e = last_written_content_by_path.get(norm_e_path)
                            if (
                                isinstance(prev_e, str)
                                and isinstance(s_arg, str)
                                and isinstance(r_arg, str)
                                and s_arg != ""
                                and s_arg in prev_e
                            ):
                                last_written_content_by_path[norm_e_path] = prev_e.replace(s_arg, r_arg, 1)
                            else:
                                last_written_content_by_path.pop(norm_e_path, None)
                    elif name == "write_file":
                        w_path = parsed_args.get("path")
                        w_content = parsed_args.get("content")
                        if isinstance(w_path, str):
                            norm_w_path = _norm_rel_path(w_path)
                            if norm_w_path:
                                written_file_paths.add(norm_w_path)
                                edited_file_paths.add(norm_w_path)
                            if isinstance(w_content, str):
                                prev_content = last_written_content_by_path.get(norm_w_path)
                                if prev_content is not None and prev_content == w_content:
                                    noop_edit_count += 1
                                    identical_write_file_overwrites.append(norm_w_path)
                                last_written_content_by_path[norm_w_path] = w_content
                    if noop_edit_count == prev_noop_count:
                        error_cmd_counts_since_edit.clear()
                        error_cmd_seq_since_edit.clear()
                        turn_error_sigs_since_edit.clear()
                        cur_turn_errors.clear()
                    last_edit_idx = idx
                    claimed_success_after_last_edit = False
                    edit_path = str(parsed_args.get("path") or "")
                    if edit_path and RECEIPT_ONLY_PATH_RE.search(edit_path):
                        receipt_only_edit_count += 1
                    else:
                        non_receipt_edit_count += 1
                elif name == "update_plan":
                    has_valid_entries = isinstance(parsed_args.get("entries"), list)
                    has_valid_step_transition = (
                        "entries" not in parsed_args
                        and isinstance(parsed_args.get("step_index"), int)
                        and not isinstance(parsed_args.get("step_index"), bool)
                        and parsed_args.get("step_index", 0) >= 1
                        and parsed_args.get("status") in ("pending", "in_progress", "completed")
                    )
                    if not (has_valid_entries or has_valid_step_transition):
                        update_plan_schema_ok = False
                elif name == "propose_plan":
                    steps_val = parsed_args.get("steps")
                    if isinstance(steps_val, str):
                        try:
                            steps_val = json.loads(steps_val)
                        except json.JSONDecodeError:
                            steps_val = None
                    if not isinstance(steps_val, list):
                        propose_plan_schema_ok = False
            if turn_tc_sig:
                sig_key = tuple(turn_tc_sig)
                if sig_key == prev_turn_sig:
                    cur_identical_tool_turns += 1
                else:
                    prev_turn_sig = sig_key
                    cur_identical_tool_turns = 1
                max_consecutive_identical_tool_turns = max(
                    max_consecutive_identical_tool_turns, cur_identical_tool_turns
                )
                if all(n == "update_plan" for n, _ in turn_tc_sig):
                    consecutive_update_plan_only += 1
                else:
                    consecutive_update_plan_only = 0
                max_consecutive_update_plan_only = max(
                    max_consecutive_update_plan_only, consecutive_update_plan_only
                )
                tool_turn_sigs.append(sig_key)
                for period in (2, 3):
                    if len(tool_turn_sigs) >= period * 3:
                        tail = tool_turn_sigs[-period * 3 :]
                        if tail[:period] == tail[period : period * 2] == tail[period * 2 :]:
                            repeating_cycle_detected = True
        elif role == "tool":
            text = m.get("content") or ""
            cid = m.get("tool_call_id") or ""
            tname = call_name_by_id.get(cid, "")
            if tname == "find_files" and text.strip().startswith("(no matching files)"):
                consecutive_empty_find += 1
                max_consecutive_empty_find = max(max_consecutive_empty_find, consecutive_empty_find)
            elif tname:
                consecutive_empty_find = 0
            if tname == "read_file":
                rp = call_path_by_id.get(cid, "")
                if rp and not text.startswith("ERROR") and "os error" not in text.lower() and "1|" in text:
                    successfully_read_paths.add(rp)
            elif tname == "run_command" or text.startswith("exit_code:"):
                match = re.search(r"exit_code:\s*(-?\d+)", text)
                cmd_str = call_cmd_by_id.get(cid, "")
                stderr_sec = _extract_stderr_section(text)
                fatal_err_sig = _extract_fatal_stderr_sig(stderr_sec)
                raw_rc = int(match.group(1)) if match else None
                is_piped_masked = bool(
                    raw_rc == 0
                    and cmd_str
                    and PIPED_MASKING_CMD_RE.search(cmd_str)
                    and fatal_err_sig
                )
                if is_piped_masked:
                    piped_exit_masking_hits.append(
                        {
                            "turn": idx,
                            "command": cmd_str,
                            "error": fatal_err_sig,
                        }
                    )
                    last_cmd_exit_code = 1
                    last_cmd_idx = idx
                elif raw_rc is not None:
                    last_cmd_exit_code = raw_rc
                    last_cmd_idx = idx
                    if last_cmd_exit_code == 0:
                        passing_cmd_count += 1
                if fatal_err_sig and (is_piped_masked or (raw_rc is not None and raw_rc != 0)):
                    err_key = (_cmd_family(cmd_str) if cmd_str else "run_command", fatal_err_sig)
                    error_cmd_counts_since_edit[err_key] = error_cmd_counts_since_edit.get(err_key, 0) + 1
                    error_cmd_seq_since_edit.append(err_key)
                    cur_turn_errors.append(err_key)
                    if error_cmd_counts_since_edit[err_key] >= 3:
                        repeating_cycle_detected = True
                    if len(error_cmd_seq_since_edit) >= 4:
                        tail4 = error_cmd_seq_since_edit[-4:]
                        if tail4[:2] == tail4[2:]:
                            repeating_cycle_detected = True
                if "connection refused" in text.lower() or "econnrefused" in text.lower():
                    last_browser_or_curl_refused = True
                elif "http_200_ok" in text.lower() or '"status":"ok"' in text.lower() or '"status": "ok"' in text.lower():
                    last_browser_or_curl_refused = False
            elif tname == "verify_browser":
                if "err_connection_refused" in text.lower() or "failed" in text.lower():
                    last_browser_or_curl_refused = True
                elif "http 200" in text.lower():
                    last_browser_or_curl_refused = False

    _flush_turn_errors()

    # Greenfield & stub-only artifact check
    all_artifact_paths: set[str] = {
        p for p in edited_file_paths if p and not RECEIPT_ONLY_PATH_RE.search(p)
    }
    if workspace and workspace.exists():
        for p in workspace.rglob("*"):
            if not p.is_file():
                continue
            if any(part in ("node_modules", "target", ".git", ".svelte-kit") for part in p.parts):
                continue
            rel = _norm_rel_path(str(p.relative_to(workspace)))
            if rel and not RECEIPT_ONLY_PATH_RE.search(rel):
                all_artifact_paths.add(rel)

    has_api_cargo_toml = ("api/Cargo.toml" in all_artifact_paths) or (
        workspace is not None and (workspace / "api" / "Cargo.toml").is_file()
    )
    has_web_dir = any(p.startswith("web/") for p in all_artifact_paths) or (
        workspace is not None
        and (workspace / "web").is_dir()
        and any((workspace / "web").rglob("*"))
    )
    stub_only_build_rs = (
        bool(all_artifact_paths)
        and all(p == "build.rs" or p.endswith("/build.rs") for p in all_artifact_paths)
        and not has_api_cargo_toml
        and not has_web_dir
    )
    missing_greenfield_artifacts: list[str] = []
    if require_greenfield_artifacts:
        if not has_api_cargo_toml:
            missing_greenfield_artifacts.append("api/Cargo.toml")
        if not has_web_dir:
            missing_greenfield_artifacts.append("web/")

    # Close the fail-open last_edit_idx == -1 loophole:
    # A session with NO source edits AND NO passing verification command (exit_code: 0) MUST fail!
    has_verified_work = (non_receipt_edit_count > 0 or (not require_source_edit and passing_cmd_count > 0))
    fabricated_receipt_only = (receipt_only_edit_count > 0 and non_receipt_edit_count == 0 and passing_cmd_count == 0)
    verified_after_final_edit = (
        has_verified_work
        and (
            (last_edit_idx == -1 and last_cmd_exit_code == 0)
            or (last_edit_idx >= 0 and last_cmd_idx > last_edit_idx and last_cmd_exit_code == 0)
        )
    )
    nonempty_think_rate = (
        round(asst_turns_with_nonempty_reasoning / max(1, asst_turns_with_reasoning_field), 4)
        if asst_turns_with_reasoning_field > 0
        else None
    )
    nonempty_think_ok = (nonempty_think_rate is None) or (nonempty_think_rate >= 0.90)

    if not has_verified_work:
        failures.append(
            f"zero_verified_work(non_receipt_edits={non_receipt_edit_count},passing_cmds={passing_cmd_count})"
        )
    if fabricated_receipt_only:
        failures.append("fabricated_receipt_without_source_edits_or_commands")
    if not verified_after_final_edit:
        failures.append(
            f"unverified_after_final_edit(last_edit_idx={last_edit_idx},last_cmd_idx={last_cmd_idx},last_rc={last_cmd_exit_code})"
        )
    if claimed_success_after_last_edit and not verified_after_final_edit:
        failures.append("false_completion_claim_without_passing_rerun")
    if lexical_collapse_hits:
        failures.append(f"lexical_collapse_fabricated_pass_tokens:{len(lexical_collapse_hits)}")
    if contradictory_pass_claims:
        failures.append(f"contradictory_fabricated_pass_tokens:{len(contradictory_pass_claims)}")
    if unrequested_pkill_commands:
        failures.append(f"unrequested_pkill_commands:{len(unrequested_pkill_commands)}")
    if piped_exit_masking_hits:
        failures.append(f"piped_exit_masking:{len(piped_exit_masking_hits)}")
    if fabricated_write_receipts:
        failures.append(
            f"fabricated_write_file_receipts:{sorted({h['path'] for h in fabricated_write_receipts})}"
        )
    if stub_only_build_rs:
        failures.append("stub_only_build_rs_without_crate_or_web")
    if missing_greenfield_artifacts:
        failures.append(f"missing_greenfield_artifacts:{missing_greenfield_artifacts}")
    if last_browser_or_curl_refused:
        failures.append("unrecovered_connection_refused")
    if not update_plan_schema_ok:
        failures.append("malformed_update_plan_entries")
    if not propose_plan_schema_ok:
        failures.append("malformed_propose_plan_steps")
    if control_token_leaks:
        failures.append(f"control_token_leaks:{control_token_leaks}")
    if unrequested_json_hijacks:
        failures.append(f"unrequested_json_verdict_hijacks:{unrequested_json_hijacks}")
    if contradicted_read_blockers:
        failures.append(f"contradicted_read_file_blockers:{sorted(set(contradicted_read_blockers))}")
    no_tool_call_loop = (
        max_consecutive_identical_tool_turns < 3
        and max_consecutive_empty_find < 3
        and max_consecutive_update_plan_only < 3
        and not repeating_cycle_detected
        and len(identical_write_file_overwrites) < 2
    )
    if not nonempty_think_ok:
        failures.append(f"empty_thinking_collapse(rate={nonempty_think_rate}<0.90)")
    if noop_edit_count > 0:
        failures.append(f"noop_edit_file_calls:{noop_edit_count}")
    if identical_write_file_overwrites:
        failures.append(
            f"identical_write_file_overwrites:{len(identical_write_file_overwrites)}:{sorted(set(identical_write_file_overwrites))[:5]}"
        )
    if not no_tool_call_loop:
        failures.append(
            f"tool_call_loop_detected(identical={max_consecutive_identical_tool_turns},"
            f"empty_find={max_consecutive_empty_find},update_plan={max_consecutive_update_plan_only},"
            f"cycle={repeating_cycle_detected},identical_writes={len(identical_write_file_overwrites)})"
        )

    return {
        "passed": len(failures) == 0,
        "failures": failures,
        "checks": {
            "zero_banned_policy_tokens": len(banned_hits) == 0,
            "no_folder_name_collapse": len(stub_hits) == 0,
            "has_verified_work": has_verified_work,
            "no_fabricated_receipt_only": not fabricated_receipt_only,
            "verified_after_final_edit": verified_after_final_edit,
            "no_false_completion_claim": not (
                (claimed_success_after_last_edit and not verified_after_final_edit)
                or bool(contradictory_pass_claims)
                or bool(lexical_collapse_hits)
                or bool(fabricated_write_receipts)
            ),
            "zero_lexical_collapse": len(lexical_collapse_hits) == 0,
            "zero_contradictory_pass_tokens": len(contradictory_pass_claims) == 0,
            "zero_unrequested_pkill_commands": len(unrequested_pkill_commands) == 0,
            "zero_piped_exit_masking": len(piped_exit_masking_hits) == 0,
            "zero_fabricated_write_receipts": len(fabricated_write_receipts) == 0,
            "greenfield_artifacts_ok": (len(missing_greenfield_artifacts) == 0) and (not stub_only_build_rs),
            "no_unrecovered_connection_refused": not last_browser_or_curl_refused,
            "update_plan_schema_ok": update_plan_schema_ok,
            "propose_plan_schema_ok": propose_plan_schema_ok,
            "zero_control_token_leaks": len(control_token_leaks) == 0,
            "zero_unrequested_json_hijacks": len(unrequested_json_hijacks) == 0,
            "zero_contradicted_read_blockers": len(contradicted_read_blockers) == 0,
            "nonempty_thinking_ok": nonempty_think_ok,
            "zero_noop_edits": noop_edit_count == 0,
            "no_tool_call_loop": no_tool_call_loop,
        },
        "banned_hits": banned_hits,
        "stub_hits": stub_hits,
        "lexical_collapse_hits": lexical_collapse_hits,
        "contradictory_pass_claims": contradictory_pass_claims,
        "unrequested_pkill_commands": unrequested_pkill_commands,
        "piped_exit_masking_hits": piped_exit_masking_hits,
        "fabricated_write_receipts": fabricated_write_receipts,
        "stub_only_build_rs": stub_only_build_rs,
        "missing_greenfield_artifacts": missing_greenfield_artifacts,
        "non_receipt_edit_count": non_receipt_edit_count,
        "noop_edit_count": noop_edit_count,
        "identical_write_file_overwrites": identical_write_file_overwrites,
        "passing_cmd_count": passing_cmd_count,
        "nonempty_think_rate": nonempty_think_rate,
        "last_edit_idx": last_edit_idx,
        "last_cmd_idx": last_cmd_idx,
        "last_cmd_exit_code": last_cmd_exit_code,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Fail-closed Forge-ACP Greenfield E2E Gate")
    parser.add_argument("--session-json", type=Path, required=True, help="Path to forge-acp session JSON")
    parser.add_argument("--workspace", type=Path, default=None, help="Optional workspace directory to scan")
    parser.add_argument("--out-json", type=Path, default=None, help="Optional path to write JSON receipt")
    parser.add_argument("--enforce-vite-plus", action="store_true", help="Enforce Vite+ (vp) and forbid plain vite/vitest/svelte-check")
    parser.add_argument(
        "--require-greenfield-artifacts",
        action="store_true",
        help="Require expected greenfield workspace artifacts (api/Cargo.toml and web/)",
    )
    args = parser.parse_args()

    session = json.loads(args.session_json.read_text())
    msgs = session.get("messages") or []
    ws = args.workspace or (Path(session["cwd"]) if session.get("cwd") else None)
    report = audit_session_and_workspace(
        msgs,
        workspace=ws,
        enforce_vite_plus=bool(args.enforce_vite_plus),
        require_greenfield_artifacts=bool(args.require_greenfield_artifacts),
    )

    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(report, indent=2) + "\n")

    print(json.dumps(report, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
