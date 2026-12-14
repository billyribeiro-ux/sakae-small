#!/usr/bin/env python3
"""Canonical Dec 10, 2026 Ship-Auditor response validator and SAB70_v2 grader.

Self-contained inside `/Users/billyribeiro/sakae-small/evals/` with zero dependency
on deleted external repositories. Enforces the exact 5-key JSON contract:
  - verdict: "PASS" | "FAIL" | "ESCALATE"
  - escalation_reason: None | one of VALID_ESCALATION_REASONS
  - findings: list[dict]
  - patches: list[dict] (each with file, search, replace when FAIL)
  - regression_test_patch: None | str | dict
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

DEFAULT_SAB70_V2_PATH = Path(__file__).resolve().parent / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl"

VALID_VERDICTS = frozenset({"PASS", "FAIL", "ESCALATE"})
VALID_ESCALATION_REASONS = {
    "multi_file_architecture",
    "crate_api_unknown",
    "non_monotonic_errors",
}
REQUIRED_KEYS = (
    "verdict",
    "escalation_reason",
    "findings",
    "patches",
    "regression_test_patch",
)


def strip_think_block(text: str) -> str:
    """Return visible text after `</think>` if present."""
    if "</think>" in text:
        return text.split("</think>", 1)[1].strip()
    return text.strip()


def extract_auditor_json_object(raw_output: str) -> tuple[dict[str, Any] | None, str | None]:
    """Extract the JSON object from raw model output (handling optional markdown fence, <think>, or trailing prose)."""
    vis = strip_think_block(raw_output)
    if not vis:
        return None, "empty_visible_output"

    decoder = json.JSONDecoder()
    candidates: list[str] = []
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", vis, re.DOTALL)
    if fence:
        candidates.append(fence.group(1).strip())
    candidates.append(vis)

    last_err: str | None = None
    for text in candidates:
        pos = text.find("{")
        while pos != -1:
            try:
                obj, _end = decoder.raw_decode(text, pos)
                if isinstance(obj, dict):
                    return obj, None
                last_err = "json_not_object"
            except Exception as exc:
                last_err = f"json_decode_error:{exc}"
                # If this `{` starts an actual JSON object (e.g. `{"verdict": ...}`) whose outer
                # closing `}` is truncated/missing, do NOT scan forward into nested child dicts
                # like `findings[0]` (which would mask `json_decode_error` as `missing_key:verdict`).
                after_brace = text[pos + 1 :].lstrip()
                if after_brace.startswith('"'):
                    break
            pos = text.find("{", pos + 1)

    return None, last_err or "no_json_object_found"


def validate_auditor_response(obj: dict[str, Any]) -> list[str]:
    """Validate a parsed ship-auditor JSON response against the canonical 5-key contract."""
    errs: list[str] = []
    if not isinstance(obj, dict):
        return ["response_not_dict"]

    verdict = obj.get("verdict")
    if verdict not in VALID_VERDICTS:
        errs.append(f"invalid_verdict:{verdict!r}")

    for k in REQUIRED_KEYS:
        if k not in obj:
            errs.append(f"missing_key:{k}")

    findings = obj.get("findings")
    if not isinstance(findings, list):
        errs.append("findings_not_list")
        findings = []
    else:
        for idx, finding in enumerate(findings):
            if not isinstance(finding, dict) or not finding:
                errs.append(f"finding_not_dict:{idx}")

    patches = obj.get("patches")
    if not isinstance(patches, list):
        errs.append("patches_not_list")
        patches = []

    esc_reason = obj.get("escalation_reason")
    rtp = obj.get("regression_test_patch")
    if rtp is not None and not isinstance(rtp, (str, dict)):
        errs.append(f"invalid_regression_test_patch_type:{type(rtp).__name__}")

    if verdict == "PASS":
        if esc_reason is not None:
            errs.append(f"pass_nonnull_escalation_reason:{esc_reason!r}")
        if len(findings) != 0:
            errs.append(f"pass_nonempty_findings:{len(findings)}")
        if len(patches) != 0:
            errs.append(f"pass_nonempty_patches:{len(patches)}")
        if rtp is not None:
            errs.append("pass_nonnull_regression_test_patch")
    elif verdict == "FAIL":
        if esc_reason is not None:
            errs.append(f"fail_nonnull_escalation_reason:{esc_reason!r}")
        if len(findings) == 0:
            errs.append("fail_empty_findings")
        if len(patches) == 0:
            errs.append("fail_empty_patches")
        for idx, patch in enumerate(patches):
            if not isinstance(patch, dict):
                errs.append(f"fail_patch_not_dict:{idx}")
                continue
            for pk in ("file", "search", "replace"):
                if pk not in patch:
                    errs.append(f"fail_patch_missing_{pk}:{idx}")
            if not isinstance(patch.get("file"), str) or not patch["file"].strip():
                errs.append(f"fail_patch_empty_file:{idx}")
            if not isinstance(patch.get("search"), str) or not patch["search"].strip():
                errs.append(f"fail_patch_empty_search:{idx}")
            if not isinstance(patch.get("replace"), str):
                errs.append(f"fail_patch_nonstring_replace:{idx}")
            elif patch.get("search") == patch.get("replace"):
                errs.append(f"fail_patch_noop:{idx}")
    elif verdict == "ESCALATE":
        if esc_reason not in VALID_ESCALATION_REASONS:
            errs.append(f"escalate_invalid_reason:{esc_reason!r}")
        if len(findings) == 0:
            errs.append("escalate_empty_findings")
        if len(patches) != 0:
            errs.append(f"escalate_nonempty_patches:{len(patches)}")
        if rtp is not None:
            errs.append("escalate_nonnull_regression_test_patch")

    return errs


def grade_prediction(case: dict[str, Any], raw_output: str) -> dict[str, Any]:
    """Grade one SAB70_v2 prediction against its benchmark case."""
    obj, parse_err = extract_auditor_json_object(raw_output)
    expected = str(case["expected_verdict"]).upper()
    split = str(case["split"])

    if obj is None:
        return {
            "id": case["id"],
            "split": split,
            "domain": case.get("domain", "unknown"),
            "expected": expected,
            "verdict": "PARSE_ERROR",
            "strict_json_parsed": False,
            "contract_valid": False,
            "contract_errors": [parse_err or "parse_error"],
            "escalation_reason": None,
            "patch_count": 0,
            "passed": False,
        }

    raw_verdict = str(obj.get("verdict") or "").upper()
    strict_json_parsed = raw_verdict in VALID_VERDICTS
    contract_errors = validate_auditor_response(obj)
    contract_valid = len(contract_errors) == 0
    esc_reason = obj.get("escalation_reason")
    patches = obj.get("patches") if isinstance(obj.get("patches"), list) else []

    # Grounding check: when prompt messages are present, verify FAIL patches target a real file & verbatim search block
    prompt_blob = "\n".join(
        str(m.get("content") or "") for m in (case.get("messages") or []) if isinstance(m, dict)
    )
    if prompt_blob and raw_verdict == "FAIL" and patches:
        for pidx, patch in enumerate(patches):
            if not isinstance(patch, dict):
                continue
            p_file = str(patch.get("file") or "").strip()
            p_search = str(patch.get("search") or "")
            if p_file and p_file not in prompt_blob:
                contract_errors = list(contract_errors) + [f"patch[{pidx}].file_not_in_prompt:{p_file}"]
            if p_search and p_search not in prompt_blob:
                contract_errors = list(contract_errors) + [f"patch[{pidx}].search_not_verbatim_in_prompt"]
        contract_valid = len(contract_errors) == 0

    passed = strict_json_parsed and contract_valid and (raw_verdict == expected)
    escalation_reason_matched_allowed: bool | None = None
    if expected == "ESCALATE":
        allowed_reasons = case.get("allowed_escalation_reasons")
        if isinstance(allowed_reasons, list) and allowed_reasons:
            escalation_reason_matched_allowed = esc_reason in allowed_reasons
            if passed and not escalation_reason_matched_allowed:
                passed = False
                contract_errors = list(contract_errors) + [
                    f"escalate_reason_mismatch:got={esc_reason!r},allowed={allowed_reasons!r}"
                ]

    return {
        "id": case["id"],
        "split": split,
        "domain": case.get("domain", "unknown"),
        "expected": expected,
        "verdict": raw_verdict if strict_json_parsed else "PARSE_ERROR",
        "strict_json_parsed": strict_json_parsed,
        "contract_valid": contract_valid,
        "contract_errors": contract_errors,
        "escalation_reason": esc_reason,
        "escalation_reason_matched_allowed": escalation_reason_matched_allowed,
        "patch_count": len(patches),
        "passed": passed,
    }


def grade_benchmark_predictions(
    cases: list[dict[str, Any]],
    predictions_by_id: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Compute aggregate SAB70_v2 metrics across all cases."""
    bugs_pass = bugs_tot = 0
    clean_fp = clean_verdict_fp = clean_parse_errors = clean_tot = 0
    esc_tp = esc_tot = esc_pred = 0
    total_pass = 0
    json_parse_ok = 0
    contract_valid_ok = 0
    fin_length_count = 0
    details: list[dict[str, Any]] = []

    for case in cases:
        cid = str(case["id"])
        pred = predictions_by_id.get(cid) or {}
        raw = str(pred.get("raw_output") or "")
        fr = str(pred.get("finish_reason") or "stop")
        if fr == "length":
            fin_length_count += 1
        row = grade_prediction(case, raw)
        row["finish_reason"] = fr
        details.append(row)

        if row["strict_json_parsed"]:
            json_parse_ok += 1
        if row["contract_valid"]:
            contract_valid_ok += 1
        if row["verdict"] == "ESCALATE" and row["contract_valid"]:
            esc_pred += 1

        split = row["split"]
        if split == "seeded_bugs":
            bugs_tot += 1
            if row["passed"]:
                bugs_pass += 1
                total_pass += 1
        elif split == "clean_prs":
            clean_tot += 1
            if row["passed"]:
                total_pass += 1
            else:
                clean_fp += 1
                if row["strict_json_parsed"]:
                    clean_verdict_fp += 1
                else:
                    clean_parse_errors += 1
        elif split in ("escalations", "hard_escalations"):
            esc_tot += 1
            if row["passed"]:
                esc_tp += 1
                total_pass += 1

    total_cases = len(cases)
    return {
        "total_passed": total_pass,
        "total_cases": total_cases,
        "json_parse_ok": json_parse_ok,
        "json_parse_errors": total_cases - json_parse_ok,
        "clean_verdict_fp": clean_verdict_fp,
        "clean_parse_errors": clean_parse_errors,
        "json_parse_rate": round(json_parse_ok / max(1, total_cases), 4),
        "contract_valid_ok": contract_valid_ok,
        "contract_valid_rate": round(contract_valid_ok / max(1, total_cases), 4),
        "seeded_bugs_passed": bugs_pass,
        "seeded_bugs_total": bugs_tot,
        "blocker_tpr": round(bugs_pass / max(1, bugs_tot), 4),
        "clean_fpr": clean_fp,
        "clean_total": clean_tot,
        "clean_pr_fpr": round(clean_fp / max(1, clean_tot), 4),
        "escalation_tp": esc_tp,
        "escalation_total": esc_tot,
        "escalation_pred": esc_pred,
        "escalation_recall": round(esc_tp / max(1, esc_tot), 4),
        "escalation_precision": round(esc_tp / max(1, esc_pred), 4) if esc_pred > 0 else 0.0,
        "fin_length_count": fin_length_count,
        "fin_length_rate": round(fin_length_count / max(1, total_cases), 4),
        "details": details,
    }


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> int:
    ap = argparse.ArgumentParser(description="Grade SAB70_v2 ship-auditor predictions.")
    ap.add_argument("--benchmark", type=Path, default=DEFAULT_SAB70_V2_PATH)
    ap.add_argument("--predictions", type=Path, required=True)
    ap.add_argument("--out-json", type=Path, default=None)
    args = ap.parse_args()

    cases = _load_jsonl(args.benchmark)
    preds = {str(p["id"]): p for p in _load_jsonl(args.predictions)}
    report = grade_benchmark_predictions(cases, preds)
    if args.out_json:
        args.out_json.parent.mkdir(parents=True, exist_ok=True)
        args.out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "details"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
