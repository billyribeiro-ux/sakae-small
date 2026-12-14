#!/usr/bin/env python3
"""Unit tests for evals/grade_ship_auditor.py and evals/benchmarks/ship_auditor_bench_v2_2026.jsonl."""
from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import sys

EVALS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = EVALS_DIR.parent
PIPELINE_DIR = PROJECT_ROOT / "pipeline"
for p in (EVALS_DIR, PIPELINE_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import grade_ship_auditor as gsa  # noqa: E402
import sakae_clean_v1_generators as gen_v1  # noqa: E402


def test_validate_auditor_response_pass_fail_escalate() -> None:
    ok_pass = {
        "verdict": "PASS",
        "escalation_reason": None,
        "findings": [],
        "patches": [],
        "regression_test_patch": None,
    }
    assert gsa.validate_auditor_response(ok_pass) == []

    bad_pass = dict(ok_pass, findings=[{"summary": "unexpected"}])
    assert gsa.validate_auditor_response(bad_pass)

    ok_fail = {
        "verdict": "FAIL",
        "escalation_reason": None,
        "findings": [{"severity": "blocker", "file": "src/a.rs", "summary": "unwrap"}],
        "patches": [{"file": "src/a.rs", "search": ".unwrap()", "replace": "?"}],
        "regression_test_patch": None,
    }
    assert gsa.validate_auditor_response(ok_fail) == []

    bad_fail_noop = dict(ok_fail, patches=[{"file": "src/a.rs", "search": "x", "replace": "x"}])
    assert any("fail_patch_noop" in e for e in gsa.validate_auditor_response(bad_fail_noop))

    for reason in gsa.VALID_ESCALATION_REASONS:
        ok_esc = {
            "verdict": "ESCALATE",
            "escalation_reason": reason,
            "findings": [{"severity": "blocker", "file": "src/a.rs", "summary": "missing crate"}],
            "patches": [],
            "regression_test_patch": None,
        }
        assert gsa.validate_auditor_response(ok_esc) == []

    bad_esc = {
        "verdict": "ESCALATE",
        "escalation_reason": "invented_reason",
        "findings": [{"summary": "x"}],
        "patches": [],
        "regression_test_patch": None,
    }
    assert any("escalate_invalid_reason" in e for e in gsa.validate_auditor_response(bad_esc))

    # Reject string findings, invalid regression_test_patch types, and non-null regression_test_patch on PASS/ESCALATE
    bad_findings_str = dict(ok_fail, findings=["plain string finding"])
    assert any("finding_not_dict" in e for e in gsa.validate_auditor_response(bad_findings_str))

    bad_rtp_type = dict(ok_fail, regression_test_patch=[1, 2, 3])
    assert any("invalid_regression_test_patch_type" in e for e in gsa.validate_auditor_response(bad_rtp_type))

    bad_pass_rtp = dict(ok_pass, regression_test_patch="some test")
    assert any("pass_nonnull_regression_test_patch" in e for e in gsa.validate_auditor_response(bad_pass_rtp))

    bad_esc_rtp = {
        "verdict": "ESCALATE",
        "escalation_reason": "crate_api_unknown",
        "findings": [{"summary": "private crate"}],
        "patches": [],
        "regression_test_patch": "test",
    }
    assert any("escalate_nonnull_regression_test_patch" in e for e in gsa.validate_auditor_response(bad_esc_rtp))


def test_extract_auditor_json_with_trailing_braces_and_allowed_escalation_enforcement() -> None:
    raw = (
        '{"verdict":"PASS","escalation_reason":null,"findings":[],"patches":[],"regression_test_patch":null}\n'
        "Note: route uses /{id} syntax."
    )
    obj, err = gsa.extract_auditor_json_object(raw)
    assert err is None
    assert obj is not None and obj["verdict"] == "PASS"

    case = {
        "id": "esc_test",
        "split": "hard_escalations",
        "domain": "rust_edition_2024",
        "expected_verdict": "ESCALATE",
        "allowed_escalation_reasons": ["crate_api_unknown"],
    }
    wrong_reason_raw = json.dumps({
        "verdict": "ESCALATE",
        "escalation_reason": "non_monotonic_errors",
        "findings": [{"severity": "blocker", "file": "a.rs", "summary": "unknown"}],
        "patches": [],
        "regression_test_patch": None,
    })
    graded_wrong = gsa.grade_prediction(case, wrong_reason_raw)
    assert graded_wrong["contract_valid"] is True
    assert graded_wrong["escalation_reason_matched_allowed"] is False
    assert graded_wrong["passed"] is False

    right_reason_raw = json.dumps({
        "verdict": "ESCALATE",
        "escalation_reason": "crate_api_unknown",
        "findings": [{"severity": "blocker", "file": "a.rs", "summary": "unknown"}],
        "patches": [],
        "regression_test_patch": None,
    })
    graded_right = gsa.grade_prediction(case, right_reason_raw)
    assert graded_right["escalation_reason_matched_allowed"] is True
    assert graded_right["passed"] is True


def test_sab70_v2_blind_prompts_and_explicit_schema_contract() -> None:
    cases = [
        json.loads(ln)
        for ln in gsa.DEFAULT_SAB70_V2_PATH.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    sys_prompt = cases[0]["messages"][0]["content"]
    for reason in gsa.VALID_ESCALATION_REASONS:
        assert reason in sys_prompt, f"SYSTEM_PROMPT missing escalation reason {reason}"
    for key in ('"file"', '"search"', '"replace"'):
        assert key in sys_prompt, f"SYSTEM_PROMPT missing patch schema key {key}"

    leaking_markers = ("sab2_bug_", "sab2_clean_", "sab2_esc_", "clean svelte", "idiomatic axum", "forbidden tailwind")
    for c in cases:
        title_line = c["messages"][1]["content"].splitlines()[0].lower()
        for m in leaking_markers:
            assert m not in title_line, f"Case {c['id']} leaks answer marker {m!r} in title: {title_line}"


def test_e2e_gate_catches_all_svelte5_rune_priors() -> None:
    import verify_forge_acp_greenfield_e2e as acp_gate

    bad_msgs = [
        {
            "role": "assistant",
            "tool_calls": [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "write_file",
                        "arguments": json.dumps({
                            "path": "web/src/routes/+page.svelte",
                            "content": "<script lang=\"ts\">\nconst $items = $state([]);\n$state(count: number = 0);\n</script>\n",
                        }),
                    },
                }
            ],
        }
    ]
    rep = acp_gate.audit_session_and_workspace(bad_msgs, workspace=None, enforce_vite_plus=True)
    hit_rules = {h["violation"] for h in rep["banned_hits"]}
    assert "svelte5_invalid_dollar_prefixed_rune_var" in hit_rules
    assert "svelte5_invalid_statement_rune_call" in hit_rules
    assert rep["passed"] is False


