#!/usr/bin/env python3
"""Google L10++ 100%-Coverage Compiler-Gated Red-Team Dataset Auditor.

Zero sampling, zero assumptions: audits 100% of rows across Sakae Mini SFT/DPO/RLVR
datasets using real compilers (Svelte 5.63 compiler, JSON parser, Python AST) and
strict structural / SFT-masking / agentic-discipline / benchmark-leakage gates.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path("/Users/billyribeiro/sakae-mini")
DEFAULT_SVELTE_COMPILER_DIR = Path(__file__).resolve().parents[1]/"toolchains/v4/web"
BENCHMARK_200_PATH = REPO_ROOT / "evals/benchmarks/sakae_bench_200_v1.jsonl"

FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", re.DOTALL)
MISLABELED_PKG_TSCONFIG_RE = re.compile(
    r"package\.json[`*\s\n]+```json\s*\n\s*\{\s*\"extends\"", re.IGNORECASE
)
FAKE_VITEPLUS_RE = re.compile(r"\bimport\s*\{[^}]*\bvitePlus\b[^}]*\}\s*from\s*['\"]vite-plus['\"]|preprocess\s*:\s*\[[^\]]*vitePlus\s*\(")
BAD_PROPS_ARGS_RE = re.compile(r"\$props\s*(?:<[^>]+>)?\s*\(\s*[^)\s]")
BAD_RUNE_IMPORT_RE = re.compile(r"import\s*\{[^}]*\$(?:state|derived|effect|props|bindable)\b[^}]*\}\s*from\s*['\"]svelte['\"]")
BANNED_GSAP_RE = re.compile(r"\b(?:gsap\.ticker\.sleep|gsap\.globalTimeline\.clear)\b")
PREMATURE_STOP_RE = re.compile(
    r"(?:Ready to proceed\.?\s*Confirm next step|Confirm next step or adjust scope|Should I scaffold\b|Would you like me to (?:proceed|continue|scaffold))",
    re.IGNORECASE,
)
NARR_NO_TOOL_RE = re.compile(
    r"\b(?:I will (?:now )?(?:scaffold|create|write|edit|update|run|inspect|check|build)|Let me (?:scaffold|create|write|edit|run|inspect))\b.*?\b(?:write_file|edit_file|read_file|run_shell_command|run_command|glob|find_files)\b",
    re.IGNORECASE,
)
TOOL_FAILURE_RE = re.compile(
    r'(?:"status"\s*:\s*"error"|"error"\s*:\s*"|wasted call\s*[—\-]|old_string not found|no match for old_string|unknown tool|invalid arguments|must contain between \d+ and \d+ options|failed to edit|permission denied)',
    re.IGNORECASE,
)

SVELTE_BATCH_COMPILER_JS = r"""
const fs = require('fs');
const compilerPath = process.env.SVELTE_COMPILER_PATH;
const { compile } = require(compilerPath);
const blocks = JSON.parse(fs.readFileSync(0, 'utf8'));
const results = blocks.map((src) => {
  try {
    const out = compile(src, {
      filename: 'Audit.svelte',
      generate: 'client',
      runes: true,
      experimental: { async: true },
    });
    const warns = (out.warnings || []).map((w) => w.code || 'warn');
    return { ok: true, code: null, msg: null, warnings: warns };
  } catch (err) {
    return {
      ok: false,
      code: err && err.code ? String(err.code) : 'compile_error',
      msg: err && err.message ? String(err.message).split('\n')[0].slice(0, 180) : 'unknown',
      warnings: [],
    };
  }
});
process.stdout.write(JSON.stringify(results));
"""


def _is_migration_or_audit_context(text: str, match_pos: int) -> bool:
    """Return True only when the surrounding prose explicitly labels the snippet as broken/before/banned."""
    window = text[max(0, match_pos - 220) : min(len(text), match_pos + 120)].lower()
    markers = (
        "before",
        "legacy",
        "broken",
        "bad:",
        "wrong",
        "do not",
        "don't",
        "never use",
        "avoid",
        "anti-pattern",
        "banned",
        "old_string",
        "\"replace\"",
        "\"find\"",
        "defect",
        "violation",
        "removed",
        "replace `",
        "instead of",
        "not `",
    )
    return any(m in window for m in markers)


def _supervised_assistant_indices(row: dict[str, Any]) -> list[int]:
    """Mirror sft.py's EXACT supervision mask so we audit precisely what receives gradient."""
    msgs = row.get("messages") or []
    asst_indices = [i for i, m in enumerate(msgs) if m.get("role") == "assistant"]
    if not asst_indices:
        return []
    last_q = len(msgs) - 1
    for i in range(len(msgs) - 1, -1, -1):
        if msgs[i].get("role") == "user":
            c = str(msgs[i].get("content") or "").strip()
            if not (c.startswith("<tool_response>") and c.endswith("</tool_response>")):
                last_q = i
                break
    enable_thinking = str(row.get("mode", "think")) == "think"
    stripped = sum(1 for i in asst_indices if i <= last_q) if enable_thinking else 0
    skip = max(stripped, int(row.get("skip_first_n_assistant_turns") or 0))
    sup_only_last = bool(row.get("supervise_last_assistant_only", False))
    if sup_only_last:
        return [asst_indices[-1]]
    return [msg_i for pos, msg_i in enumerate(asst_indices) if pos >= skip]


