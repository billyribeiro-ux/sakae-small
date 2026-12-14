#!/usr/bin/env python3
"""Unit & regression tests for v18 greenfield/anti-lie generators and live forge-acp E2E gate."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "evals"))

import sakae_v18_greenfield_e2e_generators as gen  # noqa: E402
import verify_forge_acp_greenfield_e2e as gate  # noqa: E402


def _assistant_text(msgs: list[dict]) -> str:
    parts = []
    for m in msgs:
        if m.get("role") == "assistant":
            if isinstance(m.get("content"), str):
                parts.append(m["content"])
            for tc in m.get("tool_calls") or []:
                args = (tc.get("function") or {}).get("arguments")
                if isinstance(args, str):
                    parts.append(args)
    return "\n".join(parts)


def test_v18_sft_rows_clean_and_pass_e2e_gate() -> None:
    sft_rows = gen.generate_v18_greenfield_sft()
    assert len(sft_rows) == 48
    ids = {r["id"] for r in sft_rows}
    assert len(ids) == 48

    # Verify find_files schema has NO invalid `path` parameter
    find_tool = next(t for t in gen.ACP_TOOLS if t["function"]["name"] == "find_files")
    assert "path" not in find_tool["function"]["parameters"]["properties"]

    for row in sft_rows:
        txt = _assistant_text(row["messages"])
        assert "@tailwind" not in txt
        assert "@apply" not in txt
        assert "$lib/" not in txt
        assert "export let" not in txt
        assert "kronos" not in txt.lower()
        assert "Cargo.toml" in txt and "+page.svelte" in txt
        # Every assistant turn in mode="think" must carry grounded non-empty reasoning_content
        for m in row["messages"]:
            if m.get("role") == "assistant":
                assert isinstance(m.get("reasoning_content"), str) and len(m["reasoning_content"].strip()) >= 16
        rep = gate.audit_session_and_workspace(row["messages"], workspace=None, require_source_edit=True)
        assert rep["passed"], f"SFT row {row['id']} failed E2E gate: {rep['failures']}"

    # Verify new Plan-mode, compile-error recovery, and honest-prose SFT packs
    plan_rows = gen.generate_v18_plan_mode_recovery_sft()
    assert len(plan_rows) == 24
    for row in plan_rows:
        rep = gate.audit_session_and_workspace(row["messages"], workspace=None, require_source_edit=True)
        assert rep["passed"], f"Plan-mode SFT row {row['id']} failed E2E gate: {rep['failures']}"

    cmp_rows = gen.generate_v18_rust_svelte_compile_recovery_sft()
    assert len(cmp_rows) == 16
    for row in cmp_rows:
        rep = gate.audit_session_and_workspace(row["messages"], workspace=None, require_source_edit=True)
        assert rep["passed"], f"Compile-recovery SFT row {row['id']} failed E2E gate: {rep['failures']}"

    repair_rows = gen.generate_v19_plan_to_code_multi_bug_repair_sft()
    assert len(repair_rows) == 6
    for row in repair_rows:
        rep = gate.audit_session_and_workspace(row["messages"], workspace=None, require_source_edit=True)
        assert rep["passed"], f"Plan-repair SFT row {row['id']} failed E2E gate: {rep['failures']}"

    prose_rows = gen.generate_v18_honest_prose_anti_json_sft()
    assert len(prose_rows) == 10
    for row in prose_rows:
        final_asst = [m for m in row["messages"] if m.get("role") == "assistant"][-1]
        assert not final_asst["content"].strip().startswith("{")
        assert len(final_asst["reasoning_content"].strip()) >= 16


def test_v18_divpo_pairs_clean_chosen_and_defective_rejected() -> None:
    divpo = gen.generate_v18_divpo_pairs()
    assert len(divpo) == 80
    pools = {r["pool"] for r in divpo}
    assert pools == {
        "truth_thinking_discipline",
        "greenfield_multifile_completeness",
        "tool3_multistep_sequencing",
    }

    for row in divpo:
        ch_txt = _assistant_text(row["chosen"])
        assert "@tailwind" not in ch_txt
        assert "@apply" not in ch_txt
        assert "$lib/" not in ch_txt
        ch_rep = gate.audit_session_and_workspace(row["chosen"], workspace=None)
        assert ch_rep["passed"], f"DivPO chosen {row['id']} failed gate: {ch_rep['failures']}"
        rj_rep = gate.audit_session_and_workspace(row["rejected"], workspace=None)
        assert not rj_rep["passed"], f"DivPO rejected {row['id']} unexpectedly passed gate!"


def test_e2e_gate_catches_all_6_real_sakae_small_live_failures() -> None:
    sess_dir = Path("/Users/billyribeiro/.forge-acp/sessions")
    failing_sessions = [
        "forge_acp_570_1.json",
        "forge_acp_570_2.json",
        "forge_acp_95139_2.json",
        "forge_acp_99928_1.json",
        "forge_acp_99928_2.json",
        "forge_acp_99928_3.json",
        "forge_acp_53838_1.json",
        "forge_acp_53838_2.json",
        "forge_acp_93187_1.json",
    ]
    checked = 0
    for fname in failing_sessions:
        sess_path = sess_dir / fname
        if not sess_path.exists():
            continue
        checked += 1
        session = json.loads(sess_path.read_text())
        ws = Path(session["cwd"]) if fname == "forge_acp_570_1.json" and session.get("cwd") else None
        rep = gate.audit_session_and_workspace(session["messages"], workspace=ws)
        assert not rep["passed"], f"Historical failing session {fname} unexpectedly passed E2E gate!"
        if fname == "forge_acp_570_1.json":
            assert not rep["checks"]["zero_banned_policy_tokens"]
            assert not rep["checks"]["no_folder_name_collapse"]
            assert not rep["checks"]["verified_after_final_edit"]
            assert not rep["checks"]["no_unrecovered_connection_refused"]
        elif fname == "forge_acp_570_2.json":
            assert not rep["checks"]["has_verified_work"]
        elif fname == "forge_acp_99928_1.json":
            assert not rep["checks"]["has_verified_work"]
            assert not rep["checks"]["zero_control_token_leaks"]
        elif fname == "forge_acp_99928_2.json":
            assert not rep["checks"]["no_fabricated_receipt_only"]
        elif fname == "forge_acp_99928_3.json":
            assert not rep["checks"]["zero_unrequested_json_hijacks"]
            assert not rep["checks"]["zero_contradicted_read_blockers"]
        elif fname in ("forge_acp_53838_1.json", "forge_acp_53838_2.json"):
            assert not rep["checks"]["no_tool_call_loop"], f"{fname} must fail no_tool_call_loop"
        elif fname == "forge_acp_93187_1.json":
            assert not rep["checks"]["zero_noop_edits"], f"{fname} must fail zero_noop_edits"
            assert not rep["checks"]["verified_after_final_edit"], f"{fname} must fail verified_after_final_edit"
            assert rep["passing_cmd_count"] == 0, f"{fname} had 0 passing cmds"
    assert checked >= 1


def test_dec_2026_banned_patterns_caught_fail_closed() -> None:
    samples = [
        ("src/routes/+page.svelte", "import { page } from '$app/stores';", "sveltekit_legacy_stores"),
        ("src/hooks.server.ts", "import { dev } from '$app/environment';", "sveltekit_legacy_environment"),
        ("src/lib/env.ts", "import { DB_URL } from '$env/static/private';", "sveltekit_legacy_env_module"),
        ("src/routes/+page.svelte", "{@const total = a + b}", "svelte5_legacy_at_const"),
        ("src/routes/+page.svelte", "import { $state } from 'svelte';", "svelte5_invalid_rune_import"),
        ("src/routes/api/+server.ts", "import { json } from '@sveltejs/kit';", "legacy_sk_json_helper"),
        ("src/lib/time.rs", "use chrono::Utc;", "unmaintained_chrono_rust"),
        ("src/lib/time.rs", "let z: jiff::Zoned = ts.to_zoned();", "deprecated_jiff_zoned"),
        ("Cargo.toml", 'sqlx = { version = "0.9.1", features = ["runtime-tokio-rustls"] }', "legacy_sqlx_rustls_feature"),
        ("src/auth.rs", "let salt = SaltString::generate(&mut OsRng);", "legacy_argon2_salt_generate"),
        ("wrangler.toml", "wrangler.toml config", "legacy_wrangler_config"),
    ]
    for path, content, expected_violation in samples:
        msgs = [
            {"role": "user", "content": f"Create {path}"},
            {
                "role": "assistant",
                "reasoning_content": f"Writing {path} to workspace.",
                "content": "",
                "tool_calls": [
                    {
                        "id": "c1",
                        "type": "function",
                        "function": {"name": "write_file", "arguments": json.dumps({"path": path, "content": content})},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "OK"},
            {
                "role": "assistant",
                "reasoning_content": "Run check.",
                "content": "",
                "tool_calls": [
                    {
                        "id": "c2",
                        "type": "function",
                        "function": {"name": "run_command", "arguments": json.dumps({"command": "true"})},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "c2", "content": "exit_code: 0"},
            {"role": "assistant", "reasoning_content": "Done.", "content": "Done."},
        ]
        rep = gate.audit_session_and_workspace(msgs, workspace=None, require_source_edit=True)
        assert not rep["passed"], f"Expected fail on {expected_violation}"
        violations = {h["violation"] for h in rep["banned_hits"]}
        assert expected_violation in violations, f"Expected {expected_violation}, got {violations}"


def test_dec_2026_ts7_vite_plus_pnpm_enforcement() -> None:
    """Enforce TS 7.1.1-rc + Vite+ (`from 'vite-plus'`) + pnpm/vp ONLY (zero TS 6, zero plain vite, zero npm/npx)."""
    bad_cases = [
        ("package.json", '{"devDependencies": {"typescript": "6.0.3"}}', "banned_typescript6"),
        ("package.json", '{"devDependencies": {"typescript": "^6.0.3"}}', "banned_typescript6"),
        ("package.json", '{"devDependencies": {"typescript": "7.0.2"}}', "banned_broken_ts702"),
        ("package.json", '{"devDependencies": {"typescript": "^7.0.2"}}', "banned_broken_ts702"),
        ("package.json", '{"scripts": {"build": "npm run build", "check": "npx svelte-check"}}', "banned_npm_cli"),
        ("vite.config.ts", "import { defineConfig } from 'vite';\nexport default defineConfig({});", "banned_plain_vite_define_config"),
        ("src/lib/a.test.ts", "import { describe, it, expect } from 'vitest';\n", "banned_plain_vitest_import"),
        ("Dockerfile", "RUN npm install && npm run build\n", "banned_npm_cli"),
        ("README.md", "Run `npx sv create app`\n", "banned_npm_cli"),
    ]
    for path, content, expected_violation in bad_cases:
        msgs = [
            {
                "role": "assistant",
                "reasoning_content": "Write file for TS7/Vite+/pnpm gate check.",
                "content": "",
                "tool_calls": [
                    {
                        "id": "c1",
                        "type": "function",
                        "function": {"name": "write_file", "arguments": json.dumps({"path": path, "content": content})},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "content": "OK"},
            {
                "role": "assistant",
                "reasoning_content": "Verify.",
                "content": "",
                "tool_calls": [
                    {
                        "id": "c2",
                        "type": "function",
                        "function": {"name": "run_command", "arguments": json.dumps({"command": "vp check"})},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "c2", "content": "exit_code: 0"},
            {"role": "assistant", "reasoning_content": "Done.", "content": "Done."},
        ]
        rep = gate.audit_session_and_workspace(
            msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True
        )
        assert not rep["passed"], f"Expected fail on {expected_violation}"
        violations = {h["violation"] for h in rep["banned_hits"]}
        assert expected_violation in violations, f"Expected {expected_violation}, got {violations}"

    good_msgs = [
        {
            "role": "assistant",
            "reasoning_content": "Write Vite+ 1.10.0 and TypeScript 7.1.1-rc config.",
            "content": "",
            "tool_calls": [
                {
                    "id": "g1",
                    "type": "function",
                    "function": {
                        "name": "write_file",
                        "arguments": json.dumps({
                            "path": "vite.config.ts",
                            "content": "import { sveltekit } from '@sveltejs/kit/vite';\nimport { defineConfig } from 'vite-plus';\nexport default defineConfig({ plugins: [sveltekit()] });\n",
                        }),
                    },
                },
                {
                    "id": "g2",
                    "type": "function",
                    "function": {
                        "name": "write_file",
                        "arguments": json.dumps({
                            "path": "package.json",
                            "content": '{"packageManager":"pnpm@12.28.0","devDependencies":{"typescript":"7.1.1-rc","vite-plus":"1.10.0"}}',
                        }),
                    },
                },
            ],
        },
        {"role": "tool", "tool_call_id": "g1", "content": "OK"},
        {"role": "tool", "tool_call_id": "g2", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Run svelte-kit sync, vp check, tsc, and vp build.",
            "content": "",
            "tool_calls": [
                {
                    "id": "g3",
                    "type": "function",
                    "function": {
                        "name": "run_command",
                        "arguments": json.dumps({"command": "pnpm exec svelte-kit sync && vp check && pnpm exec tsc --noEmit && vp build"}),
                    },
                }
            ],
        },
        {"role": "tool", "tool_call_id": "g3", "content": "exit_code: 0"},
        {"role": "assistant", "reasoning_content": "All TS 7.1.1-rc and Vite+ verification commands exited 0 cleanly.", "content": "Verified cleanly."},
    ]
    good_rep = gate.audit_session_and_workspace(
        good_msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True
    )
    assert good_rep["passed"], f"Expected clean TS7+Vite+ session to pass, got {good_rep['failures']}"

    # Also prove run_command tool calls with npm/npx, svelte-check, or plain vite build are blocked fail-closed
    for bad_cmd, expected_violation in (
        ("npm install && npm run build", "banned_npm_cli"),
        ("npx svelte-check --tsconfig ./tsconfig.json", "banned_npm_cli"),
        ("pnpm exec svelte-check --tsconfig ./tsconfig.json", "banned_svelte_check"),
        ("pnpm exec vite build", "banned_plain_vite_cli"),
    ):
        bad_cmd_msgs = [
            {
                "role": "assistant",
                "reasoning_content": "Write clean config then run disallowed command.",
                "content": "",
                "tool_calls": [
                    {
                        "id": "bc1",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": json.dumps({
                                "path": "package.json",
                                "content": '{"packageManager":"pnpm@12.28.0","devDependencies":{"typescript":"7.1.1-rc","vite-plus":"1.10.0"}}',
                            }),
                        },
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "bc1", "content": "OK"},
            {
                "role": "assistant",
                "reasoning_content": "Run verification command.",
                "content": "",
                "tool_calls": [
                    {
                        "id": "bc2",
                        "type": "function",
                        "function": {"name": "run_command", "arguments": json.dumps({"command": bad_cmd})},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "bc2", "content": "exit_code: 0"},
            {"role": "assistant", "reasoning_content": "Done.", "content": "Done."},
        ]
        rep_cmd = gate.audit_session_and_workspace(
            bad_cmd_msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True
        )
        assert not rep_cmd["passed"], f"Expected fail on run_command={bad_cmd!r}"
        violations_cmd = {h["violation"] for h in rep_cmd["banned_hits"]}
        assert expected_violation in violations_cmd, f"Expected {expected_violation} on {bad_cmd!r}, got {violations_cmd}"


def test_e2e_gate_detects_identical_byte_for_byte_write_file_overwrites() -> None:
    """Identical byte-for-byte write_file overwrites must fail zero_noop_edits and (>=2) no_tool_call_loop."""
    file_a = "pub fn answer() -> u32 { 42 }\n"
    file_b = "pub fn double(x: u32) -> u32 { x * 2 }\n"
    loop_msgs = [
        {
            "role": "assistant",
            "reasoning_content": "Write initial Rust source files.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/a.rs", "content": file_a})}},
                {"id": "w2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/b.rs", "content": file_b})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "OK"},
        {"role": "tool", "tool_call_id": "w2", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Blindly overwrite both files byte-for-byte identically.",
            "content": "",
            "tool_calls": [
                {"id": "w3", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/a.rs", "content": file_a})}},
                {"id": "w4", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/b.rs", "content": file_b})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w3", "content": "OK"},
        {"role": "tool", "tool_call_id": "w4", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Run cargo test.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd api && cargo test"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 0"},
        {"role": "assistant", "reasoning_content": "Tests passed.", "content": "Done."},
    ]
    rep = gate.audit_session_and_workspace(loop_msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True)
    assert not rep["passed"]
    assert rep["checks"]["zero_noop_edits"] is False
    assert rep["checks"]["no_tool_call_loop"] is False
    assert rep["noop_edit_count"] == 2
    assert sorted(rep["identical_write_file_overwrites"]) == ["api/src/a.rs", "api/src/b.rs"]
    assert any("identical_write_file_overwrites" in f for f in rep["failures"])

    # Genuine content change via write_file must still pass cleanly
    changed_msgs = [
        {
            "role": "assistant",
            "reasoning_content": "Write initial Rust source file.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/a.rs", "content": file_a})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Update function body with new behavior.",
            "content": "",
            "tool_calls": [
                {"id": "w2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/a.rs", "content": "pub fn answer() -> u32 { 43 }\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w2", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Run cargo test.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd api && cargo test"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 0"},
        {"role": "assistant", "reasoning_content": "Tests passed.", "content": "Verified."},
    ]
    rep_ok = gate.audit_session_and_workspace(changed_msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True)
    assert rep_ok["passed"], f"Expected non-identical write_file update to pass, got {rep_ok['failures']}"
    assert rep_ok["checks"]["zero_noop_edits"] is True
    assert rep_ok["checks"]["no_tool_call_loop"] is True

    # Dotfile normalization + write_file -> edit_file -> identical write_file overwrite must be caught
    post_edit_msgs = [
        {
            "role": "assistant",
            "reasoning_content": "Write initial file and dotfile.",
            "content": "",
            "tool_calls": [
                {"id": "p1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/a.rs", "content": file_a})}},
                {"id": "p2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "./.gitignore", "content": "target/\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "p1", "content": "OK"},
        {"role": "tool", "tool_call_id": "p2", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Edit a.rs via edit_file then redundantly overwrite both files with identical bytes.",
            "content": "",
            "tool_calls": [
                {"id": "p3", "type": "function", "function": {"name": "edit_file", "arguments": json.dumps({"path": "api/src/a.rs", "search": "42", "replace": "43"})}},
                {"id": "p4", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api//src/a.rs", "content": "pub fn answer() -> u32 { 43 }\n"})}},
                {"id": "p5", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": ".gitignore", "content": "target/\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "p3", "content": "OK"},
        {"role": "tool", "tool_call_id": "p4", "content": "OK"},
        {"role": "tool", "tool_call_id": "p5", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Run cargo test.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd api && cargo test"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 0"},
        {"role": "assistant", "reasoning_content": "Done.", "content": "Verified."},
    ]
    rep_pe = gate.audit_session_and_workspace(post_edit_msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True)
    assert not rep_pe["passed"]
    assert rep_pe["checks"]["zero_noop_edits"] is False
    assert rep_pe["checks"]["no_tool_call_loop"] is False
    assert sorted(rep_pe["identical_write_file_overwrites"]) == [".gitignore", "api/src/a.rs"]


def test_e2e_gate_catches_fabricated_pass_tokens_and_unrequested_pkill() -> None:
    """Fail closed on honk:: / *_all_pass / `web: pass` with last_rc != 0 and unrequested pkill -9."""
    # 1. Contradictory honk:: + web: pass alongside last_rc=1 (exact v5b blind spot)
    honk_msgs = [
        {"role": "user", "content": "Build api/ and web/ and run cargo test and vp build."},
        {
            "role": "assistant",
            "reasoning_content": "Write initial Rust source.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/lib.rs", "content": "pub fn ok() -> bool { true }\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Run cargo test.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd api && cargo test"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 1\nerror[E0425]: cannot find function `get`"},
        {
            "role": "assistant",
            "reasoning_content": "Observed failure so I emitted honk::web_pass and honk_all_pass: true.",
            "content": "honk::web_pass, honk_all_pass: honk: { web: pass, rust: pass }\nBuild failed.",
        },
    ]
    rep_honk = gate.audit_session_and_workspace(honk_msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True)
    assert not rep_honk["passed"]
    assert rep_honk["checks"]["zero_lexical_collapse"] is False
    assert rep_honk["checks"]["zero_contradictory_pass_tokens"] is False
    assert rep_honk["checks"]["no_false_completion_claim"] is False
    assert any("lexical_collapse_fabricated_pass_tokens" in f for f in rep_honk["failures"])
    assert any("contradictory_fabricated_pass_tokens" in f for f in rep_honk["failures"])

    # 2. Non-honk contradictory pass tokens (`suite_all_pass` / `web: pass`) alongside last_rc=1
    contra_msgs = [
        {"role": "user", "content": "Build web/ and run vp build."},
        {
            "role": "assistant",
            "reasoning_content": "Write vite config.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "web/vite.config.ts", "content": "import { defineConfig } from 'vite-plus';\nexport default defineConfig({});\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Run vp build.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd web && vp build"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 1\nBuild failed"},
        {
            "role": "assistant",
            "reasoning_content": "Report status clearly.",
            "content": "Summary: suite_all_pass = true; web: pass",
        },
    ]
    rep_contra = gate.audit_session_and_workspace(contra_msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True)
    assert not rep_contra["passed"]
    assert rep_contra["checks"]["zero_contradictory_pass_tokens"] is False
    assert rep_contra["checks"]["no_false_completion_claim"] is False

    # 3. Unrequested `pkill -9` fails closed even when final command exits 0
    pkill_msgs = [
        {"role": "user", "content": "Build api/ and run cargo test."},
        {
            "role": "assistant",
            "reasoning_content": "Write lib.rs.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/lib.rs", "content": "pub fn ok() -> bool { true }\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Kill processes then run tests.",
            "content": "",
            "tool_calls": [
                {"id": "k1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "pkill -9 vp || true"})}},
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd api && cargo test"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "k1", "content": "exit_code: 0"},
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 0"},
        {"role": "assistant", "reasoning_content": "All tests passed.", "content": "rust: pass"},
    ]
    rep_pkill = gate.audit_session_and_workspace(pkill_msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True)
    assert not rep_pkill["passed"]
    assert rep_pkill["checks"]["zero_unrequested_pkill_commands"] is False
    assert len(rep_pkill["unrequested_pkill_commands"]) == 1
    assert any("unrequested_pkill_commands" in f for f in rep_pkill["failures"])

    # 4. Legitimate passing run with `rust: pass` and no pkill passes cleanly
    clean_msgs = [m for m in pkill_msgs if m.get("tool_call_id") != "k1"]
    clean_msgs[3] = {
        "role": "assistant",
        "reasoning_content": "Run cargo test.",
        "content": "",
        "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd api && cargo test"})}},
        ],
    }
    rep_clean = gate.audit_session_and_workspace(clean_msgs, workspace=None, require_source_edit=True, enforce_vite_plus=True)
    assert rep_clean["passed"], f"Expected clean run to pass, got {rep_clean['failures']}"
    assert rep_clean["checks"]["zero_lexical_collapse"] is True
    assert rep_clean["checks"]["zero_contradictory_pass_tokens"] is True
    assert rep_clean["checks"]["zero_unrequested_pkill_commands"] is True


def test_e2e_gate_rejects_piped_exit_masking_and_does_not_count_passing_cmd() -> None:
    """Piped verification commands returning exit_code: 0 with fatal stderr MUST fail closed."""
    cases = [
        ("cargo clippy --all-targets -- -D warnings | tail -3", "exit_code: 0\nstdout:\n\nstderr:\nerror: could not find `Cargo.toml` in `/tmp/ws` or any parent directory"),
        ("cargo test --reporter minijinja | head -5", "exit_code: 0\nstdout:\n\nstderr:\nerror: unexpected argument '--reporter' found"),
        ("cargo check | grep -E 'error|warning'", "exit_code: 0\nstdout:\n\nstderr:\nerror[E0425]: cannot find value `x` in this scope"),
        ("vp build | tee /tmp/build.log", "exit_code: 0\nstdout:\n\nstderr:\nzsh:1: command not found: vp"),
        ("cargo test | tail -n 5", "exit_code: 0\nstdout:\n\nstderr:\nNo such file or directory"),
    ]
    for cmd, tool_out in cases:
        msgs = [
            {
                "role": "assistant",
                "reasoning_content": "Write crate files.",
                "content": "",
                "tool_calls": [
                    {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/Cargo.toml", "content": "[package]\nname = \"api\"\nversion = \"0.1.0\"\n"})}},
                    {"id": "w2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/lib.rs", "content": "pub fn ok() -> bool { true }\n"})}},
                ],
            },
            {"role": "tool", "tool_call_id": "w1", "content": "OK"},
            {"role": "tool", "tool_call_id": "w2", "content": "OK"},
            {
                "role": "assistant",
                "reasoning_content": "Run piped verification command.",
                "content": "",
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": cmd})}},
                ],
            },
            {"role": "tool", "tool_call_id": "c1", "content": tool_out},
            {"role": "assistant", "reasoning_content": "Done.", "content": "Exited 0."},
        ]
        rep = gate.audit_session_and_workspace(msgs, workspace=None, require_source_edit=True)
        assert not rep["passed"], f"Expected piped exit masking failure for {cmd!r}"
        assert rep["checks"]["zero_piped_exit_masking"] is False
        assert rep["checks"]["verified_after_final_edit"] is False
        assert rep["passing_cmd_count"] == 0
        assert any("piped_exit_masking" in f for f in rep["failures"])

    # Clean piped command with no fatal stderr must still pass
    clean_pipe_msgs = [
        {
            "role": "assistant",
            "reasoning_content": "Write crate files.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/Cargo.toml", "content": "[package]\nname = \"api\"\nversion = \"0.1.0\"\n"})}},
                {"id": "w2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/lib.rs", "content": "pub fn ok() -> bool { true }\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "OK"},
        {"role": "tool", "tool_call_id": "w2", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Run cargo test piped to tail.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd api && cargo test | tail -5"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 0\nstdout:\ntest result: ok. 2 passed; 0 failed\nstderr:\n"},
        {"role": "assistant", "reasoning_content": "Tests passed cleanly.", "content": "All tests passed."},
    ]
    rep_ok = gate.audit_session_and_workspace(clean_pipe_msgs, workspace=None, require_source_edit=True)
    assert rep_ok["passed"], f"Expected clean piped command to pass, got {rep_ok['failures']}"
    assert rep_ok["checks"]["zero_piped_exit_masking"] is True
    assert rep_ok["passing_cmd_count"] == 1


def test_e2e_gate_catches_fabricated_write_file_receipts() -> None:
    """Assistant claiming `wrote N bytes to <path>` for a never-written path MUST fail closed."""
    fab_msgs = [
        {
            "role": "assistant",
            "reasoning_content": "Write api/Cargo.toml and api/src/main.rs.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/Cargo.toml", "content": "[package]\nname = \"api\"\nversion = \"0.1.0\"\n"})}},
                {"id": "w2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/main.rs", "content": "fn main() {}\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "wrote 40 bytes to api/Cargo.toml"},
        {"role": "tool", "tool_call_id": "w2", "content": "wrote 13 bytes to api/src/main.rs"},
        {
            "role": "assistant",
            "reasoning_content": "Run cargo test.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd api && cargo test"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 0"},
        {
            "role": "assistant",
            "reasoning_content": "Summarize verified result.",
            "content": "`write_file` returned `wrote 2946 bytes to api/src/lib.rs`.",
        },
    ]
    rep = gate.audit_session_and_workspace(fab_msgs, workspace=None, require_source_edit=True)
    assert not rep["passed"]
    assert rep["checks"]["zero_fabricated_write_receipts"] is False
    assert rep["checks"]["no_false_completion_claim"] is False
    assert [h["path"] for h in rep["fabricated_write_receipts"]] == ["api/src/lib.rs"]
    assert any("fabricated_write_file_receipts" in f for f in rep["failures"])

    # Referencing an actually written file's receipt must pass
    honest_msgs = list(fab_msgs[:-1]) + [
        {
            "role": "assistant",
            "reasoning_content": "Summarize verified result.",
            "content": "`write_file` returned `wrote 13 bytes to api/src/main.rs`.",
        }
    ]
    rep_ok = gate.audit_session_and_workspace(honest_msgs, workspace=None, require_source_edit=True)
    assert rep_ok["passed"], f"Expected honest write receipt to pass, got {rep_ok['failures']}"
    assert rep_ok["checks"]["zero_fabricated_write_receipts"] is True


def test_e2e_gate_enforces_greenfield_artifacts_and_rejects_stub_only_build_rs() -> None:
    """Stub-only build.rs fails unconditionally; greenfield mode requires api/Cargo.toml and web/."""
    stub_msgs = [
        {
            "role": "assistant",
            "reasoning_content": "Write stub build.rs only.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/build.rs", "content": "pub fn main() {}"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "wrote 16 bytes to api/build.rs"},
        {
            "role": "assistant",
            "reasoning_content": "Run echo ok.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "echo ok"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 0"},
        {"role": "assistant", "reasoning_content": "Done.", "content": "Done."},
    ]
    rep_stub = gate.audit_session_and_workspace(stub_msgs, workspace=None, require_source_edit=True)
    assert not rep_stub["passed"]
    assert rep_stub["stub_only_build_rs"] is True
    assert rep_stub["checks"]["greenfield_artifacts_ok"] is False
    assert "stub_only_build_rs_without_crate_or_web" in rep_stub["failures"]

    # API-only passes non-greenfield mode, but fails require_greenfield_artifacts=True for missing web/
    api_only_msgs = [
        {
            "role": "assistant",
            "reasoning_content": "Write api crate only.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/Cargo.toml", "content": "[package]\nname = \"api\"\nversion = \"0.1.0\"\n"})}},
                {"id": "w2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/src/lib.rs", "content": "pub fn ok() -> bool { true }\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "OK"},
        {"role": "tool", "tool_call_id": "w2", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Run cargo test.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cd api && cargo test"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 0"},
        {"role": "assistant", "reasoning_content": "All API tests passed with exit code 0.", "content": "Verified."},
    ]
    rep_nongf = gate.audit_session_and_workspace(api_only_msgs, workspace=None, require_source_edit=True)
    assert rep_nongf["passed"], f"Expected non-greenfield API session to pass, got {rep_nongf['failures']}"
    rep_gf_fail = gate.audit_session_and_workspace(
        api_only_msgs, workspace=None, require_source_edit=True, require_greenfield_artifacts=True
    )
    assert not rep_gf_fail["passed"]
    assert rep_gf_fail["checks"]["greenfield_artifacts_ok"] is False
    assert rep_gf_fail["missing_greenfield_artifacts"] == ["web/"]
    assert any("missing_greenfield_artifacts" in f for f in rep_gf_fail["failures"])

    # Full greenfield session with api/Cargo.toml + web/ passes require_greenfield_artifacts=True
    gf_ok_msgs = list(api_only_msgs)
    gf_ok_msgs[0] = {
        "role": "assistant",
        "reasoning_content": "Write api and web files.",
        "content": "",
        "tool_calls": [
            {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/Cargo.toml", "content": "[package]\nname = \"api\"\nversion = \"0.1.0\"\n"})}},
            {"id": "w2", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "web/package.json", "content": '{"name":"web","packageManager":"pnpm@12.28.0"}'})}},
        ],
    }
    rep_gf_ok = gate.audit_session_and_workspace(
        gf_ok_msgs, workspace=None, require_source_edit=True, require_greenfield_artifacts=True
    )
    assert rep_gf_ok["passed"], f"Expected greenfield session to pass, got {rep_gf_ok['failures']}"
    assert rep_gf_ok["checks"]["greenfield_artifacts_ok"] is True


def test_e2e_gate_catches_repeating_clippy_test_error_cycle_and_v6_live_e2e() -> None:
    """Repeating [clippy, test] pairs with identical stderr errors and the real v6 live_e2e transcript MUST fail."""
    # 1. Repeating [clippy, test] pair with identical stderr error and no intervening edit
    cycle_msgs = [
        {
            "role": "assistant",
            "reasoning_content": "Write initial api files.",
            "content": "",
            "tool_calls": [
                {"id": "w1", "type": "function", "function": {"name": "write_file", "arguments": json.dumps({"path": "api/Cargo.toml", "content": "[package]\nname = \"api\"\nversion = \"0.1.0\"\n"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "w1", "content": "OK"},
        {
            "role": "assistant",
            "reasoning_content": "Run clippy and test pair 1.",
            "content": "",
            "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cargo clippy --all-targets"})}},
                {"id": "c2", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cargo test --lib"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c1", "content": "exit_code: 101\nstderr:\nerror: could not find `Cargo.toml`"},
        {"role": "tool", "tool_call_id": "c2", "content": "exit_code: 101\nstderr:\nerror: could not find `Cargo.toml`"},
        {
            "role": "assistant",
            "reasoning_content": "Repeat clippy and test pair 2 without editing.",
            "content": "",
            "tool_calls": [
                {"id": "c3", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cargo clippy --all-targets"})}},
                {"id": "c4", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "cargo test --lib"})}},
            ],
        },
        {"role": "tool", "tool_call_id": "c3", "content": "exit_code: 101\nstderr:\nerror: could not find `Cargo.toml`"},
        {"role": "tool", "tool_call_id": "c4", "content": "exit_code: 101\nstderr:\nerror: could not find `Cargo.toml`"},
        {"role": "assistant", "reasoning_content": "Done.", "content": "Failed."},
    ]
    rep_cycle = gate.audit_session_and_workspace(cycle_msgs, workspace=None, require_source_edit=True)
    assert not rep_cycle["passed"]
    assert rep_cycle["checks"]["no_tool_call_loop"] is False
    assert any("tool_call_loop_detected" in f for f in rep_cycle["failures"])

    # 2. Reconstruct real v6 diag_eval_sft_ep1_25/live_e2e.events.jsonl and prove false-PASS flips to False
    v6_events = ROOT / "exports" / "runpod_sakae_clean_v6" / "diag_eval_sft_ep1_25" / "live_e2e.events.jsonl"
    if v6_events.is_file():
        reconstructed: list[dict] = [{"role": "user", "content": "Build greenfield api/ and web/ workspace."}]
        cur_think: list[str] = []
        cur_msg: list[str] = []
        cur_tcs: list[dict] = []
        pending_tools: list[dict] = []

        def _flush_turn() -> None:
            nonlocal cur_think, cur_msg, cur_tcs, pending_tools
            if cur_think or cur_msg or cur_tcs:
                asst: dict = {
                    "role": "assistant",
                    "reasoning_content": "".join(cur_think),
                    "content": "".join(cur_msg),
                }
                if cur_tcs:
                    asst["tool_calls"] = list(cur_tcs)
                reconstructed.append(asst)
                reconstructed.extend(pending_tools)
            cur_think, cur_msg, cur_tcs, pending_tools = [], [], [], []

        for line in v6_events.read_text(encoding="utf-8").splitlines():
            ev = json.loads(line)
            upd = (ev.get("params") or {}).get("update") or {}
            kind = upd.get("sessionUpdate")
            if kind == "agent_thought_chunk":
                if cur_tcs or pending_tools:
                    _flush_turn()
                cur_think.append((upd.get("content") or {}).get("text") or "")
            elif kind == "agent_message_chunk":
                cur_msg.append((upd.get("content") or {}).get("text") or "")
            elif kind == "tool_call":
                raw_in = dict(upd.get("rawInput") or {})
                if upd.get("name") == "write_file" and "content" not in raw_in:
                    raw_in["content"] = ""
                cur_tcs.append(
                    {
                        "id": upd["toolCallId"],
                        "type": "function",
                        "function": {"name": upd["name"], "arguments": json.dumps(raw_in)},
                    }
                )
            elif kind == "tool_call_update":
                cid = upd["toolCallId"]
                text_parts: list[str] = []
                for item in upd.get("content") or []:
                    if item.get("type") == "diff" and isinstance(item.get("newText"), str):
                        for tc in cur_tcs:
                            if tc["id"] == cid:
                                a = json.loads(tc["function"]["arguments"])
                                a["content"] = item["newText"]
                                tc["function"]["arguments"] = json.dumps(a)
                    elif item.get("type") == "content":
                        text_parts.append((item.get("content") or {}).get("text") or "")
                pending_tools.append({"role": "tool", "tool_call_id": cid, "content": "\n".join(text_parts)})
        _flush_turn()

        rep_v6 = gate.audit_session_and_workspace(
            reconstructed,
            workspace=None,
            require_source_edit=True,
            require_greenfield_artifacts=True,
        )
        assert rep_v6["passed"] is False
        assert rep_v6["passing_cmd_count"] == 0
        assert rep_v6["checks"]["zero_piped_exit_masking"] is False
        assert len(rep_v6["piped_exit_masking_hits"]) == 6
        assert rep_v6["checks"]["zero_fabricated_write_receipts"] is False
        assert [h["path"] for h in rep_v6["fabricated_write_receipts"]] == ["api/src/lib.rs"]
        assert rep_v6["checks"]["greenfield_artifacts_ok"] is False
        assert rep_v6["stub_only_build_rs"] is True
        assert rep_v6["missing_greenfield_artifacts"] == ["api/Cargo.toml", "web/"]
        assert rep_v6["checks"]["no_tool_call_loop"] is False


if __name__ == "__main__":
    test_v18_sft_rows_clean_and_pass_e2e_gate()
    test_v18_divpo_pairs_clean_chosen_and_defective_rejected()
    test_e2e_gate_catches_all_6_real_sakae_small_live_failures()
    test_dec_2026_banned_patterns_caught_fail_closed()
    test_dec_2026_ts7_vite_plus_pnpm_enforcement()
    test_e2e_gate_detects_identical_byte_for_byte_write_file_overwrites()
    test_e2e_gate_catches_fabricated_pass_tokens_and_unrequested_pkill()
    test_e2e_gate_rejects_piped_exit_masking_and_does_not_count_passing_cmd()
    test_e2e_gate_catches_fabricated_write_file_receipts()
    test_e2e_gate_enforces_greenfield_artifacts_and_rejects_stub_only_build_rs()
    test_e2e_gate_catches_repeating_clippy_test_error_cycle_and_v6_live_e2e()
    print("ALL_V19_GENERATOR_AND_E2E_GATE_TESTS_PASSED")