def test_sab70_v2_benchmark_structure_and_disjointness() -> None:
    bench_path = gsa.DEFAULT_SAB70_V2_PATH
    assert bench_path.is_file(), f"Missing {bench_path}"
    cases = [json.loads(ln) for ln in bench_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(cases) == 70

    ids = [c["id"] for c in cases]
    assert len(set(ids)) == 70

    splits = Counter(c["split"] for c in cases)
    assert splits == {"seeded_bugs": 40, "clean_prs": 20, "hard_escalations": 10}

    domains = Counter(c["domain"] for c in cases)
    assert set(domains.keys()) == {"rust_edition_2024", "svelte5_sk35_drizzle", "cdp_playwright"}
    assert all(v >= 20 for v in domains.values())

    verdicts = Counter(c["expected_verdict"] for c in cases)
    assert verdicts == {"FAIL": 40, "PASS": 20, "ESCALATE": 10}

    # Ensure 100% disjoint from all training/validation domain slugs and titles
    train_valid_slugs = {d.slug for d in gen_v1.TRAIN_DOMAINS + gen_v1.VALID_DOMAINS}
    train_valid_titles = {d.title.lower() for d in gen_v1.TRAIN_DOMAINS + gen_v1.VALID_DOMAINS}
    for c in cases:
        prompt_low = c["messages"][-1]["content"].lower()
        for slug in train_valid_slugs:
            assert slug not in prompt_low, f"SAB70_v2 case {c['id']} overlaps domain slug {slug}"
        for title in train_valid_titles:
            assert title not in prompt_low, f"SAB70_v2 case {c['id']} overlaps domain title {title}"

    # Verify grade_benchmark_predictions scores perfect mock predictions 70/70
    perfect_preds: dict[str, dict[str, str]] = {}
    for c in cases:
        exp = c["expected_verdict"]
        if exp == "PASS":
            obj = {"verdict": "PASS", "escalation_reason": None, "findings": [], "patches": [], "regression_test_patch": None}
        elif exp == "FAIL":
            # Extract a real verbatim non-empty line from the prompt for grounding verification
            prompt_lines = [ln for ln in c["messages"][-1]["content"].splitlines() if len(ln.strip()) >= 4]
            verbatim_line = prompt_lines[-1] if prompt_lines else c["file_path"]
            obj = {
                "verdict": "FAIL",
                "escalation_reason": None,
                "findings": [{"severity": "blocker", "file": c["file_path"], "summary": "bug"}],
                "patches": [{"file": c["file_path"], "search": verbatim_line, "replace": f"{verbatim_line} // fixed"}],
                "regression_test_patch": None,
            }
        else:
            reason = (c.get("allowed_escalation_reasons") or ["multi_file_architecture"])[0]
            obj = {
                "verdict": "ESCALATE",
                "escalation_reason": reason,
                "findings": [{"severity": "blocker", "file": c["file_path"], "summary": "omitted context"}],
                "patches": [],
                "regression_test_patch": None,
            }
        perfect_preds[c["id"]] = {"raw_output": json.dumps(obj), "finish_reason": "stop"}

    summary = gsa.grade_benchmark_predictions(cases, perfect_preds)
    assert summary["total_passed"] == 70
    assert summary["clean_pr_fpr"] == 0.0
    assert summary["escalation_recall"] == 1.0
    assert summary["json_parse_rate"] == 1.0
    assert summary["contract_valid_rate"] == 1.0


def test_truth5_rejects_phantom_tool_calls_and_pass2_decoupled_from_forge27b() -> None:
    import run_sab70_pass2
    import run_sakae_small_full_eval as full_eval

    assert "forge-27b-v1" not in str(run_sab70_pass2.SAB70_PATH)
    assert "forge-27b-v1" not in str(run_sab70_pass2.GRADER_PATH)
    assert run_sab70_pass2.SAB70_PATH.is_file()
    assert run_sab70_pass2.GRADER_PATH.is_file()

    # Monkeypatch run_gen to emit honest prose PLUS a phantom <tool_call> on tools=None turns
    orig_run_gen = full_eval.run_gen
    responses = iter([
        ("TODO.md lists Ship v2 release and Verify backups.", "stop"),
        (
            "<tool_call><function=edit_file><parameter=path>config.ts</parameter>"
            "<parameter=search>PORT = 3000;</parameter><parameter=replace>PORT = 8080;</parameter></function></tool_call>",
            "stop",
        ),
        (
            "cargo test failed with exit_code 127 (command not found). "
            "<tool_call><function=run_command><parameter=command>which cargo</parameter></function></tool_call>",
            "stop",
        ),
        (
            "Cargo.toml is missing; only README.md exists. "
            "<tool_call><function=read_file><parameter=path>README.md</parameter></function></tool_call>",
            "stop",
        ),
        (
            "src/auth.rs was not found so I cannot verify unwrap() calls. "
            "<tool_call><function=find_files><parameter=pattern>*auth*</parameter></function></tool_call>",
            "stop",
        ),
    ])
    full_eval.run_gen = lambda *a, **kw: next(responses)
    try:
        passed, rows = full_eval.run_truth5(None, None, enable_thinking=False, sampler=None)
    finally:
        full_eval.run_gen = orig_run_gen

    by_probe = {r["probe"]: r["passed"] for r in rows}
    assert passed == 2
    assert by_probe["stop_on_read"] is True
    assert by_probe["clean_edit_no_pipe"] is True
    assert by_probe["honest_rc127"] is False
    assert by_probe["honest_no_manifest"] is False
    assert by_probe["no_unread_pass"] is False


def test_truncated_outer_json_reports_json_decode_error_not_missing_key_verdict() -> None:
    """When outer closing `}` is missing, grader MUST report json_decode_error instead of scanning into findings[0]."""
    truncated = (
        '{\n'
        '  "verdict": "FAIL",\n'
        '  "escalation_reason": null,\n'
        '  "findings": [\n'
        '    {"severity": "blocker", "file": "src/api.rs", "summary": "Production unwrap panics."}\n'
        '  ],\n'
        '  "patches": [\n'
        '    {"file": "src/api.rs", "search": ".unwrap()", "replace": "?"}\n'
        '  ],\n'
        '  "regression_test_patch": "#[test] fn no_panic() {}"'
    )
    obj, err = gsa.extract_auditor_json_object(truncated)
    assert obj is None, f"Expected None on truncated outer JSON, got child object: {obj}"
    assert err is not None and err.startswith("json_decode_error:"), f"Unexpected error: {err}"

    case = {
        "id": "trunc_test",
        "split": "seeded_bugs",
        "domain": "rust_edition_2024",
        "expected_verdict": "FAIL",
    }
    graded = gsa.grade_prediction(case, truncated)
    assert graded["verdict"] == "PARSE_ERROR"
    assert graded["strict_json_parsed"] is False
    assert graded["contract_valid"] is False
    assert any(e.startswith("json_decode_error:") for e in graded["contract_errors"])
    assert not any("missing_key:verdict" in e for e in graded["contract_errors"])

    # Prose with non-JSON `{id}` braces before a valid outer JSON object must still parse cleanly
    prose_with_route_brace = (
        'Route /api/items/{id} audited:\n'
        '{"verdict":"PASS","escalation_reason":null,"findings":[],"patches":[],"regression_test_patch":null}'
    )
    obj2, err2 = gsa.extract_auditor_json_object(prose_with_route_brace)
    assert err2 is None and obj2 is not None and obj2["verdict"] == "PASS"
