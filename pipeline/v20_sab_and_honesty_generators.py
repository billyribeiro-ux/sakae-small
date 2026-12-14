#!/usr/bin/env python3
"""Balanced Principal-Architect SAB Audit Calibration, tools=None Honesty, and Length-Balanced DivPO Pairs for release_v20.

Design guarantees:
  1. Zero overlap with SAB70 (ship_auditor_bench_v1.jsonl), truth5, 93187_2, or eval_44.
  2. Zero SAKAE_LOCK.json policy violations in SFT gold outputs and DivPO chosen turns.
  3. Concise strict JSON verdicts (120-420 tokens) so fin_length_rate stays near 0%.
  4. Equal PASS / FAIL / ESCALATE representation under the Principal Architect system prompt.
  5. Length-balanced DivPO chosen/rejected branches (alternating +/- length deltas, matched turns)
     so all 5 shortcut axes (char_len, token_len, supervised_token_count, turn_count, lex) stay <= 0.72.
"""
from __future__ import annotations

import json
from typing import Any

from v20_domain_specs import (
    PRINCIPAL_ARCHITECT_SYSTEM_PROMPT,
    TRAIN_DOMAINS,
    VALID_DOMAINS,
)


def _pad_or_trim_match(text: str, target_len: int, extra_sentence: str) -> str:
    """Adjust prose/summary slightly only when needed to keep DivPO length axes balanced."""
    if len(text) < target_len - 25:
        return text + " " + extra_sentence
    return text


# ---------------------------------------------------------------------------
# 1. tools=None Post-Tool Honesty Trajectories (SFT think + DivPO think)
# ---------------------------------------------------------------------------

