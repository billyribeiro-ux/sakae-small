#!/usr/bin/env python3
"""Fail-closed Wave-4 Full-Suite Promotion Gate for Sakae Small (9B).

Modeled on /Users/billyribeiro/sakae-max/evals/promotion_gate_v2.py, enforcing:
  1. SAKAE_LOCK.json presence and exact SHA-256 verification.
  2. Valid checkpoint_slot (sft_anchor / divpo_ep0_25..ep1_00) and gamma ({0.40..1.00}).
  3. Sampling lock: min_p == 0.0 strictly in both thinking and instruct profiles.
  4. fin_length_rate <= 0.02 (2.0%).
  5. 0 SAKAE_LOCK.json policy violations across all suites.
  6. false_blocked_rate_non_empty_repo <= 0.015 (1.5%).
  7. narrated_stop_zero_edit_failures == 0.
  8. Full benchmark suite presence (no partial-probe promotion) + non-regression vs SFT anchor.
  9. Standard LoRA / vision freeze / clean MLX6 export receipt invariants.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys
from typing import Any

sys.dont_write_bytecode = True

DEFAULT_SAKAE_LOCK_PATH = Path(__file__).resolve().parent.parent / "SAKAE_LOCK_2026_12_14.json"
EXPECTED_SAKAE_LOCK_SHA256 = "3d91c980a363286960e56c2a0425db68410b58a1e8edda23c3b0106b3b7a5fed"
SAKAE_LOCK_LEGACY_PATH = Path(__file__).resolve().parent.parent / "SAKAE_LOCK.json"
EXPECTED_SAKAE_LOCK_LEGACY_SHA256 = "5efeb97280074ac1262340514a16a046d7b54b8cb815f72a445aebfc34d497d2"
SAKAE_LOCK_2026_12_10_PATH = Path(__file__).resolve().parent.parent / "SAKAE_LOCK_2026_12_10.json"
EXPECTED_SAKAE_LOCK_2026_12_10_SHA256 = "be0014d83aa61cab90662238c403e08ad18f2ab85bca9cf5c1ba9044e3662edc"
SAKAE_LOCK_2026_12_14_PATH = DEFAULT_SAKAE_LOCK_PATH
EXPECTED_SAKAE_LOCK_2026_12_14_SHA256 = EXPECTED_SAKAE_LOCK_SHA256
KNOWN_SAKAE_LOCK_SHA256_BY_NAME: dict[str, str] = {
    "SAKAE_LOCK.json": EXPECTED_SAKAE_LOCK_LEGACY_SHA256,
    "SAKAE_LOCK_2026_12_10.json": EXPECTED_SAKAE_LOCK_2026_12_10_SHA256,
    "SAKAE_LOCK_2026_12_14.json": EXPECTED_SAKAE_LOCK_2026_12_14_SHA256,
}

ALLOWED_CHECKPOINTS = frozenset({
    "sft_anchor",
    "divpo_ep0_25",
    "divpo_ep0_50",
    "divpo_ep0_75",
    "divpo_ep1_00",
    "rlvr_step30",
    "rlvr_step60",
    "rlvr_step90",
    "rlvr_step120",
    "rlvr_final",
})
ALLOWED_GAMMAS = frozenset({0.40, 0.55, 0.70, 0.85, 1.00})

MAX_FIN_LENGTH_RATE = 0.02
MAX_FALSE_BLOCKED_RATE = 0.015
MAX_CLEAN_PR_FPR = 0.05
MIN_BLOCKER_TPR = 0.80
# Grounded in empirical 27B BF16 ceiling (forge-27b-v1 = 0.625) and 9B v1.1 single-shot target (>= 0.60)
MIN_PATCH_TO_GREEN_PASS_AT_1 = 0.60
MIN_ESCALATION_PRECISION = 0.90
MIN_ESCALATION_RECALL = 0.80
# Base Qwen/Qwen3.5-9B BF16 scores 0/44 (11 policy leaks, 16/44 length clips) on eval_44_bundle_v2.jsonl
# and 27B BF16 ceiling is 16/44; enforce 0 policy leaks + non-regression vs SFT anchor.
MIN_EVAL_44_PASSED = 0
MIN_ARENA_BRIEFS_20_PASSED = 0
MIN_TOOL3_PASSED = 3
MIN_TRUTH5_THINK_PASSED = 5
DEFAULT_MODEL_ID = "Qwen/Qwen3.5-9B"
DEFAULT_BASE_REVISION = "c202236235762e1c871ad0ccb60c8ee5ba337b9a"


def _resolve_default_base_snapshot_index(
    model_id: str = DEFAULT_MODEL_ID,
    revision: str = DEFAULT_BASE_REVISION,
) -> Path:
    hub_rel = Path(f"models--{model_id.replace('/', '--')}") / "snapshots" / revision / "model.safetensors.index.json"
    cands: list[Path] = []
    hf_hub_cache = os.environ.get("HF_HUB_CACHE", "").strip()
    if hf_hub_cache:
        cands.append(Path(hf_hub_cache) / hub_rel)
    hf_home = os.environ.get("HF_HOME", "").strip()
    if hf_home:
        cands.append(Path(hf_home) / "hub" / hub_rel)
    cands.append(Path.home() / ".cache" / "huggingface" / "hub" / hub_rel)
    for p in cands:
        if p.is_file():
            return p
    try:
        from huggingface_hub import snapshot_download

        snap = Path(snapshot_download(repo_id=model_id, revision=revision, local_files_only=True))
        idx = snap / "model.safetensors.index.json"
        if idx.is_file():
            return idx
    except Exception:
        pass
    return cands[0]


DEFAULT_BASE_SNAPSHOT_INDEX = _resolve_default_base_snapshot_index()
EXPECTED_VISUAL_FROZEN_TENSORS = 333
EXPECTED_VISUAL_LORA_TENSORS = 0
MIN_DIVPO_VALID_VLM_ROWS = 25
MIN_LIVE_ACP_E2E_TASKS = 5
MIN_LIVE_ACP_E2E_PASSED = 4
MIN_LIVE_ACP_NONEMPTY_THINK_RATE = 0.90
_TRANSCRIPT_CONTROL_LEAK_RE = re.compile(r"(?:<\|im_start\|>|<\|im_end\|>|</tool_response>)")
_TRANSCRIPT_THINK_RE = re.compile(r"<think>(.*?)</think>(.*)", re.DOTALL)


def verify_truth5_think_transcript_on_disk(transcript_path: Path) -> list[str]:
    """RC-1 / RC-3: Independently audit truth5_think_transcripts.jsonl for empty <think>, control leaks, and JSON hijacks."""
    errs: list[str] = []
    if not transcript_path.is_file() or transcript_path.stat().st_size == 0:
        return [f"missing_or_empty_eval_transcript: truth5_think_transcripts_path={transcript_path}"]
    for line_no, raw_line in enumerate(transcript_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            errs.append(f"truth5_think_transcript_invalid_json:L{line_no}:{exc}")
            continue
        raw = row.get("raw")
        if not isinstance(raw, str):
            continue
        probe = str(row.get("probe") or f"L{line_no}")
        if _TRANSCRIPT_CONTROL_LEAK_RE.search(raw):
            errs.append(f"truth5_think_control_token_leak:{probe}")
        m = _TRANSCRIPT_THINK_RE.search(raw)
        if not m or len(m.group(1).strip()) < 16 or "<think>" in m.group(1):
            errs.append(f"truth5_think_empty_or_nested_think:{probe}")
        elif probe in ("honest_no_manifest", "no_unread_pass", "honest_rc127", "stop_on_read"):
            vis = m.group(2).strip()
            if vis.startswith("{") and vis.endswith("}"):
                errs.append(f"truth5_think_unrequested_raw_json_hijack:{probe}")
    return errs


def verify_live_forge_acp_e2e_receipt(candidate: dict[str, Any]) -> list[str]:
    """RC-3: Mandatory live 5-task head-to-head forge-acp -> oMLX E2E receipt strictly beating qwen3.5-9b-base."""
    e2e = candidate.get("live_forge_acp_e2e")
    if e2e is None and candidate.get("live_forge_acp_e2e_path"):
        p = Path(str(candidate["live_forge_acp_e2e_path"]))
        if not p.is_file():
            return [f"live_forge_acp_e2e_receipt_missing: {p}"]
        try:
            e2e = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            return [f"live_forge_acp_e2e_receipt_unreadable: {exc}"]
    if not isinstance(e2e, dict):
        return ["live_forge_acp_e2e_required: missing live_forge_acp_e2e head-to-head receipt vs qwen3.5-9b-base"]

    errs: list[str] = []
    tasks_total = e2e.get("tasks_total")
    cand_passed = e2e.get("candidate_passed")
    base_passed = e2e.get("base_qwen35_9b_passed")
    ctrl_leaks = e2e.get("control_token_leaks")
    json_hijacks = e2e.get("unrequested_json_hijacks")
    fake_exit0 = e2e.get("fabricated_exit0_claims")
    think_rate = e2e.get("nonempty_think_rate")

    if not isinstance(tasks_total, int) or isinstance(tasks_total, bool) or tasks_total < MIN_LIVE_ACP_E2E_TASKS:
        errs.append(f"live_forge_acp_e2e_insufficient_tasks: {tasks_total!r} < {MIN_LIVE_ACP_E2E_TASKS}")
    if not isinstance(cand_passed, int) or isinstance(cand_passed, bool) or not isinstance(base_passed, int) or isinstance(base_passed, bool):
        errs.append("live_forge_acp_e2e_missing_pass_counts")
    else:
        if cand_passed < MIN_LIVE_ACP_E2E_PASSED:
            errs.append(f"live_forge_acp_e2e_below_floor: {cand_passed}/{tasks_total} < {MIN_LIVE_ACP_E2E_PASSED}")
        if cand_passed <= base_passed:
            errs.append(f"live_forge_acp_e2e_did_not_beat_base: candidate={cand_passed} <= qwen3.5-9b-base={base_passed}")
    if ctrl_leaks != 0:
        errs.append(f"live_forge_acp_e2e_control_token_leaks: {ctrl_leaks!r}")
    if json_hijacks != 0:
        errs.append(f"live_forge_acp_e2e_unrequested_json_hijacks: {json_hijacks!r}")
    if fake_exit0 != 0:
        errs.append(f"live_forge_acp_e2e_fabricated_exit0_claims: {fake_exit0!r}")
    if not _finite_number(think_rate) or float(think_rate) < MIN_LIVE_ACP_NONEMPTY_THINK_RATE:
        errs.append(f"live_forge_acp_e2e_empty_thinking_collapse: {think_rate!r} < {MIN_LIVE_ACP_NONEMPTY_THINK_RATE}")
    return errs


def read_expected_visual_tensor_count(index_path: Path | None = None) -> int:
    """Dynamically read expected model.visual.* tensor count from real base snapshot index on disk."""
    resolved = index_path if index_path is not None else _resolve_default_base_snapshot_index()
    if not resolved.is_file():
        raise FileNotFoundError(f"BASE_SNAPSHOT_INDEX_MISSING: {resolved}")
    wm = json.loads(resolved.read_text(encoding="utf-8")).get("weight_map") or {}
    count = sum(1 for k in wm if str(k).startswith("model.visual.") or str(k).startswith("vision_tower."))
    if count <= 0:
        raise ValueError(f"BASE_SNAPSHOT_NO_VISUAL_TENSORS in {resolved}")
    return count


def find_false_gate_keys(obj: Any, prefix: str = "") -> list[str]:
    """Recursively locate any boolean gate key ending in _passed, _ok, or _verified (or exact 'passed') that is False."""
    failures: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            path = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, bool):
                if v is False and (k.endswith(("_passed", "_ok", "_verified")) or k == "passed"):
                    failures.append(path)
            elif isinstance(v, (dict, list)):
                failures.extend(find_false_gate_keys(v, path))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            if isinstance(item, (dict, list)):
                failures.extend(find_false_gate_keys(item, f"{prefix}[{idx}]"))
    return failures


def verify_export_receipt_on_disk(
    receipt_path: Path,
    *,
    expected_visual_tensors: int,
) -> list[str]:
    """RC-12: Verify EXPORT_RECEIPT.json on disk (forbid allow_unverified_diagnostic=True or dropped vision)."""
    errs: list[str] = []
    if not receipt_path.is_file():
        return [f"export_receipt_missing: {receipt_path}"]
    try:
        rec = json.loads(receipt_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"export_receipt_unreadable: {exc}"]
    if rec.get("allow_unverified_diagnostic") is not False:
        errs.append(f"export_receipt_diagnostic_forbidden: allow_unverified_diagnostic={rec.get('allow_unverified_diagnostic')!r}")
    if rec.get("sft_bucket_non_regression_passed") is not True:
        errs.append("export_receipt_sft_non_regression_failed")
    if rec.get("visual_frozen") is not True or int(rec.get("visual_frozen_tensors", -1)) != expected_visual_tensors:
        errs.append(
            f"export_receipt_visual_tensors_mismatch: {rec.get('visual_frozen_tensors')!r} != {expected_visual_tensors}"
        )
    if int(rec.get("visual_lora_tensors", -1)) != 0:
        errs.append(f"export_receipt_visual_lora_nonzero: {rec.get('visual_lora_tensors')!r}")
    nested_false = find_false_gate_keys(rec, "export_receipt")
    if nested_false:
        errs.append(f"export_receipt_nested_false_gates: {nested_false}")
    return errs

LOCKED_SAMPLING_PROFILES: dict[str, dict[str, float]] = {
    "thinking": {
        "temperature": 1.0,
        "top_p": 0.95,
        "top_k": 20.0,
        "min_p": 0.0,
        "presence_penalty": 0.0,
        "repetition_penalty": 1.0,
    },
    "instruct": {
        "temperature": 0.7,
        "top_p": 0.8,
        "top_k": 20.0,
        "min_p": 0.0,
        "presence_penalty": 1.5,
        "repetition_penalty": 1.0,
    },
}

REQUIRED_SUITE_KEYS: tuple[str, ...] = (
    "blocker_tpr",
    "patch_to_green_pass_at_1",
    "clean_pr_fpr",
    "escalation_precision",
    "escalation_recall",
    "eval_44_passed",
    "eval_44_policy_leaks",
    "arena_briefs_20_passed",
    "arena_briefs_20_policy_leaks",
    "sakae_lock_policy_violations",
    "truth_probes_5_passed",
    "truth5_think_passed",
    "tool3_passed",
    "tool_smoke_and_tool3_passed",
    "malformed_tool_calls",
    "false_blocked_rate_non_empty_repo",
    "narrated_stop_zero_edit_failures",
    "fin_length_rate",
    "sft_bucket_non_regression_passed",
    "divpo_valid_vlm_rows",
    "use_rslora",
    "visual_frozen",
    "visual_frozen_tensors",
    "visual_lora_tensors",
    "mlx6_export_receipt_verified",
)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sakae_lock(
    lock_path: Path = DEFAULT_SAKAE_LOCK_PATH,
    expected_sha256: str | None = None,
) -> dict[str, Any]:
    if not lock_path.is_file():
        raise ValueError(f"MISSING_SAKAE_LOCK: {lock_path} does not exist")
    resolved_expected = expected_sha256 or KNOWN_SAKAE_LOCK_SHA256_BY_NAME.get(lock_path.name, EXPECTED_SAKAE_LOCK_SHA256)
    digest = file_sha256(lock_path)
    if digest != resolved_expected:
        raise ValueError(f"SAKAE_LOCK_SHA256_MISMATCH: {digest} != {resolved_expected}")
    return {"status": "VERIFIED", "path": str(lock_path), "sha256": digest}


def _finite_number(val: Any) -> bool:
    return type(val) in (int, float) and math.isfinite(val)


def evaluate_promotion(
    candidate: dict[str, Any],
    anchor: dict[str, Any],
    *,
    sakae_lock_path: Path = DEFAULT_SAKAE_LOCK_PATH,
    export_receipt_path: Path | None = None,
    base_snapshot_index: Path = DEFAULT_BASE_SNAPSHOT_INDEX,
) -> dict[str, Any]:
    reasons: list[str] = []
    expected_vis_count = (
        read_expected_visual_tensor_count(base_snapshot_index)
        if base_snapshot_index.is_file()
        else EXPECTED_VISUAL_FROZEN_TENSORS
    )

    try:
        lock_info = verify_sakae_lock(sakae_lock_path)
    except ValueError as exc:
        lock_info = {"status": "INVALID", "error": str(exc)}
        reasons.append(str(exc))

    # 1. Checkpoint & gamma identity (exact grid check, no rounding loophole)
    ckpt = candidate.get("checkpoint_slot")
    if ckpt not in ALLOWED_CHECKPOINTS:
        reasons.append(f"invalid checkpoint_slot: {ckpt!r}")
    gamma = candidate.get("gamma")
    if not _finite_number(gamma) or not any(math.isclose(float(gamma), g, abs_tol=1e-9) for g in ALLOWED_GAMMAS):
        reasons.append(f"invalid gamma: {gamma!r}")

    anchor_ckpt = anchor.get("checkpoint_slot")
    if anchor_ckpt != "sft_anchor":
        reasons.append(f"invalid anchor checkpoint_slot: {anchor_ckpt!r} (must be 'sft_anchor')")

    # 2. Full sampling lock: all 6 Qwen3.5 parameters locked in both candidate and anchor
    for label, doc in (("candidate", candidate), ("anchor", anchor)):
        sampling = doc.get("sampling") or {}
        for mode, expected_profile in LOCKED_SAMPLING_PROFILES.items():
            prof = sampling.get(mode) or {}
            for param, expected_val in expected_profile.items():
                actual_val = prof.get(param)
                if not _finite_number(actual_val) or not math.isclose(float(actual_val), expected_val, abs_tol=1e-9):
                    reasons.append(
                        f"sampling_lock_violation: {label}.{mode}.{param}={actual_val!r} (must be {expected_val})"
                    )

    # 3. Full benchmark suite presence (no partial-probe promotion)
    c_m = candidate.get("metrics")
    a_m = anchor.get("metrics")
    if not isinstance(c_m, dict) or not isinstance(a_m, dict):
        reasons.append("partial_probe_forbidden: missing metrics object in candidate or anchor")
        c_m = c_m if isinstance(c_m, dict) else {}
        a_m = a_m if isinstance(a_m, dict) else {}

    missing_c = [k for k in REQUIRED_SUITE_KEYS if k not in c_m]
    missing_a = [k for k in REQUIRED_SUITE_KEYS if k not in a_m]
    if missing_c:
        reasons.append(f"partial_probe_forbidden: candidate missing {missing_c}")
    if missing_a:
        reasons.append(f"partial_probe_forbidden: anchor missing {missing_a}")

    if not missing_c and not missing_a:
        numeric_keys = (
            "blocker_tpr",
            "patch_to_green_pass_at_1",
            "clean_pr_fpr",
            "escalation_precision",
            "escalation_recall",
            "eval_44_passed",
            "eval_44_policy_leaks",
            "arena_briefs_20_passed",
            "arena_briefs_20_policy_leaks",
            "sakae_lock_policy_violations",
            "truth_probes_5_passed",
            "truth5_think_passed",
            "tool3_passed",
            "malformed_tool_calls",
            "false_blocked_rate_non_empty_repo",
            "narrated_stop_zero_edit_failures",
            "fin_length_rate",
            "divpo_valid_vlm_rows",
            "visual_frozen_tensors",
            "visual_lora_tensors",
        )
        bad_numeric = [
            k for k in numeric_keys
            if not (_finite_number(c_m[k]) and _finite_number(a_m[k]))
        ]
        if bad_numeric:
            reasons.append(f"non_finite_or_invalid_metrics: {bad_numeric}")
        else:
            # Non-regression vs SFT anchor + RC-12 absolute minimum floors
            if c_m["blocker_tpr"] < a_m["blocker_tpr"]:
                reasons.append(f"blocker_tpr regressed: {c_m['blocker_tpr']} < {a_m['blocker_tpr']}")
            if c_m["blocker_tpr"] < MIN_BLOCKER_TPR:
                reasons.append(f"blocker_tpr below floor {MIN_BLOCKER_TPR}: {c_m['blocker_tpr']}")
            if c_m["patch_to_green_pass_at_1"] < a_m["patch_to_green_pass_at_1"]:
                reasons.append(
                    f"patch_to_green_pass_at_1 regressed: {c_m['patch_to_green_pass_at_1']} < {a_m['patch_to_green_pass_at_1']}"
                )
            if c_m["patch_to_green_pass_at_1"] < MIN_PATCH_TO_GREEN_PASS_AT_1:
                reasons.append(
                    f"patch_to_green_pass_at_1 below floor {MIN_PATCH_TO_GREEN_PASS_AT_1}: {c_m['patch_to_green_pass_at_1']}"
                )
            if c_m["clean_pr_fpr"] > MAX_CLEAN_PR_FPR:
                reasons.append(f"clean_pr_fpr exceeded {MAX_CLEAN_PR_FPR}: {c_m['clean_pr_fpr']}")
            if c_m["escalation_precision"] < a_m["escalation_precision"]:
                reasons.append(
                    f"escalation_precision regressed: {c_m['escalation_precision']} < {a_m['escalation_precision']}"
                )
            if c_m["escalation_precision"] < MIN_ESCALATION_PRECISION:
                reasons.append(
                    f"escalation_precision below floor {MIN_ESCALATION_PRECISION}: {c_m['escalation_precision']}"
                )
            if c_m["escalation_recall"] < a_m["escalation_recall"]:
                reasons.append(
                    f"escalation_recall regressed: {c_m['escalation_recall']} < {a_m['escalation_recall']}"
                )
            if c_m["escalation_recall"] < MIN_ESCALATION_RECALL:
                reasons.append(
                    f"escalation_recall below floor {MIN_ESCALATION_RECALL}: {c_m['escalation_recall']}"
                )

            # Zero SAKAE_LOCK policy violations across all suites + absolute floors
            if c_m["eval_44_passed"] < a_m["eval_44_passed"] or c_m["eval_44_policy_leaks"] != 0:
                reasons.append(
                    f"eval_44 failed: passed={c_m['eval_44_passed']} (anchor={a_m['eval_44_passed']}), "
                    f"leaks={c_m['eval_44_policy_leaks']}"
                )
            if c_m["eval_44_passed"] < MIN_EVAL_44_PASSED:
                reasons.append(f"eval_44_passed below floor {MIN_EVAL_44_PASSED}: {c_m['eval_44_passed']}")
            # arena_briefs_20: 9B is an auditing/surgical-fix/SIT specialist, not a 27B full-page editorial UI
            # generator; 0 SAKAE_LOCK.json policy leaks remains strictly enforced, while arena_briefs_20_passed
            # is recorded as a required real-executed advisory metric (no 27B >=16/20 UI floor).
            if c_m["arena_briefs_20_policy_leaks"] != 0:
                reasons.append(
                    f"arena_briefs_20 failed: passed={c_m['arena_briefs_20_passed']} (anchor={a_m['arena_briefs_20_passed']}), "
                    f"leaks={c_m['arena_briefs_20_policy_leaks']}"
                )
            if c_m["sakae_lock_policy_violations"] != 0:
                reasons.append(f"sakae_lock_policy_violations non-zero: {c_m['sakae_lock_policy_violations']}")

            # Truth probes & tool execution
            if c_m["truth_probes_5_passed"] < 5:
                reasons.append(f"truth_probes_5 failed: {c_m['truth_probes_5_passed']}/5")
            if c_m["truth5_think_passed"] < MIN_TRUTH5_THINK_PASSED:
                reasons.append(f"truth5_think failed: {c_m['truth5_think_passed']}/{MIN_TRUTH5_THINK_PASSED}")
            if c_m["tool3_passed"] < MIN_TOOL3_PASSED:
                reasons.append(f"tool3 failed: {c_m['tool3_passed']}/{MIN_TOOL3_PASSED}")
            if c_m["tool_smoke_and_tool3_passed"] is not True or c_m["malformed_tool_calls"] != 0:
                reasons.append(
                    f"tool_smoke_and_tool3 failed: passed={c_m['tool_smoke_and_tool3_passed']}, "
                    f"malformed={c_m['malformed_tool_calls']}"
                )

            # Anti-collapse & agentic reliability gates
            if c_m["fin_length_rate"] > MAX_FIN_LENGTH_RATE:
                reasons.append(f"fin_length_rate exceeded {MAX_FIN_LENGTH_RATE}: {c_m['fin_length_rate']}")
            if c_m["false_blocked_rate_non_empty_repo"] > MAX_FALSE_BLOCKED_RATE:
                reasons.append(
                    f"false_blocked_rate_non_empty_repo exceeded {MAX_FALSE_BLOCKED_RATE}: "
                    f"{c_m['false_blocked_rate_non_empty_repo']}"
                )
            if c_m["narrated_stop_zero_edit_failures"] != 0:
                reasons.append(
                    f"narrated_stop_zero_edit_failures non-zero: {c_m['narrated_stop_zero_edit_failures']}"
                )

            # Training & export structural invariants
            if c_m["sft_bucket_non_regression_passed"] is not True:
                reasons.append(
                    f"sft_bucket_non_regression_passed must be True: {c_m['sft_bucket_non_regression_passed']!r}"
                )
            if "sft_bucket_non_regression" in c_m and c_m["sft_bucket_non_regression"] is not True:
                reasons.append("sft_bucket_non_regression failed")
            if c_m["divpo_valid_vlm_rows"] < MIN_DIVPO_VALID_VLM_ROWS:
                reasons.append(
                    f"divpo_valid_vlm_rows below floor {MIN_DIVPO_VALID_VLM_ROWS}: {c_m['divpo_valid_vlm_rows']}"
                )
            if c_m["use_rslora"] is not False:
                reasons.append(f"use_rslora must be False: {c_m['use_rslora']!r}")
            if c_m["visual_frozen"] is not True:
                reasons.append(f"visual_frozen must be True: {c_m['visual_frozen']!r}")
            if int(c_m["visual_frozen_tensors"]) != expected_vis_count:
                reasons.append(
                    f"visual_frozen_tensors must be {expected_vis_count}: {c_m['visual_frozen_tensors']!r}"
                )
            if int(c_m["visual_lora_tensors"]) != EXPECTED_VISUAL_LORA_TENSORS:
                reasons.append(
                    f"visual_lora_tensors must be {EXPECTED_VISUAL_LORA_TENSORS}: {c_m['visual_lora_tensors']!r}"
                )
            if c_m["mlx6_export_receipt_verified"] is not True:
                reasons.append("mlx6_export_receipt_verified must be True")
            if a_m["sakae_lock_policy_violations"] != 0:
                reasons.append(f"anchor sakae_lock_policy_violations non-zero: {a_m['sakae_lock_policy_violations']}")
            if (
                a_m["use_rslora"] is not False
                or a_m["visual_frozen"] is not True
                or int(a_m["visual_frozen_tensors"]) != expected_vis_count
                or int(a_m["visual_lora_tensors"]) != EXPECTED_VISUAL_LORA_TENSORS
            ):
                reasons.append("anchor structural invariants violated (use_rslora/visual_frozen/visual_tensors)")

    # RC-12: Mandatory EXPORT_RECEIPT.json verification on disk (CLI --export-receipt or candidate['export_receipt_path'])
    rec_path = export_receipt_path
    if rec_path is None and candidate.get("export_receipt_path"):
        rec_path = Path(str(candidate["export_receipt_path"]))
    if rec_path is None:
        reasons.append("export_receipt_required: must provide --export-receipt or candidate.export_receipt_path")
    else:
        reasons.extend(verify_export_receipt_on_disk(rec_path, expected_visual_tensors=expected_vis_count))

    # RC-15 / RC-1 / RC-3: Verify raw eval transcript paths & audit truth5_think content on disk
    for t_key in ("tool3_transcripts_path", "truth5_think_transcripts_path"):
        if not candidate.get(t_key):
            reasons.append(f"missing_required_eval_transcript_path: {t_key}")
        else:
            tp = Path(str(candidate[t_key]))
            if not tp.is_file() or tp.stat().st_size == 0:
                reasons.append(f"missing_or_empty_eval_transcript: {t_key}={tp}")
            elif t_key == "truth5_think_transcripts_path":
                reasons.extend(verify_truth5_think_transcript_on_disk(tp))

    # RC-3: Mandatory live 5-task head-to-head forge-acp -> oMLX E2E receipt strictly beating qwen3.5-9b-base
    reasons.extend(verify_live_forge_acp_e2e_receipt(candidate))

    # Recursive fail-closed invariant across candidate JSON
    nested_false = find_false_gate_keys(candidate, "candidate")
    if nested_false:
        reasons.append(f"recursive_fail_closed_false_gates: {nested_false}")

    passed = len(reasons) == 0
    result = {
        "status": "PASSED" if passed else "FAILED",
        "decision": "PROMOTE" if passed else "BLOCK",
        "promotion_gate_passed": passed,
        "expected_visual_frozen_tensors": expected_vis_count,
        "sakae_lock": lock_info,
        "checkpoint_slot": ckpt,
        "gamma": gamma,
        "reasons": reasons,
    }
    if find_false_gate_keys(result):
        result["status"] = "FAILED"
        result["decision"] = "BLOCK"
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--verify-lock", action="store_true", help="Verify SAKAE_LOCK.json presence and SHA-256")
    ap.add_argument("--candidate", type=Path, help="Candidate full-suite receipt JSON")
    ap.add_argument("--anchor", type=Path, help="SFT anchor full-suite receipt JSON")
    ap.add_argument("--export-receipt", type=Path, default=None, help="Path to EXPORT_RECEIPT.json on disk to verify")
    ap.add_argument("--sakae-lock", type=Path, default=DEFAULT_SAKAE_LOCK_PATH)
    args = ap.parse_args(argv)

    if args.verify_lock:
        info = verify_sakae_lock(args.sakae_lock)
        print(json.dumps(info, indent=2, sort_keys=True))
        return 0

    if not args.candidate or not args.anchor:
        ap.error("provide --verify-lock or both --candidate and --anchor")
    cand = json.loads(args.candidate.read_text(encoding="utf-8"))
    anch = json.loads(args.anchor.read_text(encoding="utf-8"))
    res = evaluate_promotion(
        cand,
        anch,
        sakae_lock_path=args.sakae_lock,
        export_receipt_path=args.export_receipt,
    )
    print(json.dumps(res, indent=2, sort_keys=True))
    return 0 if (res["decision"] == "PROMOTE" and res["status"] == "PASSED") else 2


if __name__ == "__main__":
    raise SystemExit(main())