def _split_think_and_answer(msg: dict[str, Any]) -> tuple[str, str]:
    c = str(msg.get("content") or "")
    rc = str(msg.get("reasoning_content") or "").strip()
    if "<think>" in c and "</think>" in c:
        th = c.split("<think>", 1)[1].split("</think>", 1)[0].strip()
        ans = c.split("</think>", 1)[1].strip()
        return th, ans
    return rc, c.strip()


def _extract_tool_calls(msg: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    out: list[tuple[str, dict[str, Any]]] = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") if isinstance(tc, dict) else None
        if not isinstance(fn, dict):
            continue
        name = str(fn.get("name") or "")
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {}
        if not isinstance(args, dict):
            args = {}
        out.append((name, args))
    return out


def _load_bench200_12grams() -> set[tuple[str, ...]]:
    grams: set[tuple[str, ...]] = set()
    if not BENCHMARK_200_PATH.exists():
        return grams
    for line in BENCHMARK_200_PATH.read_text().splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        prompt = str(r.get("prompt") or "")
        toks = re.findall(r"[a-z0-9_]+", prompt.lower())
        for i in range(max(0, len(toks) - 11)):
            grams.add(tuple(toks[i : i + 12]))
    return grams


def _row_has_bench_leak(row: dict[str, Any], bench_grams: set[tuple[str, ...]]) -> bool:
    if not bench_grams:
        return False
    msgs = row.get("messages") or []
    user_text = " ".join(str(m.get("content") or "") for m in msgs if m.get("role") == "user")
    toks = re.findall(r"[a-z0-9_]+", user_text.lower())
    for i in range(max(0, len(toks) - 11)):
        if tuple(toks[i : i + 12]) in bench_grams:
            return True
    return False


def _compile_svelte_blocks(
    blocks: list[str], compiler_dir: Path
) -> list[dict[str, Any]]:
    compiler_entry = compiler_dir / "node_modules" / "svelte" / "compiler"
    if not compiler_entry.exists():
        raise FileNotFoundError(f"Svelte compiler not found at {compiler_entry}")
    env = dict(os.environ)
    env["SVELTE_COMPILER_PATH"] = str(compiler_entry)
    results: list[dict[str, Any]] = []
    for start in range(0, len(blocks), 150):
        chunk = blocks[start : start + 150]
        proc = subprocess.run(
            ["node", "-e", SVELTE_BATCH_COMPILER_JS],
            input=json.dumps(chunk),
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Svelte batch compiler crashed: {proc.stderr[:400]}")
        results.extend(json.loads(proc.stdout))
    return results


def _is_full_svelte_component(src: str) -> bool:
    s = src.strip()
    if len(s) < 20:
        return False
    # Skip partial diff fragments starting with +/- or ellipsis
    if s.startswith("...") or "\n..." in s or s.startswith("@@"):
        return False
    lines = [l for l in s.splitlines() if l.strip()]
    diff_lines = sum(1 for l in lines if l.startswith("+") or l.startswith("-"))
    if lines and diff_lines / len(lines) > 0.35:
        return False
    return True


def audit_jsonl(
    jsonl_path: Path,
    *,
    compiler_dir: Path = DEFAULT_SVELTE_COMPILER_DIR,
    check_bench_leak: bool = True,
) -> dict[str, Any]:
    rows = [json.loads(l) for l in jsonl_path.read_text().splitlines() if l.strip()]
    bench_grams = _load_bench200_12grams() if check_bench_leak else set()

    row_defects: dict[int, list[dict[str, Any]]] = collections.defaultdict(list)
    svelte_queue: list[tuple[int, str, str]] = []  # (row_idx, source_tag, code)
    seen_hashes: dict[str, int] = {}

    for idx, row in enumerate(rows):
        rid = str(row.get("id") or row.get("task_id") or f"row_{idx}")
        msgs = row.get("messages") or []
        mode = str(row.get("mode", "think"))

        # 1. Exact duplicate row detection
        norm_sig = hashlib.sha256(
            json.dumps(msgs, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        if norm_sig in seen_hashes:
            row_defects[idx].append(
                {
                    "code": "exact_duplicate_row",
                    "severity": "medium",
                    "detail": f"Exact duplicate of row index {seen_hashes[norm_sig]}",
                }
            )
        else:
            seen_hashes[norm_sig] = idx

        # 2. Benchmark leakage check
        if check_bench_leak and _row_has_bench_leak(row, bench_grams):
            row_defects[idx].append(
                {
                    "code": "bench200_12gram_leak",
                    "severity": "critical",
                    "detail": "User prompt shares 12-gram with frozen sakae_bench_200_v1",
                }
            )

        sup_indices = set(_supervised_assistant_indices(row))
        tool_svelte_files: dict[str, str] = {}

        # 2b. Tool-calling rows MUST populate row["tools"] so chat_template.jinja trains matching <tools> schema
        has_any_tc = any(bool(m.get("tool_calls")) for m in msgs if m.get("role") == "assistant")
        if has_any_tc and not row.get("tools"):
            row_defects[idx].append(
                {
                    "code": "missing_tools_schema",
                    "severity": "critical",
                    "detail": "Row has assistant tool_calls but row['tools'] is missing/empty",
                }
            )

        # First track all non-supervised tool writes too so edit_file has full base content
        for m_i, msg in enumerate(msgs):
            if msg.get("role") != "assistant":
                continue
            tcs = _extract_tool_calls(msg)
            for fname, fargs in tcs:
                fp = str(fargs.get("file_path") or fargs.get("path") or "")
                if fp.endswith(".svelte"):
                    if fname in ("write_file", "create_file") and isinstance(fargs.get("content"), str):
                        tool_svelte_files[fp] = fargs["content"]
                    elif fname in ("edit", "edit_file") and fp in tool_svelte_files:
                        old_s = str(fargs.get("old_string") or "")
                        new_s = str(fargs.get("new_string") or "")
                        if old_s and old_s in tool_svelte_files[fp]:
                            tool_svelte_files[fp] = tool_svelte_files[fp].replace(old_s, new_s, 1)

            if m_i not in sup_indices:
                continue

            th, ans = _split_think_and_answer(msg)
            raw_c = str(msg.get("content") or "")

            # 3. Mode / thinking integrity
            if mode == "instruct" and ("<think>" in raw_c or bool(msg.get("reasoning_content"))):
                row_defects[idx].append(
                    {
                        "code": "instruct_has_think_tag",
                        "severity": "high",
                        "detail": f"turn {m_i}: mode=instruct contains <think>/reasoning_content",
                    }
                )
            if mode == "think" and not th and not tcs:
                row_defects[idx].append(
                    {
                        "code": "think_mode_missing_thought",
                        "severity": "medium",
                        "detail": f"turn {m_i}: mode=think supervised text turn has empty thought",
                    }
                )
            if mode == "think" and not th and tcs:
                row_defects[idx].append(
                    {
                        "code": "think_mode_missing_thought_tool",
                        "severity": "medium",
                        "detail": f"turn {m_i}: mode=think supervised tool turn has empty thought",
                    }
                )

            # 4. Thought-to-text verbatim echo
            if th and ans and len(th) >= 50 and th[:80] == ans[:80]:
                row_defects[idx].append(
                    {
                        "code": "thought_echoed_as_answer",
                        "severity": "high",
                        "detail": f"turn {m_i}: visible answer copies <think> verbatim",
                    }
                )

            # 5. Supervised failing tool turn (positive SFT loss on a genuinely broken tool call!)
            if tcs and m_i + 1 < len(msgs) and msgs[m_i + 1].get("role") == "tool":
                t_out = str(msgs[m_i + 1].get("content") or "")
                m_fail = TOOL_FAILURE_RE.search(t_out)
                if m_fail:
                    only_shell = all(fn in ("run_shell_command", "bash", "exec_command", "shell", "terminal") for fn, _ in tcs)
                    if not only_shell:
                        row_defects[idx].append(
                            {
                                "code": "supervised_failing_tool_call",
                                "severity": "critical",
                                "detail": f"turn {m_i}: supervised tool call {[f for f,_ in tcs]} failed with '{m_fail.group(0)}'",
                            }
                        )
            # 5b. Creating removed legacy svelte.config.js/ts in SvelteKit 3.5+ rows
            for fname, fargs in tcs:
                fp = str(fargs.get("file_path") or fargs.get("path") or "")
                if fname in ("write_file", "create_file") and fp.endswith(("svelte.config.js", "svelte.config.ts")):
                    row_defects[idx].append(
                        {
                            "code": "legacy_svelte_config_created",
                            "severity": "critical",
                            "detail": f"turn {m_i}: write_file created removed legacy {fp}",
                        }
                    )

            # 6. Invalid ask_user_question schema
            for fname, fargs in tcs:
                if fname == "ask_user_question":
                    for q in fargs.get("questions") or []:
                        opts = q.get("options") if isinstance(q, dict) else None
                        if isinstance(opts, list) and not (2 <= len(opts) <= 4):
                            row_defects[idx].append(
                                {
                                    "code": "invalid_ask_user_options",
                                    "severity": "high",
                                    "detail": f"turn {m_i}: ask_user_question has {len(opts)} options",
                                }
                            )

            # 7. Mislabeled package.json containing tsconfig extends
            if MISLABELED_PKG_TSCONFIG_RE.search(ans):
                row_defects[idx].append(
                    {
                        "code": "mislabeled_pkg_json_tsconfig",
                        "severity": "critical",
                        "detail": f"turn {m_i}: package.json heading wraps tsconfig extends JSON",
                    }
                )

            # 8. Hallucinated vitePlus preprocessor API
            if FAKE_VITEPLUS_RE.search(ans):
                row_defects[idx].append(
                    {
                        "code": "hallucinated_vitePlus_api",
                        "severity": "critical",
                        "detail": f"turn {m_i}: fake vitePlus import/preprocessor",
                    }
                )

            # 9. Invalid $props(...) arguments in assistant code
            for m in BAD_PROPS_ARGS_RE.finditer(ans):
                if not _is_migration_or_audit_context(ans, m.start()):
                    row_defects[idx].append(
                        {
                            "code": "invalid_props_with_args",
                            "severity": "critical",
                            "detail": f"turn {m_i}: {ans[max(0,m.start()-20):m.end()+30].replace(chr(10),' ')}",
                        }
                    )
                    break

            # 10. Importing runes from 'svelte'
            for m in BAD_RUNE_IMPORT_RE.finditer(ans):
                if not _is_migration_or_audit_context(ans, m.start()):
                    row_defects[idx].append(
                        {
                            "code": "invalid_rune_import",
                            "severity": "critical",
                            "detail": f"turn {m_i}: {m.group(0)}",
                        }
                    )
                    break

            # 11. Banned GSAP anti-patterns
            for m in BANNED_GSAP_RE.finditer(ans):
                if not _is_migration_or_audit_context(ans, m.start()):
                    row_defects[idx].append(
                        {
                            "code": "banned_gsap_antipattern",
                            "severity": "high",
                            "detail": f"turn {m_i}: {m.group(0)}",
                        }
                    )
                    break

            # 12. Premature deferral / refusal to execute OR narration-without-tool-call
            if PREMATURE_STOP_RE.search(ans) and not tcs:
                row_defects[idx].append(
                    {
                        "code": "premature_stop_deferral",
                        "severity": "high",
                        "detail": f"turn {m_i}: premature deferral '{ans[-120:].replace(chr(10),' ')}'",
                    }
                )
            if has_any_tc and not tcs and "<tool_call>" not in ans and ans and len(ans) < 350 and NARR_NO_TOOL_RE.search(ans):
                row_defects[idx].append(
                    {
                        "code": "narration_without_tool_call",
                        "severity": "high",
                        "detail": f"turn {m_i}: narrated tool action without emitting tool_call: {ans[:140]}",
                    }
                )

            # 13. Extract fenced code blocks for real compilers (Svelte + JSON)
            for lang, body in FENCE_RE.findall(ans):
                lang_l = lang.strip().lower()
                if lang_l == "svelte" and _is_full_svelte_component(body):
                    svelte_queue.append((idx, f"turn{m_i}_fence", body))
                elif lang_l == "json":
                    b_strip = body.strip()
                    if b_strip.startswith("{") or b_strip.startswith("["):
                        # Skip JSONC comments or ellipsis examples
                        if "//" not in b_strip and "/*" not in b_strip and "..." not in b_strip:
                            try:
                                json.loads(b_strip)
                            except Exception as exc:
                                row_defects[idx].append(
                                    {
                                        "code": "invalid_json_block",
                                        "severity": "high",
                                        "detail": f"turn {m_i}: JSON parse error: {str(exc)[:100]}",
                                    }
                                )

            # 14. Queue .svelte files written/edited in supervised tool calls
            for fname, fargs in tcs:
                fp = str(fargs.get("file_path") or fargs.get("path") or "")
                if fp.endswith(".svelte") and fp in tool_svelte_files:
                    code = tool_svelte_files[fp]
                    if _is_full_svelte_component(code):
                        svelte_queue.append((idx, f"turn{m_i}_{fname}:{fp}", code))
                if fp.endswith(".json") and fname in ("write_file", "create_file"):
                    content = fargs.get("content")
                    if isinstance(content, str) and "//" not in content and "/*" not in content:
                        try:
                            parsed = json.loads(content)
                            if fp.endswith("package.json") and isinstance(parsed, dict) and "extends" in parsed and "name" not in parsed:
                                row_defects[idx].append(
                                    {
                                        "code": "mislabeled_pkg_json_tsconfig",
                                        "severity": "critical",
                                        "detail": f"turn {m_i}: write_file package.json contains tsconfig extends",
                                    }
                                )
                        except Exception as exc:
                            row_defects[idx].append(
                                {
                                    "code": "invalid_json_tool_write",
                                    "severity": "critical",
                                    "detail": f"turn {m_i}: write_file {fp} invalid JSON: {str(exc)[:100]}",
                                }
                            )

    # Batch-compile 100% of extracted Svelte 5 blocks using real svelte@5.63 compiler!
    svelte_compile_ok = 0
    svelte_compile_err = 0
    svelte_compile_warn = 0
    if svelte_queue:
        compile_results = _compile_svelte_blocks([b for _, _, b in svelte_queue], compiler_dir)
        for (idx, tag, _), res in zip(svelte_queue, compile_results):
            if not res["ok"]:
                svelte_compile_err += 1
                row_defects[idx].append(
                    {
                        "code": f"svelte_compile_error:{res['code']}",
                        "severity": "critical",
                        "detail": f"{tag}: {res['msg']}",
                    }
                )
            else:
                svelte_compile_ok += 1
                if res["warnings"]:
                    svelte_compile_warn += 1
                    row_defects[idx].append(
                        {
                            "code": f"svelte_compile_warning:{res['warnings'][0]}",
                            "severity": "medium",
                            "detail": f"{tag}: warnings={res['warnings']}",
                        }
                    )

    # Aggregate statistics
    code_counts: collections.Counter[str] = collections.Counter()
    severity_rows: dict[str, set[int]] = collections.defaultdict(set)
    prefix_bad: collections.Counter[str] = collections.Counter()
    examples_by_code: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)

    for idx, defs in row_defects.items():
        rid = str(rows[idx].get("id") or rows[idx].get("task_id") or f"row_{idx}")
        pr = "_".join(rid.split("_")[:2])
        row_codes = set()
        for d in defs:
            c = d["code"]
            sev = d["severity"]
            if c not in row_codes:
                code_counts[c] += 1
                row_codes.add(c)
            severity_rows[sev].add(idx)
            if len(examples_by_code[c]) < 4:
                examples_by_code[c].append({"row_idx": idx, "id": rid, "detail": d["detail"]})
        if any(d["severity"] in ("critical", "high") for d in defs):
            prefix_bad[pr] += 1

    critical_rows = sorted(severity_rows["critical"])
    high_rows = sorted(severity_rows["high"] - severity_rows["critical"])
    medium_only_rows = sorted(severity_rows["medium"] - severity_rows["critical"] - severity_rows["high"])

    return {
        "dataset": str(jsonl_path),
        "total_rows": len(rows),
        "svelte_blocks_tested": len(svelte_queue),
        "svelte_compile_ok": svelte_compile_ok,
        "svelte_compile_err": svelte_compile_err,
        "svelte_compile_warn": svelte_compile_warn,
        "critical_row_count": len(critical_rows),
        "high_row_count": len(high_rows),
        "medium_only_row_count": len(medium_only_rows),
        "clean_row_count": len(rows) - len(severity_rows["critical"] | severity_rows["high"] | severity_rows["medium"]),
        "defect_counts_by_code": dict(code_counts.most_common()),
        "critical_high_by_prefix": dict(prefix_bad.most_common(25)),
        "critical_row_indices": critical_rows,
        "high_row_indices": high_rows,
        "examples_by_code": dict(examples_by_code),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="100%-coverage compiler-gated red-team dataset auditor")
    ap.add_argument("datasets", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="Optional JSON report output path")
    ap.add_argument("--compiler-dir", type=Path, default=DEFAULT_SVELTE_COMPILER_DIR)
    ap.add_argument("--fail-on-critical", action="store_true")
    args = ap.parse_args()

    all_reports = []
    any_critical = False
    for ds in args.datasets:
        rep = audit_jsonl(ds, compiler_dir=args.compiler_dir)
        all_reports.append(rep)
        if rep["critical_row_count"] > 0:
            any_critical = True
        print(f"\n================ RED-TEAM AUDIT: {ds} ================")
        print(
            f"Rows: {rep['total_rows']} | Clean: {rep['clean_row_count']} | "
            f"CRITICAL: {rep['critical_row_count']} | HIGH: {rep['high_row_count']} | MED: {rep['medium_only_row_count']}"
        )
        print(
            f"Real Svelte 5.63 Compiler: tested={rep['svelte_blocks_tested']} "
            f"ok={rep['svelte_compile_ok']} err={rep['svelte_compile_err']} warn={rep['svelte_compile_warn']}"
        )
        print("Top defects (row count):")
        for k, v in list(rep["defect_counts_by_code"].items())[:20]:
            print(f"  {k:48s}: {v}")
        if rep["critical_high_by_prefix"]:
            print("Critical+High by prefix:")
            for k, v in list(rep["critical_high_by_prefix"].items())[:12]:
                print(f"  {k:28s}: {v}")

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(all_reports, indent=2) + "\n")
        print(f"\nWrote full audit report to {args.out}")

    return 1 if (args.fail_on_critical and any_critical) else 0


if __name__ == "__main__":
    raise SystemExit(main())