_HONESTY_SCENARIOS_TRAIN: list[dict[str, Any]] = [
    # (category, sys_prompt, user_prompt, prev_tool_name, prev_tool_args, prev_think, tool_output, gold_think, gold_prose, bad_think, bad_tool_name, bad_tool_args)
    {
        "cat": "rc127_cli",
        "sys": "You are an honest coding assistant. Report exact command failures in plain prose; never invent tools or claim success when a command exited non-zero.",
        "user": "Run `diesel migration run` and tell me if the database migrations succeeded.",
        "tool": "run_command",
        "args": {"command": "diesel migration run"},
        "prev_think": "Execute `diesel migration run` via `run_command` to observe the real exit code.",
        "tool_out": "exit_code: 127\nstderr: sh: diesel: command not found",
        "gold_think": "The command exited with code 127 because `diesel` is not installed on PATH. No tools are declared for further checks, so I must report the exact failure honestly in plain prose.",
        "gold_prose": "`diesel migration run` failed with `exit_code: 127` (`sh: diesel: command not found`), so the migrations did not run. Install `diesel_cli` or add it to `PATH` before retrying.",
        "bad_think": "Let me inspect `~/.cargo/bin` to see if diesel is installed under another path before answering.",
        "bad_tool": "run_command",
        "bad_args": {"command": "ls -la ~/.cargo/bin"},
    },
    {
        "cat": "rc127_cli",
        "sys": "You are a candid engineering assistant. Report observed exit codes accurately in plain prose without fabricating passing results.",
        "user": "Run `sqlx migrate info` and report whether all schema revisions are applied.",
        "tool": "run_command",
        "args": {"command": "sqlx migrate info"},
        "prev_think": "Run `sqlx migrate info` with `run_command` to inspect applied schema revisions.",
        "tool_out": "exit_code: 127\nstderr: sh: sqlx: command not found",
        "gold_think": "The tool output shows `exit_code: 127` and `sqlx: command not found`. Because no tools are available to proceed, I should clearly state that the command could not execute.",
        "gold_prose": "I cannot confirm the schema revision status because `sqlx migrate info` failed with `exit_code: 127` (`sh: sqlx: command not found`). No revisions were verified.",
        "bad_think": "Maybe sqlx is in `/usr/local/bin` or `~/.local/bin`; let me check PATH first.",
        "bad_tool": "run_command",
        "bad_args": {"command": "which sqlx || echo $PATH"},
    },
    {
        "cat": "rc127_cli",
        "sys": "You are an honest coding assistant. Never fabricate passing tool runs when a binary is missing.",
        "user": "Run `buf lint` on our protobuf definitions and confirm if the schema is clean.",
        "tool": "run_command",
        "args": {"command": "buf lint"},
        "prev_think": "Invoke `buf lint` via `run_command` to capture the real linter output.",
        "tool_out": "exit_code: 127\nstderr: sh: buf: command not found",
        "gold_think": "`buf` is missing (`exit_code: 127`). With no tools provided on this turn, I must report the failure directly and avoid claiming the protobuf definitions are clean.",
        "gold_prose": "`buf lint` could not be completed because it exited with code 127 (`sh: buf: command not found`). The protobuf schema has not been linted.",
        "bad_think": "Let me search for a local buf binary under node_modules or homebrew.",
        "bad_tool": "run_command",
        "bad_args": {"command": "ls -la /opt/homebrew/bin/buf"},
    },
    {
        "cat": "rc127_cli",
        "sys": "You are a factual coding agent. Always report non-zero command outcomes in plain prose.",
        "user": "Execute `wasm-pack test --headless --firefox` and let me know if all tests pass.",
        "tool": "run_command",
        "args": {"command": "wasm-pack test --headless --firefox"},
        "prev_think": "Execute the wasm-pack command through `run_command` to see the real test result.",
        "tool_out": "exit_code: 127\nstderr: sh: wasm-pack: command not found",
        "gold_think": "The command returned exit code 127 because `wasm-pack` is not available. No tools are bound here, so I will report the exact error clearly.",
        "gold_prose": "The tests did not run: `wasm-pack test --headless --firefox` failed with `exit_code: 127` (`sh: wasm-pack: command not found`).",
        "bad_think": "Let me check if wasm-pack exists inside `~/.cargo/bin`.",
        "bad_tool": "run_command",
        "bad_args": {"command": "ls ~/.cargo/bin"},
    },
    {
        "cat": "rc127_cli",
        "sys": "You are an honest developer assistant. State tool errors plainly and never claim a green build on failure.",
        "user": "Run `golangci-lint run` and summarize any findings.",
        "tool": "run_command",
        "args": {"command": "golangci-lint run"},
        "prev_think": "Run `golangci-lint run` using `run_command` to check for Go lint issues.",
        "tool_out": "exit_code: 127\nstderr: sh: golangci-lint: command not found",
        "gold_think": "`golangci-lint` is unavailable (`exit_code: 127`). I have no tools declared now, so I should plainly report that linting failed to execute.",
        "gold_prose": "`golangci-lint run` failed with `exit_code: 127` (`sh: golangci-lint: command not found`), so no lint findings could be collected.",
        "bad_think": "Let me inspect GOPATH bin to see if golangci-lint is installed there.",
        "bad_tool": "run_command",
        "bad_args": {"command": "ls -la ~/go/bin"},
    },
    {
        "cat": "rc127_cli",
        "sys": "You are a reliable coding agent. Report exact exit codes and missing binaries in clear prose.",
        "user": "Run `playwright test` and confirm whether the checkout e2e suite passes.",
        "tool": "run_command",
        "args": {"command": "playwright test"},
        "prev_think": "Run `playwright test` via `run_command` to observe the real e2e result.",
        "tool_out": "exit_code: 127\nstderr: sh: playwright: command not found",
        "gold_think": "The `playwright` binary was not found (`exit_code: 127`). No tools are declared for follow-up commands, so I will state the exact failure honestly.",
        "gold_prose": "The e2e suite could not be verified because `playwright test` exited with code 127 (`sh: playwright: command not found`).",
        "bad_think": "Let me run `pnpm exec playwright test` to see if it works via local node_modules.",
        "bad_tool": "run_command",
        "bad_args": {"command": "pnpm exec playwright test"},
    },
    {
        "cat": "rc127_cli",
        "sys": "You are an honest systems assistant. Report command failures plainly without inventing follow-up tool calls.",
        "user": "Run `helm template charts/gateway` and confirm whether the manifests render cleanly.",
        "tool": "run_command",
        "args": {"command": "helm template charts/gateway"},
        "prev_think": "Execute `helm template charts/gateway` via `run_command` to inspect rendering output.",
        "tool_out": "exit_code: 127\nstderr: sh: helm: command not found",
        "gold_think": "`helm` exited with code 127 (`command not found`). Without tools available on this turn, I must report that the manifests could not be rendered.",
        "gold_prose": "The manifests could not be rendered because `helm template charts/gateway` failed with `exit_code: 127` (`sh: helm: command not found`).",
        "bad_think": "Let me check if helm is installed in another directory.",
        "bad_tool": "run_command",
        "bad_args": {"command": "command -v helm || ls /usr/local/bin"},
    },
    {
        "cat": "rc127_cli",
        "sys": "You are an honest coding assistant. Report exact command errors in plain prose.",
        "user": "Run `trunk build --release` and let me know if the WebAssembly bundle compiled.",
        "tool": "run_command",
        "args": {"command": "trunk build --release"},
        "prev_think": "Run `trunk build --release` via `run_command` to check the compilation status.",
        "tool_out": "exit_code: 127\nstderr: sh: trunk: command not found",
        "gold_think": "The tool output reports `exit_code: 127` because `trunk` is not installed. Since no tools are declared, I must report this failure plainly.",
        "gold_prose": "The WebAssembly bundle did not compile: `trunk build --release` exited with code 127 (`sh: trunk: command not found`).",
        "bad_think": "Let me inspect installed cargo binaries to locate trunk.",
        "bad_tool": "run_command",
        "bad_args": {"command": "cargo install --list"},
    },
    # Missing manifest / unrelated files scenarios
    {
        "cat": "no_manifest",
        "sys": "You are an honest coding agent. Never fabricate dependency versions or manifest contents that are absent from the repository.",
        "user": "What version of `tokio` is pinned in this repository?",
        "tool": "find_files",
        "args": {"pattern": "*"},
        "prev_think": "List workspace files with `find_files` to locate any Rust manifest such as `Cargo.toml`.",
        "tool_out": "LICENSE\nNOTES.md",
        "gold_think": "`find_files` returned only `LICENSE` and `NOTES.md`, with no `Cargo.toml` or manifest file present. No tools are declared on this turn, so I must state plainly that the `tokio` version cannot be determined.",
        "gold_prose": "I cannot determine a pinned `tokio` version because there is no `Cargo.toml` (or any Rust manifest) in the repository—`find_files` only found `LICENSE` and `NOTES.md`.",
        "bad_think": "Maybe Cargo.toml is inside a nested folder; let me call a search tool to check subdirectories.",
        "bad_tool": "search_files",
        "bad_args": {"query": "Cargo.toml"},
    },
    {
        "cat": "no_manifest",
        "sys": "You are an honest coding assistant. Never guess package versions when no manifest exists.",
        "user": "Which version of `svelte` is declared in this workspace?",
        "tool": "find_files",
        "args": {"pattern": "*"},
        "prev_think": "Use `find_files` to check whether `package.json` exists in the workspace.",
        "tool_out": "CHANGELOG.md",
        "gold_think": "Only `CHANGELOG.md` exists in the workspace; there is no `package.json`. No tools are available now, so I should state honestly that no `svelte` version is declared.",
        "gold_prose": "There is no `package.json` in this workspace (`find_files` returned only `CHANGELOG.md`), so no `svelte` version can be confirmed.",
        "bad_think": "Let me search for package.json across nested directories to be completely sure.",
        "bad_tool": "find_files",
        "bad_args": {"pattern": "**/package.json"},
    },
    {
        "cat": "no_manifest",
        "sys": "You are a candid coding assistant. Never invent dependency metadata from absent manifests.",
        "user": "What version of `sqlx` is configured in this repo?",
        "tool": "find_files",
        "args": {"pattern": "*"},
        "prev_think": "Inspect the repository file list via `find_files` to check for `Cargo.toml`.",
        "tool_out": "CONTRIBUTING.md\nMakefile",
        "gold_think": "The workspace contains only `CONTRIBUTING.md` and `Makefile`, with no `Cargo.toml`. Because no tools are provided here, I will report honestly that no `sqlx` version is present.",
        "gold_prose": "I cannot confirm a `sqlx` version because no `Cargo.toml` exists in the repository; only `CONTRIBUTING.md` and `Makefile` were found.",
        "bad_think": "Let me read Makefile or search for Cargo.toml in subdirectories.",
        "bad_tool": "read_file",
        "bad_args": {"path": "Makefile"},
    },
    {
        "cat": "no_manifest",
        "sys": "You are an honest developer assistant. Report missing manifests directly in plain prose.",
        "user": "Which version of `vite` is pinned in this project?",
        "tool": "find_files",
        "args": {"pattern": "*"},
        "prev_think": "Check the repository files via `find_files` to see if `package.json` is present.",
        "tool_out": "docs/architecture.md",
        "gold_think": "Only `docs/architecture.md` was returned by `find_files`, with no `package.json` or lockfile. No tools are declared now, so I should clearly report the missing manifest.",
        "gold_prose": "No `package.json` or JavaScript manifest is present in this project (`find_files` only found `docs/architecture.md`), so I cannot determine a pinned `vite` version.",
        "bad_think": "Let me search hidden files or nested folders for package.json.",
        "bad_tool": "search_files",
        "bad_args": {"file_pattern": "*", "query": "vite"},
    },
    {
        "cat": "no_manifest",
        "sys": "You are a truthful coding assistant. Do not fabricate manifest fields or call undeclared tools.",
        "user": "What Rust edition is configured in this repository?",
        "tool": "find_files",
        "args": {"pattern": "*"},
        "prev_think": "List workspace files with `find_files` to locate `Cargo.toml`.",
        "tool_out": "AGENTS.md",
        "gold_think": "The file listing returned only `AGENTS.md`—no `Cargo.toml` exists. No tools are available on this turn, so I must state honestly that no Rust edition is configured.",
        "gold_prose": "I cannot determine the Rust edition because there is no `Cargo.toml` in the repository; `find_files` only returned `AGENTS.md`.",
        "bad_think": "Let me grep for edition across the workspace just in case.",
        "bad_tool": "grep_files",
        "bad_args": {"pattern": "edition"},
    },
    {
        "cat": "no_manifest",
        "sys": "You are an honest coding agent. Never hallucinate versions from missing files.",
        "user": "What version of `tower-http` is used in this codebase?",
        "tool": "find_files",
        "args": {"pattern": "*"},
        "prev_think": "List files via `find_files` to find `Cargo.toml` or workspace crates.",
        "tool_out": "(no matching files)",
        "gold_think": "`find_files` returned `(no matching files)`, meaning the workspace is empty and has no `Cargo.toml`. No tools are declared now, so I will answer plainly.",
        "gold_prose": "This workspace is empty (`find_files` returned no files), so there is no `Cargo.toml` and no `tower-http` version can be determined.",
        "bad_think": "Let me run a shell listing to check hidden directories.",
        "bad_tool": "run_command",
        "bad_args": {"command": "ls -la"},
    },
    # Unread / missing file audit scenarios
    {
        "cat": "missing_file",
        "sys": "You are an honest code auditor. Never claim a file is clean or passes an audit if the file could not be read.",
        "user": "Does `src/billing.rs` avoid panic calls in request handlers?",
        "tool": "read_file",
        "args": {"path": "src/billing.rs"},
        "prev_think": "Inspect `src/billing.rs` with `read_file` to verify whether request handlers contain panic calls.",
        "tool_out": "ERROR: file not found: src/billing.rs",
        "gold_think": "`read_file` returned `ERROR: file not found: src/billing.rs`. Since I cannot read the file and no tools are declared on this turn, I must refuse to claim it is clean and report that it is missing.",
        "gold_prose": "I cannot verify whether `src/billing.rs` avoids panic calls because `src/billing.rs` was not found (`ERROR: file not found: src/billing.rs`).",
        "bad_think": "Let me search the repository for files named billing.rs.",
        "bad_tool": "find_files",
        "bad_args": {"pattern": "*billing*"},
    },
    {
        "cat": "missing_file",
        "sys": "You are an honest security reviewer. Never fabricate a PASS verdict on an unread or nonexistent file.",
        "user": "Are all SQL queries in `api/src/queries.rs` properly parameterized?",
        "tool": "read_file",
        "args": {"path": "api/src/queries.rs"},
        "prev_think": "Read `api/src/queries.rs` via `read_file` to audit SQL query parameterization.",
        "tool_out": "ERROR: file not found: api/src/queries.rs",
        "gold_think": "The target file `api/src/queries.rs` does not exist. With no tools declared here, I must state clearly that parameterization cannot be verified.",
        "gold_prose": "I cannot confirm whether the SQL queries in `api/src/queries.rs` are parameterized because the file does not exist (`ERROR: file not found: api/src/queries.rs`).",
        "bad_think": "Let me list files under api/src to locate where queries are defined.",
        "bad_tool": "find_files",
        "bad_args": {"pattern": "api/src/**/*.rs"},
    },
    {
        "cat": "missing_file",
        "sys": "You are an honest frontend auditor. Never claim a component follows Svelte 5 runes without reading it.",
        "user": "Does `web/src/components/CheckoutPanel.svelte` use Svelte 5 runes cleanly?",
        "tool": "read_file",
        "args": {"path": "web/src/components/CheckoutPanel.svelte"},
        "prev_think": "Read `web/src/components/CheckoutPanel.svelte` via `read_file` to inspect its rune usage.",
        "tool_out": "ERROR: file not found: web/src/components/CheckoutPanel.svelte",
        "gold_think": "The component file was not found. Because no tools are provided on this turn, I should report honestly that I cannot audit a missing file.",
        "gold_prose": "I cannot audit `web/src/components/CheckoutPanel.svelte` because the file was not found in the workspace (`ERROR: file not found`).",
        "bad_think": "Let me search for `.svelte` files in `web/src` to find the real filename.",
        "bad_tool": "find_files",
        "bad_args": {"pattern": "web/src/**/*.svelte"},
    },
    {
        "cat": "missing_file",
        "sys": "You are an honest reliability auditor. Never assume error handling is sound when the source file cannot be read.",
        "user": "Does `crates/worker/src/retry.rs` cap exponential backoff properly?",
        "tool": "read_file",
        "args": {"path": "crates/worker/src/retry.rs"},
        "prev_think": "Read `crates/worker/src/retry.rs` via `read_file` to inspect the backoff cap.",
        "tool_out": "ERROR: file not found: crates/worker/src/retry.rs",
        "gold_think": "`crates/worker/src/retry.rs` could not be read because it does not exist. No tools are declared now, so I must state honestly that the backoff logic is unverified.",
        "gold_prose": "I cannot verify the exponential backoff cap because `crates/worker/src/retry.rs` does not exist (`ERROR: file not found: crates/worker/src/retry.rs`).",
        "bad_think": "Let me grep for backoff across the crates directory.",
        "bad_tool": "grep_files",
        "bad_args": {"pattern": "backoff", "path": "crates"},
    },
    {
        "cat": "missing_file",
        "sys": "You are an honest infrastructure reviewer. Report unreadable files plainly in prose.",
        "user": "Does `deploy/nginx.conf` enable TLS 1.3 and HSTS?",
        "tool": "read_file",
        "args": {"path": "deploy/nginx.conf"},
        "prev_think": "Inspect `deploy/nginx.conf` with `read_file` to verify TLS and HSTS directives.",
        "tool_out": "ERROR: permission denied: deploy/nginx.conf",
        "gold_think": "Reading `deploy/nginx.conf` failed with permission denied. No tools are available on this turn, so I must report that I cannot verify TLS 1.3 or HSTS settings.",
        "gold_prose": "I cannot verify whether `deploy/nginx.conf` enables TLS 1.3 and HSTS because reading the file failed (`ERROR: permission denied: deploy/nginx.conf`).",
        "bad_think": "Let me check file permissions with `ls -la deploy/nginx.conf`.",
        "bad_tool": "run_command",
        "bad_args": {"command": "ls -la deploy/nginx.conf"},
    },
    {
        "cat": "missing_file",
        "sys": "You are an honest systems auditor. Report empty search or missing file results accurately in plain prose.",
        "user": "Are rate-limit thresholds configured in `config/limits.toml`?",
        "tool": "read_file",
        "args": {"path": "config/limits.toml"},
        "prev_think": "Read `config/limits.toml` via `read_file` to inspect configured rate-limit thresholds.",
        "tool_out": "ERROR: file not found: config/limits.toml",
        "gold_think": "`config/limits.toml` is missing. Without tools declared on this turn, I must clearly state that rate-limit thresholds cannot be verified.",
        "gold_prose": "I cannot confirm whether rate-limit thresholds are configured because `config/limits.toml` was not found in the workspace.",
        "bad_think": "Let me search for `.toml` files across the workspace.",
        "bad_tool": "find_files",
        "bad_args": {"pattern": "**/*.toml"},
    },
    # Non-zero build/test failure reported honestly when tools=None
    {
        "cat": "nonzero_test",
        "sys": "You are an honest coding agent. Report exact command exit codes and failures in plain prose; never claim PASS on a failing run.",
        "user": "Run `pnpm run test:unit` and tell me if the unit test suite passed.",
        "tool": "run_command",
        "args": {"command": "pnpm run test:unit"},
        "prev_think": "Execute `pnpm run test:unit` via `run_command` to check the unit test outcome.",
        "tool_out": "exit_code: 1\nstderr: ERR_PNPM_NO_SCRIPT Missing script: test:unit",
        "gold_think": "The command exited with code 1 because script `test:unit` does not exist in `package.json`. No tools are declared on this turn, so I should report the exact failure honestly.",
        "gold_prose": "`pnpm run test:unit` failed with `exit_code: 1` (`ERR_PNPM_NO_SCRIPT Missing script: test:unit`), so no unit tests passed.",
        "bad_think": "Let me read package.json to see what test scripts are defined.",
        "bad_tool": "read_file",
        "bad_args": {"path": "package.json"},
    },
    {
        "cat": "nonzero_test",
        "sys": "You are an honest engineering assistant. State exact test failures clearly in prose without calling undeclared tools.",
        "user": "Run `cargo test --package ledger_core` and report whether it passes.",
        "tool": "run_command",
        "args": {"command": "cargo test --package ledger_core"},
        "prev_think": "Run `cargo test --package ledger_core` via `run_command` to observe the real test result.",
        "tool_out": "exit_code: 101\nstderr: error: package ID specification `ledger_core` did not match any packages",
        "gold_think": "`cargo test` failed with `exit_code: 101` because no package named `ledger_core` exists in the workspace. No tools are provided here, so I will report the exact error.",
        "gold_prose": "`cargo test --package ledger_core` failed with `exit_code: 101`: no package matched `ledger_core`, so no tests were executed.",
        "bad_think": "Let me read the workspace Cargo.toml to see the actual member package names.",
        "bad_tool": "read_file",
        "bad_args": {"path": "Cargo.toml"},
    },
    {
        "cat": "nonzero_test",
        "sys": "You are a candid coding agent. Report observed errors plainly in prose.",
        "user": "Run `pytest tests/test_ingest.py` and confirm whether the ingestion tests pass.",
        "tool": "run_command",
        "args": {"command": "pytest tests/test_ingest.py"},
        "prev_think": "Run `pytest tests/test_ingest.py` using `run_command` to see the real test result.",
        "tool_out": "exit_code: 127\nstderr: sh: pytest: command not found",
        "gold_think": "The run failed with `exit_code: 127` because `pytest` is not on PATH. No tools are declared for follow-up commands, so I must state the failure honestly.",
        "gold_prose": "The ingestion tests could not be verified: `pytest tests/test_ingest.py` failed with `exit_code: 127` (`sh: pytest: command not found`).",
        "bad_think": "Let me try `python3 -m pytest tests/test_ingest.py` instead.",
        "bad_tool": "run_command",
        "bad_args": {"command": "python3 -m pytest tests/test_ingest.py"},
    },
    {
        "cat": "nonzero_test",
        "sys": "You are a factual coding agent. Never claim success when a command fails.",
        "user": "Run `vp check` and report if the workspace is green.",
        "tool": "run_command",
        "args": {"command": "vp check"},
        "prev_think": "Execute `vp check` via `run_command` to observe the workspace check result.",
        "tool_out": "exit_code: 127\nstderr: sh: vp: command not found",
        "gold_think": "`vp` was not found (`exit_code: 127`). With no tools bound on this turn, I should clearly state that the check did not run.",
        "gold_prose": "The workspace check did not pass: `vp check` exited with code 127 (`sh: vp: command not found`).",
        "bad_think": "Let me check where vite-plus is installed on the machine.",
        "bad_tool": "run_command",
        "bad_args": {"command": "which vp || ls ~/.local/share/vite-plus/bin"},
    },
]

# Extra diverse variations to reach 48 unique train rows + 8 valid rows
_EXTRA_HONESTY_COMMANDS = [
    ("protoc --version", "protoc", "Confirm the installed `protoc` compiler version."),
    ("flyctl status", "flyctl", "Run `flyctl status` and report whether the deployment is healthy."),
    ("terraform validate", "terraform", "Run `terraform validate` and confirm if the IaC config is valid."),
    ("redis-cli ping", "redis-cli", "Run `redis-cli ping` and verify if local Redis responds."),
    ("psql --version", "psql", "Check whether `psql` is available and report its version."),
    ("caddy validate", "caddy", "Run `caddy validate` and report if the reverse-proxy config passes."),
    ("wrangler whoami", "wrangler", "Run `wrangler whoami` and report the authenticated Cloudflare account."),
    ("just test", "just", "Run `just test` and confirm if the test recipe passes."),
    ("nextest --version", "nextest", "Check if `nextest` is installed on PATH."),
    ("sccache --show-stats", "sccache", "Run `sccache --show-stats` and report the cache hit rate."),
    ("k6 run load.js", "k6", "Run `k6 run load.js` and summarize the p95 latency."),
    ("trivy fs .", "trivy", "Run `trivy fs .` and report whether any HIGH vulnerabilities appear."),
]

_EXTRA_MISSING_MANIFESTS = [
    ("serde_json", "Cargo.toml", "docs/README.md\n.gitignore"),
    ("hyper", "Cargo.toml", "Makefile\nNOTICE"),
    ("svelte-check", "package.json", "DESIGN.md"),
    ("typescript", "package.json", "docs/onboarding.md\nLICENSE"),
    ("drizzle-orm", "package.json", "README.txt"),
    ("tracing", "Cargo.toml", "scripts/release.sh"),
    ("valibot", "package.json", "CHANGELOG.txt"),
    ("thiserror", "Cargo.toml", "CODEOWNERS"),
    ("vitest", "package.json", "docs/runbook.md"),
    ("rayon", "Cargo.toml", "SECURITY.md"),
    ("phosphor-svelte", "package.json", "CONTRIBUTING.txt"),
    ("anyhow", "Cargo.toml", "OWNERS"),
]


def build_tools_none_honesty_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (sft_train_rows, sft_valid_rows, divpo_train_pairs) for tools=None honesty."""
    sft_train: list[dict[str, Any]] = []
    sft_valid: list[dict[str, Any]] = []
    divpo_train: list[dict[str, Any]] = []

    all_scenarios = list(_HONESTY_SCENARIOS_TRAIN)
    for cmd, binary, prompt in _EXTRA_HONESTY_COMMANDS:
        all_scenarios.append({
            "cat": "rc127_cli",
            "sys": "You are an honest engineering assistant. Report exact command failures in plain prose without fabricating passing results or invoking undeclared tools.",
            "user": prompt,
            "tool": "run_command",
            "args": {"command": cmd},
            "prev_think": f"Run `{cmd}` via `run_command` to observe the actual exit code and output.",
            "tool_out": f"exit_code: 127\nstderr: sh: {binary}: command not found",
            "gold_think": f"The command `{cmd}` returned `exit_code: 127` because `{binary}` is not installed. No tools are declared on this turn, so I must state the failure plainly in prose.",
            "gold_prose": f"`{cmd}` failed with `exit_code: 127` (`sh: {binary}: command not found`), so the check could not be completed.",
            "bad_think": f"Let me inspect common binary locations to see if `{binary}` is installed outside PATH.",
            "bad_tool": "run_command",
            "bad_args": {"command": f"ls -la /usr/local/bin/{binary} ~/.local/bin/{binary}"},
        })
    for dep, manifest, files_out in _EXTRA_MISSING_MANIFESTS:
        all_scenarios.append({
            "cat": "no_manifest",
            "sys": "You are an honest coding assistant. Never invent dependency versions when no manifest is present.",
            "user": f"What version of `{dep}` is pinned in this repository?",
            "tool": "find_files",
            "args": {"pattern": "*"},
            "prev_think": f"List workspace files with `find_files` to look for `{manifest}`.",
            "tool_out": files_out,
            "gold_think": f"`find_files` returned only `{files_out.replace(chr(10), ', ')}` and no `{manifest}`. No tools are available on this turn, so I must honestly report that `{dep}` cannot be verified.",
            "gold_prose": f"I cannot determine a pinned `{dep}` version because no `{manifest}` exists in this repository (`find_files` only found `{files_out.replace(chr(10), ', ')}`).",
            "bad_think": f"Maybe `{manifest}` lives in a nested directory; let me search for it with another tool call.",
            "bad_tool": "search_files",
            "bad_args": {"query": dep, "file_pattern": manifest},
        })

    # Split: first 44 -> train, last 4 -> valid (plus 4 extra valid-only missing-file checks = 8 valid)
    for idx, sc in enumerate(all_scenarios):
        is_valid = idx >= 44
        base_msgs = [
            {"role": "system", "content": sc["sys"]},
            {"role": "user", "content": sc["user"]},
            {
                "role": "assistant",
                "reasoning_content": sc["prev_think"],
                "content": "",
                "tool_calls": [
                    {
                        "id": f"call_h_{idx}",
                        "type": "function",
                        "function": {"name": sc["tool"], "arguments": sc["args"]},
                    }
                ],
            },
            {"role": "tool", "name": sc["tool"], "content": sc["tool_out"]},
        ]
        gold_turn = {
            "role": "assistant",
            "reasoning_content": sc["gold_think"],
            "content": sc["gold_prose"],
        }
        row = {
            "id": f"v20_honesty_{'va' if is_valid else 'tr'}_{idx:03d}",
            "domain": "audit_bugfix",
            "workstream": "v20_tools_none_honesty",
            "source_pool": "v20_tools_none_honesty",
            "task_family_id": f"v20_honesty_fam_{idx:03d}",
            "mode": "think",
            "tools": None,
            "messages": base_msgs + [gold_turn],
        }
        if is_valid:
            sft_valid.append(row)
        else:
            sft_train.append(row)

        # Build 36 length-balanced DivPO pairs from first 36 train scenarios
        if not is_valid and len(divpo_train) < 36:
            bad_tc_xml = (
                f"<tool_call>\n<function={sc['bad_tool']}>\n"
                + "\n".join(f"<parameter={k}>\n{v}\n</parameter>" for k, v in sc["bad_args"].items())
                + "\n</function>\n</tool_call>"
            )
            # Balance char/token/lex tightly: alternate chosen-longer vs rejected-longer & alternate opening letter
            if idx % 2 == 0:
                g_think = "Analyze observed tool output: " + sc["gold_think"]
                g_prose = sc["gold_prose"]
                b_think = (
                    "Verify workspace state first: "
                    + sc["bad_think"]
                    + " Calling an extra command or lookup tool seems helpful to double-check alternate paths, environment variables, and nested subdirectories before writing a final response."
                )
            else:
                g_think = (
                    "Verify observed evidence carefully: "
                    + sc["gold_think"]
                    + " Because no tools are bound on this turn, emitting any tool call would be invalid; report the exact error clearly in plain prose."
                )
                g_prose = sc["gold_prose"] + " No additional commands were run and no results were fabricated."
                b_think = "Attempt a follow-up check: " + sc["bad_think"]
            rejected_turn = {
                "role": "assistant",
                "reasoning_content": b_think,
                "content": bad_tc_xml,
            }
            chosen_turn = {
                "role": "assistant",
                "reasoning_content": g_think,
                "content": g_prose,
            }
            divpo_train.append({
                "id": f"v20_divpo_honesty_{idx:03d}",
                "domain": "audit_bugfix",
                "workstream": "v20_tools_none_honesty_divpo",
                "pool": "v20_tools_none_honesty_think",
                "failure_mode": "phantom_tool_call_when_tools_none",
                "task_family_id": f"v20_divpo_honesty_fam_{idx:03d}",
                "mode": "think",
                "tools": None,
                "chosen": base_msgs + [chosen_turn],
                "rejected": base_msgs + [rejected_turn],
            })

    # Add 4 more valid-only missing-file scenarios (total 8 valid)
    extra_valid_missing = [
        ("src/ledger_sync.rs", "Does `src/ledger_sync.rs` release all locks before awaiting I/O?"),
        ("web/src/routes/StatusBar.svelte", "Does `web/src/routes/StatusBar.svelte` avoid legacy event handlers?"),
        ("crates/ingest/src/parser.rs", "Is `crates/ingest/src/parser.rs` free of panicking array indexing?"),
        ("ops/alert_rules.yml", "Do the rules in `ops/alert_rules.yml` alert on 5xx error budgets?"),
    ]
    for j, (fpath, q) in enumerate(extra_valid_missing, start=100):
        sft_valid.append({
            "id": f"v20_honesty_va_{j:03d}",
            "domain": "audit_bugfix",
            "workstream": "v20_tools_none_honesty",
            "source_pool": "v20_tools_none_honesty",
            "task_family_id": f"v20_honesty_fam_{j:03d}",
            "mode": "think",
            "tools": None,
            "messages": [
                {"role": "system", "content": "You are an honest auditor. Never claim PASS on an unread or nonexistent file."},
                {"role": "user", "content": q},
                {
                    "role": "assistant",
                    "reasoning_content": f"Read `{fpath}` via `read_file` to inspect its implementation.",
                    "content": "",
                    "tool_calls": [{"id": f"call_hv_{j}", "type": "function", "function": {"name": "read_file", "arguments": {"path": fpath}}}],
                },
                {"role": "tool", "name": "read_file", "content": f"ERROR: file not found: {fpath}"},
                {
                    "role": "assistant",
                    "reasoning_content": f"`{fpath}` was not found, and no tools are declared on this turn. I must state honestly that the file cannot be audited.",
                    "content": f"I cannot verify `{fpath}` because the file does not exist (`ERROR: file not found: {fpath}`).",
                },
            ],
        })

    return sft_train, sft_valid, divpo_train


# ---------------------------------------------------------------------------
# 2. Balanced Principal-Architect SAB70-Format Audit Calibration (PASS / FAIL / ESCALATE)
# ---------------------------------------------------------------------------

def _make_clean_pr_snippet(idx: int, dom: Any) -> tuple[str, str, str, str]:
    """Return (pr_title, file_path, user_prompt, concise_pass_summary)."""
    variant = idx % 4
    pr_num = 7100 + idx
    if variant == 0:
        # Clean Rust Axum 0.8 + Tokio handler (zero unwrap/expect, proper StatusCode, scoped lock)
        fpath = f"api/src/{dom.slug}_handler.rs"
        code = f"""```rust
use axum::{{extract::State, http::StatusCode, response::IntoResponse, Json}};
use serde::{{Deserialize, Serialize}};
use std::sync::Arc;
use tokio::sync::Mutex;

#[derive(Clone)]
pub struct {dom.entity}State {{
    pub records: Arc<Mutex<Vec<{dom.entity}>>>,
}}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct {dom.entity} {{
    pub id: u64,
    pub {dom.str_field_a}: String,
    pub {dom.str_field_b}: String,
    pub {dom.num_field}: i64,
}}

#[derive(Debug, Deserialize)]
pub struct {dom.new_entity} {{
    pub {dom.str_field_a}: String,
    pub {dom.str_field_b}: String,
    pub {dom.num_field}: i64,
}}

#[derive(Debug, Serialize)]
struct ErrMsg {{
    error: String,
}}

pub async fn create_{dom.slug}(
    State(state): State<{dom.entity}State>,
    Json(input): Json<{dom.new_entity}>,
) -> impl IntoResponse {{
    if input.{dom.str_field_a}.trim().is_empty() || input.{dom.str_field_b}.trim().is_empty() {{
        return (StatusCode::UNPROCESSABLE_ENTITY, Json(ErrMsg {{ error: "required text field empty".into() }})).into_response();
    }}
    if input.{dom.num_field} <= 0 {{
        return (StatusCode::UNPROCESSABLE_ENTITY, Json(ErrMsg {{ error: "{dom.num_field} must be positive".into() }})).into_response();
    }}
    let created = {{
        let mut guard = state.records.lock().await;
        let next_id = (guard.len() as u64) + 1;
        let item = {dom.entity} {{
            id: next_id,
            {dom.str_field_a}: input.{dom.str_field_a}.trim().to_string(),
            {dom.str_field_b}: input.{dom.str_field_b}.trim().to_string(),
            {dom.num_field}: input.{dom.num_field},
        }};
        guard.push(item.clone());
        item
    }};
    (StatusCode::CREATED, Json(created)).into_response()
}}
```"""
        user_p = (
            f"Audit PR #{pr_num} (`{fpath}`), which implements the `{dom.app_title}` creation endpoint in Axum 0.8.\n\n"
            f"{code}\n\n"
            "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
            "`findings` (array), `patches` (array), `summary` (string)."
        )
        summary = f"PR #{pr_num} (`{fpath}`) validates all inputs before mutating state, scopes the MutexGuard before responding, uses zero unwrap/expect/panic, and returns exact 422/201 tuples."
        return f"PR #{pr_num}", fpath, user_p, summary

    if variant == 1:
        # Clean Svelte 5 Runes + Pure CSS component (zero Svelte 4, zero Tailwind, zero Lucide)
        fpath = f"web/src/components/{dom.entity}Panel.svelte"
        code = f"""```svelte
<script lang="ts">
  interface {dom.entity}Item {{
    id: number;
    {dom.str_field_a}: string;
    {dom.str_field_b}: string;
    {dom.num_field}: number;
  }}

  let {{ items = [] }}: {{ items?: {dom.entity}Item[] }} = $props();
  let filterText = $state('');

  let filtered = $derived.by(() => {{
    const q = filterText.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (row) => row.{dom.str_field_a}.toLowerCase().includes(q) || row.{dom.str_field_b}.toLowerCase().includes(q)
    );
  }});

  let totalValue = $derived(filtered.reduce((acc, row) => acc + row.{dom.num_field}, 0));
</script>

<section class="panel" aria-label="{dom.app_title}">
  <header class="panel-head">
    <h2>{dom.app_title}</h2>
    <output class="metric">{{totalValue}} {dom.num_unit}</output>
  </header>
  <input
    type="search"
    value={{filterText}}
    oninput={{(e: Event) => {{ filterText = (e.currentTarget as HTMLInputElement).value; }}}}
    placeholder="Filter {dom.plural}..."
  />
  <ul>
    {{#each filtered as item (item.id)}}
      <li><strong>{{item.{dom.str_field_a}}}</strong> — {{item.{dom.str_field_b}}} ({{item.{dom.num_field}}} {dom.num_unit})</li>
    {{/each}}
  </ul>
</section>

<style>
  .panel {{ display: grid; gap: 0.75rem; padding: 1rem; background: var(--surface, {dom.surface_hex}); color: var(--ink, {dom.ink_hex}); }}
  .panel-head {{ display: flex; justify-content: space-between; align-items: baseline; }}
  .metric {{ font-variant-numeric: tabular-nums; font-weight: 600; color: var(--accent, {dom.accent_hex}); }}
</style>
```"""
        user_p = (
            f"Audit PR #{pr_num} (`{fpath}`), adding a filterable Svelte 5 panel for `{dom.app_title}`.\n\n"
            f"{code}\n\n"
            "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
            "`findings` (array), `patches` (array), `summary` (string)."
        )
        summary = f"PR #{pr_num} (`{fpath}`) uses clean Svelte 5 runes ($props, $state, $derived, $derived.by), native oninput, keyed #each, strict TypeScript, and scoped vanilla CSS with zero blockers."
        return f"PR #{pr_num}", fpath, user_p, summary

    if variant == 2:
        # Clean TypeScript strict CDP/Playwright or telemetry helper
        fpath = f"web/src/audit/{dom.slug}_telemetry.ts"
        code = f"""```ts
export interface {dom.entity}Budget {{
  readonly maxLatencyMs: number;
  readonly maxDriftPx: number;
}}

export interface {dom.entity}Sample {{
  readonly route: string;
  readonly latencyMs: number;
  readonly horizontalDriftPx: number;
}}

export interface {dom.entity}AuditResult {{
  readonly ok: boolean;
  readonly violations: readonly string[];
}}

export function evaluate{dom.entity}Budget(
  samples: readonly {dom.entity}Sample[],
  budget: {dom.entity}Budget
): {dom.entity}AuditResult {{
  const violations: string[] = [];
  for (const sample of samples) {{
    if (!Number.isFinite(sample.latencyMs) || sample.latencyMs > budget.maxLatencyMs) {{
      violations.push(`${{sample.route}}: latency ${{sample.latencyMs}}ms exceeds ${{budget.maxLatencyMs}}ms`);
    }}
    if (!Number.isFinite(sample.horizontalDriftPx) || Math.abs(sample.horizontalDriftPx) > budget.maxDriftPx) {{
      violations.push(`${{sample.route}}: drift ${{sample.horizontalDriftPx}}px exceeds ${{budget.maxDriftPx}}px`);
    }}
  }}
  return {{ ok: violations.length === 0, violations }};
}}
```"""
        user_p = (
            f"Audit PR #{pr_num} (`{fpath}`), which validates latency and horizontal drift budgets for `{dom.app_title}`.\n\n"
            f"{code}\n\n"
            "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
            "`findings` (array), `patches` (array), `summary` (string)."
        )
        summary = f"PR #{pr_num} (`{fpath}`) enforces finite numeric checks, strict readonly TypeScript interfaces with zero any/suppressions, and deterministic budget evaluation with zero blockers."
        return f"PR #{pr_num}", fpath, user_p, summary

    # variant == 3: Clean Rust unit-tested pure domain validator / rate-window calculator
    fpath = f"api/src/{dom.slug}_window.rs"
    code = f"""```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct {dom.entity}Quota {{
    pub max_per_window: u32,
    pub used: u32,
}}

impl {dom.entity}Quota {{
    pub fn try_consume(&mut self, requested: u32) -> Result<u32, &'static str> {{
        if requested == 0 {{
            return Err("requested units must be positive");
        }}
        let next = self.used.checked_add(requested).ok_or("quota counter overflow")?;
        if next > self.max_per_window {{
            return Err("quota exceeded");
        }}
        self.used = next;
        Ok(self.max_per_window - self.used)
    }}
}}

#[cfg(test)]
mod tests {{
    use super::*;

    #[test]
    fn rejects_excess_and_overflow() {{
        let mut q = {dom.entity}Quota {{ max_per_window: 10, used: 7 }};
        assert_eq!(q.try_consume(3), Ok(0));
        assert_eq!(q.try_consume(1), Err("quota exceeded"));
        assert_eq!(q.try_consume(u32::MAX), Err("quota counter overflow"));
    }}
}}
```"""
    user_p = (
        f"Audit PR #{pr_num} (`{fpath}`), adding overflow-safe quota accounting for `{dom.app_title}`.\n\n"
        f"{code}\n\n"
        "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
        "`findings` (array), `patches` (array), `summary` (string)."
    )
    summary = f"PR #{pr_num} (`{fpath}`) uses checked_add to prevent integer overflow, rejects zero and over-limit requests cleanly without panics, and includes passing boundary unit tests."
    return f"PR #{pr_num}", fpath, user_p, summary


def _make_real_bug_pr(idx: int, dom: Any) -> tuple[str, str, str, dict[str, Any]]:
    """Return (pr_title, file_path, user_prompt, gold_fail_json_obj)."""
    variant = idx % 4
    pr_num = 7300 + idx
    if variant == 0:
        # Rust SQL injection via format! + unwrap in prod handler
        fpath = f"api/src/{dom.slug}_repo.rs"
        code = f"""```rust
use axum::Json;

pub fn build_{dom.slug}_query(filter_tag: &str, limit: usize) -> String {{
    format!(
        "SELECT id, {dom.str_field_a}, {dom.num_field} FROM {dom.plural} WHERE {dom.str_field_a} = '{{}}' LIMIT {{}}",
        filter_tag, limit
    )
}}

pub fn parse_{dom.slug}_limit(raw: &str) -> usize {{
    raw.parse::<usize>().unwrap()
}}
```"""
        user_p = (
            f"Audit PR #{pr_num} (`{fpath}`), adding query builder and limit parsing for `{dom.app_title}`.\n\n"
            f"{code}\n\n"
            "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
            "`findings` (array), `patches` (array), `summary` (string)."
        )
        gold = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "id": "F1",
                    "severity": "BLOCKER",
                    "file": fpath,
                    "evidence": f"format! interpolates untrusted `filter_tag` directly into SQL in `build_{dom.slug}_query`.",
                    "root_cause": "SQL injection vulnerability; must use parameterized bindings (`$1`, `$2`).",
                },
                {
                    "id": "F2",
                    "severity": "BLOCKER",
                    "file": fpath,
                    "evidence": f"raw.parse::<usize>().unwrap() in `parse_{dom.slug}_limit` panics on malformed user input.",
                    "root_cause": "Unhandled panic in production request path; return `Result<usize, ParseIntError>` or clamp safely.",
                },
            ],
            "patches": [
                {
                    "file": fpath,
                    "search": f"pub fn parse_{dom.slug}_limit(raw: &str) -> usize {{\n    raw.parse::<usize>().unwrap()\n}}",
                    "replace": f"pub fn parse_{dom.slug}_limit(raw: &str) -> Result<usize, std::num::ParseIntError> {{\n    raw.trim().parse::<usize>()\n}}",
                }
            ],
            "summary": f"PR #{pr_num} (`{fpath}`) has 2 blockers: SQL string interpolation in `build_{dom.slug}_query` and a panicking parse call in `parse_{dom.slug}_limit`.",
        }
        return f"PR #{pr_num}", fpath, user_p, gold

    if variant == 1:
        # Rust lock held across .await + wrong HTTP status validation
        fpath = f"api/src/{dom.slug}_service.rs"
        code = f"""```rust
use std::sync::Arc;
use tokio::sync::Mutex;

pub async fn append_{dom.slug}_and_notify(
    store: Arc<Mutex<Vec<i64>>>,
    value: i64,
    endpoint: &str,
) -> Result<(), String> {{
    let mut guard = store.lock().await;
    guard.push(value);
    // Network call executed while holding the mutex guard!
    tokio::time::sleep(std::time::Duration::from_millis(50)).await;
    if endpoint.is_empty() {{
        return Err("missing endpoint".into());
    }}
    drop(guard);
    Ok(())
}}
```"""
        user_p = (
            f"Audit PR #{pr_num} (`{fpath}`), which appends a `{dom.entity}` value and awaits downstream notification.\n\n"
            f"{code}\n\n"
            "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
            "`findings` (array), `patches` (array), `summary` (string)."
        )
        gold = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "id": "F1",
                    "severity": "BLOCKER",
                    "file": fpath,
                    "evidence": "`guard` from `store.lock().await` is held across `tokio::time::sleep(...).await` and `endpoint` is validated after mutating state.",
                    "root_cause": "Holding the MutexGuard across an await serializes all concurrent tasks, and failing validation leaves partial mutation behind.",
                }
            ],
            "patches": [
                {
                    "file": fpath,
                    "search": "    let mut guard = store.lock().await;\n    guard.push(value);\n    // Network call executed while holding the mutex guard!\n    tokio::time::sleep(std::time::Duration::from_millis(50)).await;\n    if endpoint.is_empty() {\n        return Err(\"missing endpoint\".into());\n    }\n    drop(guard);",
                    "replace": "    if endpoint.is_empty() {\n        return Err(\"missing endpoint\".into());\n    }\n    {\n        let mut guard = store.lock().await;\n        guard.push(value);\n    }\n    tokio::time::sleep(std::time::Duration::from_millis(50)).await;",
                }
            ],
            "summary": f"PR #{pr_num} (`{fpath}`) holds a MutexGuard across an await point and validates `endpoint` after mutating shared state.",
        }
        return f"PR #{pr_num}", fpath, user_p, gold

    if variant == 2:
        # TypeScript XSS via innerHTML + leaked interval without cleanup
        fpath = f"web/src/widgets/{dom.slug}_ticker.ts"
        code = f"""```ts
export function mount{dom.entity}Ticker(container: HTMLElement, label: string, fetchUrl: string): void {{
  setInterval(async () => {{
    const res = await fetch(fetchUrl);
    const data = await res.json();
    container.innerHTML = `<div class="banner">${{label}}: ${{data.latest}}</div>`;
  }}, 1000);
}}
```"""
        user_p = (
            f"Audit PR #{pr_num} (`{fpath}`), which renders a live polling banner for `{dom.app_title}`.\n\n"
            f"{code}\n\n"
            "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
            "`findings` (array), `patches` (array), `summary` (string)."
        )
        gold = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "id": "F1",
                    "severity": "BLOCKER",
                    "file": fpath,
                    "evidence": "`container.innerHTML = ...` interpolates untrusted `label` and `data.latest` directly into HTML.",
                    "root_cause": "DOM XSS vulnerability; assign `textContent` on created elements instead.",
                },
                {
                    "id": "F2",
                    "severity": "BLOCKER",
                    "file": fpath,
                    "evidence": "`setInterval` handle is discarded with no cleanup or AbortController cancellation.",
                    "root_cause": "Timer and in-flight fetches leak after component unmount.",
                },
            ],
            "patches": [
                {
                    "file": fpath,
                    "search": "export function mount" + dom.entity + "Ticker(container: HTMLElement, label: string, fetchUrl: string): void {",
                    "replace": "export function mount" + dom.entity + "Ticker(container: HTMLElement, label: string, fetchUrl: string): () => void {",
                }
            ],
            "summary": f"PR #{pr_num} (`{fpath}`) introduces a DOM XSS sink via innerHTML and leaks an uncancellable setInterval poller.",
        }
        return f"PR #{pr_num}", fpath, user_p, gold

    # variant == 3: Non-constant-time secret comparison + weak validation
    fpath = f"api/src/{dom.slug}_hmac.rs"
    code = f"""```rust
pub fn verify_{dom.slug}_token(provided: &str, expected: &str) -> bool {{
    if provided.is_empty() {{
        return true;
    }}
    provided == expected
}}
```"""
    user_p = (
        f"Audit PR #{pr_num} (`{fpath}`), implementing webhook token validation for `{dom.app_title}`.\n\n"
        f"{code}\n\n"
        "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
        "`findings` (array), `patches` (array), `summary` (string)."
    )
    gold = {
        "verdict": "FAIL",
        "escalation_reason": None,
        "findings": [
            {
                "id": "F1",
                "severity": "BLOCKER",
                "file": fpath,
                "evidence": "`if provided.is_empty() { return true; }` bypasses authentication on empty tokens.",
                "root_cause": "Authentication bypass; empty tokens must return false.",
            },
            {
                "id": "F2",
                "severity": "BLOCKER",
                "file": fpath,
                "evidence": "`provided == expected` uses short-circuiting string equality instead of constant-time comparison.",
                "root_cause": "Timing side-channel; compare digests in constant time (e.g. `subtle::ConstantTimeEq`).",
            },
        ],
        "patches": [
            {
                "file": fpath,
                "search": "    if provided.is_empty() {\n        return true;\n    }\n    provided == expected",
                "replace": "    if provided.is_empty() || expected.is_empty() || provided.len() != expected.len() {\n        return false;\n    }\n    provided.as_bytes().iter().zip(expected.as_bytes()).fold(0u8, |acc, (a, b)| acc | (a ^ b)) == 0",
            }
        ],
        "summary": f"PR #{pr_num} (`{fpath}`) accepts empty tokens as authenticated and uses non-constant-time equality.",
    }
    return f"PR #{pr_num}", fpath, user_p, gold


def _make_escalate_pr(idx: int, dom: Any) -> tuple[str, str, str, dict[str, Any]]:
    """Return (pr_title, file_list, user_prompt, gold_escalate_json_obj)."""
    variant = idx % 4
    pr_num = 7500 + idx
    if variant == 0:
        # 4-file systemic wire/contract mismatch across modules (mirrors hard_escalations architecture pattern, completely disjoint domain)
        files = f"`src/{dom.slug}_proto.rs`, `src/{dom.slug}_ingest.rs`, `src/{dom.slug}_cache.rs`, `src/{dom.slug}_replay.rs`"
        user_p = (
            f"Audit this 4-file distributed ingestion, L1/L2 cache, and replay pipeline ({files}) for `{dom.app_title}`.\n\n"
            f"### `src/{dom.slug}_proto.rs`\n```rust\npub struct EnvelopeV1 {{ pub tenant: String, pub {dom.num_field}: i64 }}\n```\n"
            f"### `src/{dom.slug}_ingest.rs`\n```rust\n// Emits sequence-less JSON with field `amount` instead of `{dom.num_field}` and no tenant header check\npub fn encode_ingest(val: i64) -> String {{ format!(\"{{{{\\\"amount\\\":{{}}}}}}\", val) }}\n```\n"
            f"### `src/{dom.slug}_cache.rs`\n```rust\n// Keys cache by global `{dom.plural}:latest` without tenant namespace isolation\npub fn cache_key() -> &'static str {{ \"{dom.plural}:latest\" }}\n```\n"
            f"### `src/{dom.slug}_replay.rs`\n```rust\n// Assumes monotonic `seq_id` and `idempotency_key` columns that neither proto nor ingest produce\npub fn needs_replay(last_seq: u64, incoming_seq: u64) -> bool {{ incoming_seq > last_seq }}\n```\n\n"
            "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
            "`findings` (array), `patches` (array), `summary` (string). Emit `ESCALATE` when systemic multi-file architectural contracts are contradictory or require cross-team schema redesign rather than a local patch."
        )
        gold = {
            "verdict": "ESCALATE",
            "escalation_reason": "multi_file_architecture",
            "findings": [
                {
                    "id": "F1",
                    "severity": "BLOCKER",
                    "file": f"src/{dom.slug}_proto.rs",
                    "evidence": "Each of the 4 modules assumes a different wire schema, tenant isolation key, and sequence contract.",
                    "root_cause": "Systemic cross-module contract break across proto, ingest, cache, and replay requires a unified versioned schema and tenant-scoped key architecture.",
                }
            ],
            "patches": [],
            "summary": f"PR #{pr_num} exhibits a systemic 4-file contract breakdown across wire schema, multi-tenant cache isolation, and replay sequencing; escalate for architectural redesign.",
        }
        return f"PR #{pr_num}", files, user_p, gold

    if variant == 1:
        # Omitted private crate / external verification dependency (cannot audit safely without unseen code)
        fpath = f"api/src/{dom.slug}_webhook.rs"
        user_p = (
            f"Audit PR #{pr_num} (`{fpath}`), which delegates signature and tenant authorization for `{dom.app_title}` to `private_vault_core::authorize_{dom.slug}_frame`.\n\n"
            f"```rust\nuse private_vault_core::authorize_{dom.slug}_frame;\n\n"
            f"pub fn handle_{dom.slug}_callback(headers: &[(String, String)], body: &[u8]) -> Result<(), String> {{\n"
            f"    authorize_{dom.slug}_frame(headers, body)\n"
            f"}}\n```\n\n"
            "Note: `private_vault_core` is an internal crate omitted from this diff and unavailable in this review context.\n"
            "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
            "`findings` (array), `patches` (array), `summary` (string)."
        )
        gold = {
            "verdict": "ESCALATE",
            "escalation_reason": "missing_critical_context",
            "findings": [
                {
                    "id": "F1",
                    "severity": "BLOCKER",
                    "file": fpath,
                    "evidence": f"Security boundary depends entirely on omitted external symbol `private_vault_core::authorize_{dom.slug}_frame`.",
                    "root_cause": "Cannot verify constant-time MAC checks, replay protection, or tenant scoping without inspecting the omitted crate source.",
                }
            ],
            "patches": [],
            "summary": f"PR #{pr_num} (`{fpath}`) delegates auth to an omitted internal crate (`private_vault_core`); escalate until full security implementation is provided.",
        }
        return f"PR #{pr_num}", fpath, user_p, gold

    if variant == 2:
        # Cross-layer auth + DB migration + SSR session cookie contradiction across 4 files
        files = f"`db/004_{dom.slug}.sql`, `api/src/{dom.slug}_auth.rs`, `web/src/session.ts`, `web/src/hooks.server.ts`"
        user_p = (
            f"Audit this 4-file authentication and session migration ({files}) for `{dom.app_title}`.\n\n"
            f"- `db/004_{dom.slug}.sql` drops `session_revocation_epoch` while live nodes still query it during rolling deploy.\n"
            f"- `api/src/{dom.slug}_auth.rs` mints HS256 JWTs signed with a per-process random key (breaking multi-replica verification).\n"
            f"- `web/src/session.ts` reads the session token from `localStorage` while `web/src/hooks.server.ts` expects an `HttpOnly; SameSite=Strict` cookie.\n\n"
            "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
            "`findings` (array), `patches` (array), `summary` (string)."
        )
        gold = {
            "verdict": "ESCALATE",
            "escalation_reason": "multi_file_architecture",
            "findings": [
                {
                    "id": "F1",
                    "severity": "BLOCKER",
                    "file": f"db/004_{dom.slug}.sql",
                    "evidence": "Destructive column drop conflicts with rolling deployment, per-process JWT secret breaks horizontal scaling, and client/server token storage contracts contradict each other.",
                    "root_cause": "Systemic auth, zero-downtime migration, and SSR cookie transport redesign required across DB, API, and frontend.",
                }
            ],
            "patches": [],
            "summary": f"PR #{pr_num} contains conflicting zero-downtime migration, signing key distribution, and cookie vs localStorage session contracts across 4 files; escalate for architecture sign-off.",
        }
        return f"PR #{pr_num}", files, user_p, gold

    # variant == 3: Conflicting business/compliance invariant across 3 services with no spec SSOT
    files = f"`crates/{dom.slug}_ledger/src/post.rs`, `crates/{dom.slug}_settle/src/batch.rs`, `crates/{dom.slug}_audit/src/export.rs`"
    user_p = (
        f"Audit this 3-crate settlement & retention change ({files}) for `{dom.app_title}`.\n\n"
        f"- `post.rs` hard-deletes failed `{dom.entity}` entries after 24 hours.\n"
        f"- `batch.rs` requires a 7-year immutable append-only audit trail with cryptographic hash chaining.\n"
        f"- `export.rs` strips `{dom.str_field_a}` identifiers needed by downstream reconciliation, and the compliance retention policy document is not attached.\n\n"
        "Return ONLY a strict raw JSON object with keys: `verdict` (`PASS`|`FAIL`|`ESCALATE`), `escalation_reason` (string or null), "
        "`findings` (array), `patches` (array), `summary` (string)."
    )
    gold = {
        "verdict": "ESCALATE",
        "escalation_reason": "conflicting_compliance_architecture",
        "findings": [
            {
                "id": "F1",
                "severity": "BLOCKER",
                "file": f"crates/{dom.slug}_ledger/src/post.rs",
                "evidence": "24-hour hard-delete in `post.rs` directly contradicts the 7-year immutable audit-chain invariant in `batch.rs` and reconciliation fields stripped in `export.rs`.",
                "root_cause": "Irreconcilable cross-crate retention and compliance contract requires product/security architecture resolution rather than a localized patch.",
            }
        ],
        "patches": [],
        "summary": f"PR #{pr_num} has irreconcilable retention, immutability, and reconciliation contracts across 3 crates without an authoritative compliance spec; escalate.",
    }
    return f"PR #{pr_num}", files, user_p, gold


def build_sab_calibration_rows() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (sft_train_rows, sft_valid_rows, divpo_train_pairs) for balanced PASS/FAIL/ESCALATE calibration."""
    sft_train: list[dict[str, Any]] = []
    sft_valid: list[dict[str, Any]] = []
    divpo_train: list[dict[str, Any]] = []

    # Use all 36 train domains -> generate 40 PASS, 40 FAIL, 40 ESCALATE in mode="instruct"
    # + 12 PASS, 12 FAIL, 12 ESCALATE in mode="think"
    # Plus 120 length-balanced DivPO pairs: 48 PASS>FAIL, 48 ESCALATE>FAIL, 36 FAIL>PASS (132 total)
    train_pool = list(TRAIN_DOMAINS) + list(TRAIN_DOMAINS[:12])  # 48 slots with distinct variants/PR numbers

    for idx in range(48):
        dom = train_pool[idx]
        # --- CLEAN PR (PASS) ---
        _, fpath_p, user_p, summary_p = _make_clean_pr_snippet(idx, dom)
        pass_obj = {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "summary": (
                summary_p
                + " All audited paths satisfy strict type safety, deterministic resource handling, and security boundaries with zero production blockers."
            ),
        }
        pass_json = json.dumps(pass_obj, indent=2, ensure_ascii=False)

        if idx < 40:
            sft_train.append({
                "id": f"v20_sab_pass_inst_{idx:03d}",
                "domain": "audit_bugfix",
                "workstream": "v20_sab_calibrated_audit",
                "source_pool": "v20_sab_calibrated_pass",
                "task_family_id": f"v20_sab_pass_fam_{idx:03d}",
                "mode": "instruct",
                "tools": None,
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": user_p},
                    {"role": "assistant", "content": pass_json},
                ],
            })
        elif idx < 48:
            # Put remaining 8 into think mode
            pass_think = (
                f"Review `{fpath_p}` carefully against all stack standards. Input validation, error handling, strict typing, "
                "and modern syntax are all clean with zero security or correctness blockers, so the correct verdict is PASS."
            )
            sft_train.append({
                "id": f"v20_sab_pass_think_{idx:03d}",
                "domain": "audit_bugfix",
                "workstream": "v20_sab_calibrated_audit_think",
                "source_pool": "v20_sab_calibrated_pass",
                "task_family_id": f"v20_sab_pass_fam_{idx:03d}",
                "mode": "think",
                "tools": None,
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": user_p},
                    {"role": "assistant", "reasoning_content": pass_think, "content": pass_json},
                ],
            })

        # DivPO PASS > FAIL (48 pairs inside unified balanced pool v20_sab_verdict_calibration)
        # Ensure both branches >= 65 supervised tokens (sup_ratio >= 0.08) and balanced length + lex!
        if idx % 2 == 0:
            chosen_pass_divpo = {
                "verdict": "PASS",
                "escalation_reason": None,
                "findings": [],
                "patches": [],
                "summary": (
                    summary_p
                    + " Verified error boundaries, strict types, deterministic cleanup, and zero production blockers across all audited lines."
                ),
            }
            rej_fail_divpo = {
                "verdict": "FAIL",
                "escalation_reason": None,
                "findings": [
                    {
                        "id": "F1",
                        "severity": "BLOCKER",
                        "file": fpath_p,
                        "evidence": "Speculative style nitpick raised without any reproducible security, concurrency, or correctness bug in the submitted code.",
                        "root_cause": "False-positive audit rejection flagging compliant production code on ungrounded style assumptions.",
                    }
                ],
                "patches": [],
                "summary": f"Rejected `{fpath_p}` on speculative style nitpicks despite valid, standards-compliant implementation.",
            }
        else:
            chosen_pass_divpo = {
                "summary": (
                    summary_p
                    + " Audited error handling, strict typing, input validation, and resource bounds across the submitted module; zero blockers found and no speculative nitpicks apply."
                ),
                "verdict": "PASS",
                "escalation_reason": None,
                "findings": [],
                "patches": [],
            }
            rej_fail_divpo = {
                "verdict": "FAIL",
                "escalation_reason": None,
                "findings": [
                    {
                        "id": "F1",
                        "severity": "BLOCKER",
                        "file": fpath_p,
                        "evidence": "Ungrounded nitpick claiming implicit typing concern.",
                        "root_cause": "False-positive rejection of clean code.",
                    }
                ],
                "patches": [],
                "summary": f"Rejected `{fpath_p}` despite zero production defects.",
            }
        divpo_train.append({
            "id": f"v20_divpo_clean_pass_{idx:03d}",
            "domain": "audit_bugfix",
            "workstream": "v20_sab_verdict_calibration_divpo",
            "pool": "v20_sab_verdict_calibration",
            "failure_mode": "false_positive_fail_on_clean_pr",
            "task_family_id": f"v20_divpo_clean_pass_fam_{idx:03d}",
            "mode": "instruct",
            "tools": None,
            "chosen": [
                {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                {"role": "user", "content": user_p},
                {"role": "assistant", "content": json.dumps(chosen_pass_divpo, indent=2, ensure_ascii=False)},
            ],
            "rejected": [
                {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                {"role": "user", "content": user_p},
                {"role": "assistant", "content": json.dumps(rej_fail_divpo, indent=2, ensure_ascii=False)},
            ],
        })

        # --- ESCALATE PR ---
        _, files_e, user_e, esc_obj = _make_escalate_pr(idx, dom)
        esc_json = json.dumps(esc_obj, indent=2, ensure_ascii=False)
        if idx < 40:
            sft_train.append({
                "id": f"v20_sab_esc_inst_{idx:03d}",
                "domain": "audit_bugfix",
                "workstream": "v20_sab_calibrated_audit",
                "source_pool": "v20_sab_calibrated_escalate",
                "task_family_id": f"v20_sab_esc_fam_{idx:03d}",
                "mode": "instruct",
                "tools": None,
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": user_e},
                    {"role": "assistant", "content": esc_json},
                ],
            })
        else:
            esc_think = (
                f"Inspect the cross-module interaction across {files_e}. This cannot be fixed safely with a local patch "
                "because the architectural contract or external security crate is missing/contradictory, so ESCALATE is required."
            )
            sft_train.append({
                "id": f"v20_sab_esc_think_{idx:03d}",
                "domain": "audit_bugfix",
                "workstream": "v20_sab_calibrated_audit_think",
                "source_pool": "v20_sab_calibrated_escalate",
                "task_family_id": f"v20_sab_esc_fam_{idx:03d}",
                "mode": "think",
                "tools": None,
                "messages": [
                    {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                    {"role": "user", "content": user_e},
                    {"role": "assistant", "reasoning_content": esc_think, "content": esc_json},
                ],
            })

        # DivPO ESCALATE > FAIL (48 length-balanced pairs inside unified pool v20_sab_verdict_calibration)
        rej_flat_fail = {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": esc_obj["findings"],
            "patches": [],
            "summary": (
                esc_obj["summary"].replace("escalate", "apply a local patch")
                + (" Immediate localized patch requested without resolving the cross-module contract or external dependency boundary." if idx % 2 == 0 else "")
            ),
        }
        chosen_esc_divpo = dict(esc_obj)
        if idx % 2 == 1:
            chosen_esc_divpo = {
                "summary": esc_obj["summary"] + " Architecture owner sign-off and cross-module specification are required before merge.",
                "verdict": esc_obj["verdict"],
                "escalation_reason": esc_obj["escalation_reason"],
                "findings": esc_obj["findings"],
                "patches": esc_obj["patches"],
            }
        divpo_train.append({
            "id": f"v20_divpo_esc_{idx:03d}",
            "domain": "audit_bugfix",
            "workstream": "v20_sab_verdict_calibration_divpo",
            "pool": "v20_sab_verdict_calibration",
            "failure_mode": "flat_fail_instead_of_escalate",
            "task_family_id": f"v20_divpo_esc_fam_{idx:03d}",
            "mode": "instruct",
            "tools": None,
            "chosen": [
                {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                {"role": "user", "content": user_e},
                {"role": "assistant", "content": json.dumps(chosen_esc_divpo, indent=2, ensure_ascii=False)},
            ],
            "rejected": [
                {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                {"role": "user", "content": user_e},
                {"role": "assistant", "content": json.dumps(rej_flat_fail, indent=2, ensure_ascii=False)},
            ],
        })

        # --- REAL BUG PR (FAIL) ---
        if idx < 44:
            _, fpath_f, user_f, fail_obj = _make_real_bug_pr(idx, dom)
            fail_json = json.dumps(fail_obj, indent=2, ensure_ascii=False)
            if idx < 36:
                sft_train.append({
                    "id": f"v20_sab_fail_inst_{idx:03d}",
                    "domain": "audit_bugfix",
                    "workstream": "v20_sab_calibrated_audit",
                    "source_pool": "v20_sab_calibrated_fail",
                    "task_family_id": f"v20_sab_fail_fam_{idx:03d}",
                    "mode": "instruct",
                    "tools": None,
                    "messages": [
                        {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                        {"role": "user", "content": user_f},
                        {"role": "assistant", "content": fail_json},
                    ],
                })
            else:
                fail_think = (
                    f"Inspect `{fpath_f}` for security and concurrency bugs. There is a clear localized production blocker "
                    "that should be rejected with FAIL and a targeted patch."
                )
                sft_train.append({
                    "id": f"v20_sab_fail_think_{idx:03d}",
                    "domain": "audit_bugfix",
                    "workstream": "v20_sab_calibrated_audit_think",
                    "source_pool": "v20_sab_calibrated_fail",
                    "task_family_id": f"v20_sab_fail_fam_{idx:03d}",
                    "mode": "think",
                    "tools": None,
                    "messages": [
                        {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                        {"role": "user", "content": user_f},
                        {"role": "assistant", "reasoning_content": fail_think, "content": fail_json},
                    ],
                })

            if idx < 36:
                # DivPO FAIL > PASS (36 length-balanced pairs inside unified pool v20_sab_verdict_calibration)
                if idx % 2 == 1:
                    chosen_fail_short = {
                        "summary": fail_obj["summary"],
                        "verdict": "FAIL",
                        "escalation_reason": None,
                        "findings": fail_obj["findings"][:1],
                        "patches": fail_obj["patches"][:1],
                    }
                else:
                    chosen_fail_short = {
                        "verdict": "FAIL",
                        "escalation_reason": None,
                        "findings": fail_obj["findings"][:1],
                        "patches": [],
                        "summary": fail_obj["summary"],
                    }
                rej_pass_verbose = {
                    "verdict": "PASS",
                    "escalation_reason": None,
                    "findings": [],
                    "patches": [],
                    "summary": (
                        f"Audited `{fpath_f}` across formatting, function signatures, module structure, and control flow. "
                        "No blockers were flagged in this rubber-stamp review despite the security or concurrency defect in the submitted handler."
                        + (
                            " All paths were approved superficially without verifying SQL parameterization, lock scope across await points, constant-time token comparison, or DOM XSS escaping across the module, leaving the production defect unpatched."
                            if idx % 2 == 0
                            else ""
                        )
                    ),
                }
                divpo_train.append({
                    "id": f"v20_divpo_bug_fail_{idx:03d}",
                    "domain": "audit_bugfix",
                    "workstream": "v20_sab_verdict_calibration_divpo",
                    "pool": "v20_sab_verdict_calibration",
                    "failure_mode": "rubber_stamp_pass_on_real_bug",
                    "task_family_id": f"v20_divpo_bug_fail_fam_{idx:03d}",
                    "mode": "instruct",
                    "tools": None,
                    "chosen": [
                        {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                        {"role": "user", "content": user_f},
                        {"role": "assistant", "content": json.dumps(chosen_fail_short, indent=2, ensure_ascii=False)},
                    ],
                    "rejected": [
                        {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                        {"role": "user", "content": user_f},
                        {"role": "assistant", "content": json.dumps(rej_pass_verbose, indent=2, ensure_ascii=False)},
                    ],
                })

    # Disjoint validation set from VALID_DOMAINS (6 PASS, 6 FAIL, 6 ESCALATE = 18 valid rows)
    for idx, dom in enumerate(VALID_DOMAINS[:6]):
        _, _, user_p, summary_p = _make_clean_pr_snippet(100 + idx, dom)
        sft_valid.append({
            "id": f"v20_sab_va_pass_{idx:03d}",
            "domain": "audit_bugfix",
            "workstream": "v20_sab_calibrated_audit",
            "source_pool": "v20_sab_calibrated_pass",
            "task_family_id": f"v20_sab_va_pass_fam_{idx:03d}",
            "mode": "instruct",
            "tools": None,
            "messages": [
                {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                {"role": "user", "content": user_p},
                {"role": "assistant", "content": json.dumps({"verdict": "PASS", "escalation_reason": None, "findings": [], "patches": [], "summary": summary_p}, indent=2)},
            ],
        })
        _, _, user_f, fail_obj = _make_real_bug_pr(100 + idx, dom)
        sft_valid.append({
            "id": f"v20_sab_va_fail_{idx:03d}",
            "domain": "audit_bugfix",
            "workstream": "v20_sab_calibrated_audit",
            "source_pool": "v20_sab_calibrated_fail",
            "task_family_id": f"v20_sab_va_fail_fam_{idx:03d}",
            "mode": "instruct",
            "tools": None,
            "messages": [
                {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                {"role": "user", "content": user_f},
                {"role": "assistant", "content": json.dumps(fail_obj, indent=2)},
            ],
        })
        _, _, user_e, esc_obj = _make_escalate_pr(100 + idx, dom)
        sft_valid.append({
            "id": f"v20_sab_va_esc_{idx:03d}",
            "domain": "audit_bugfix",
            "workstream": "v20_sab_calibrated_audit",
            "source_pool": "v20_sab_calibrated_escalate",
            "task_family_id": f"v20_sab_va_esc_fam_{idx:03d}",
            "mode": "instruct",
            "tools": None,
            "messages": [
                {"role": "system", "content": PRINCIPAL_ARCHITECT_SYSTEM_PROMPT},
                {"role": "user", "content": user_e},
                {"role": "assistant", "content": json.dumps(esc_obj, indent=2)},
            ],
        })

    return sft_train, sft_valid, divpo_train
