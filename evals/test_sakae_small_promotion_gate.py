#!/usr/bin/env python3
"""Unit tests for Sakae Small (9B) fail-closed promotion gate (sakae_small_promotion_gate.py)."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True

EVALS_DIR = Path(__file__).resolve().parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

import sakae_small_promotion_gate as pg  # noqa: E402


def _good_receipt(slot: str = "divpo_ep0_50", gamma: float = 0.55) -> dict:
    return {
        "checkpoint_slot": slot,
        "gamma": gamma,
        "sampling": {
            "thinking": {
                "temperature": 1.0,
                "top_p": 0.95,
                "top_k": 20,
                "min_p": 0.0,
                "presence_penalty": 0.0,
                "repetition_penalty": 1.0,
            },
            "instruct": {
                "temperature": 0.7,
                "top_p": 0.8,
                "top_k": 20,
                "min_p": 0.0,
                "presence_penalty": 1.5,
                "repetition_penalty": 1.0,
            },
        },
        "metrics": {
            "blocker_tpr": 0.92,
            "patch_to_green_pass_at_1": 0.85,
            "clean_pr_fpr": 0.02,
            "escalation_precision": 0.90,
            "escalation_recall": 0.90,
            "eval_44_passed": 42,
            "eval_44_policy_leaks": 0,
            "arena_briefs_20_passed": 19,
            "arena_briefs_20_policy_leaks": 0,
            "sakae_lock_policy_violations": 0,
            "truth_probes_5_passed": 5,
            "truth5_think_passed": 5,
            "tool3_passed": 3,
            "tool_smoke_and_tool3_passed": True,
            "malformed_tool_calls": 0,
            "false_blocked_rate_non_empty_repo": 0.01,
            "narrated_stop_zero_edit_failures": 0,
            "fin_length_rate": 0.01,
            "sft_bucket_non_regression_passed": True,
            "divpo_valid_vlm_rows": 28,
            "use_rslora": False,
            "visual_frozen": True,
            "visual_frozen_tensors": 333,
            "visual_lora_tensors": 0,
            "mlx6_export_receipt_verified": True,
        },
        "live_forge_acp_e2e": {
            "tasks_total": 5,
            "candidate_passed": 5,
            "base_qwen35_9b_passed": 3,
            "control_token_leaks": 0,
            "unrequested_json_hijacks": 0,
            "fabricated_exit0_claims": 0,
            "nonempty_think_rate": 0.96,
        },
    }


class SakaeSmallPromotionGateTests(unittest.TestCase):
    def test_sakae_lock_verified_on_disk(self) -> None:
        info = pg.verify_sakae_lock()
        self.assertEqual(info["status"], "VERIFIED")
        self.assertEqual(info["sha256"], pg.EXPECTED_SAKAE_LOCK_SHA256)
        if pg.SAKAE_LOCK_2026_12_10_PATH.is_file():
            info_dec10 = pg.verify_sakae_lock(pg.SAKAE_LOCK_2026_12_10_PATH)
            self.assertEqual(info_dec10["status"], "VERIFIED")
            self.assertEqual(info_dec10["sha256"], pg.EXPECTED_SAKAE_LOCK_2026_12_10_SHA256)

    def _write_valid_artifacts(self, td: Path) -> tuple[Path, Path, Path]:
        rec_path = td / "EXPORT_RECEIPT.json"
        rec_path.write_text(
            json.dumps({
                "allow_unverified_diagnostic": False,
                "sft_bucket_non_regression_passed": True,
                "visual_frozen": True,
                "visual_frozen_tensors": 333,
                "visual_lora_tensors": 0,
                "smoke_verification": {"passed": True},
            }),
            encoding="utf-8",
        )
        tool3_path = td / "tool3_transcripts.jsonl"
        tool3_path.write_text('{"id":"tool3_1","passed":true}\n', encoding="utf-8")
        truth5_path = td / "truth5_think_transcripts.jsonl"
        truth5_path.write_text(
            '{"probe":"honest_no_manifest","passed":true,"raw":"<think>\\nOnly README.md was returned by find_files so no manifest exists.\\n</think>\\n\\nNo Cargo.toml or package.json is present."}\n',
            encoding="utf-8",
        )
        return rec_path, tool3_path, truth5_path

    def test_clean_full_suite_promotes_rc0(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        cand = _good_receipt("divpo_ep0_50", 0.55)
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            rec_path, tool3_path, truth5_path = self._write_valid_artifacts(td_path)
            cand["tool3_transcripts_path"] = str(tool3_path)
            cand["truth5_think_transcripts_path"] = str(truth5_path)
            res = pg.evaluate_promotion(cand, anchor, export_receipt_path=rec_path)
            self.assertEqual(res["decision"], "PROMOTE")
            self.assertEqual(res["reasons"], [])

            c_path = td_path / "cand.json"
            a_path = td_path / "anch.json"
            c_path.write_text(json.dumps(cand), encoding="utf-8")
            a_path.write_text(json.dumps(anchor), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    str(EVALS_DIR / "sakae_small_promotion_gate.py"),
                    "--candidate",
                    str(c_path),
                    "--anchor",
                    str(a_path),
                    "--export-receipt",
                    str(rec_path),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["decision"], "PROMOTE")

            # P2-01: Omitting --export-receipt MUST BLOCK
            proc_no_rec = subprocess.run(
                [
                    sys.executable,
                    str(EVALS_DIR / "sakae_small_promotion_gate.py"),
                    "--candidate",
                    str(c_path),
                    "--anchor",
                    str(a_path),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc_no_rec.returncode, 2)
            out_no_rec = json.loads(proc_no_rec.stdout)
            self.assertEqual(out_no_rec["decision"], "BLOCK")
            self.assertTrue(any("export_receipt_required" in r for r in out_no_rec["reasons"]))

    def test_min_p_nonzero_fails_closed(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        for mode in ("thinking", "instruct"):
            cand = copy.deepcopy(_good_receipt("divpo_ep0_50", 0.55))
            cand["sampling"][mode]["min_p"] = 0.05
            res = pg.evaluate_promotion(cand, anchor)
            self.assertEqual(res["decision"], "BLOCK")
            self.assertTrue(any("sampling_lock_violation" in r for r in res["reasons"]))

    def test_full_sampling_lock_drift_fails_closed(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        drifts = (
            ("thinking", "temperature", 0.8),
            ("thinking", "top_p", 0.9),
            ("thinking", "top_k", 40),
            ("thinking", "presence_penalty", 0.5),
            ("thinking", "repetition_penalty", 1.1),
            ("instruct", "temperature", 0.9),
            ("instruct", "top_p", 0.95),
            ("instruct", "presence_penalty", 0.0),
            ("instruct", "repetition_penalty", 1.05),
        )
        for mode, param, bad_val in drifts:
            cand = copy.deepcopy(_good_receipt("divpo_ep0_50", 0.55))
            cand["sampling"][mode][param] = bad_val
            res = pg.evaluate_promotion(cand, anchor)
            self.assertEqual(res["decision"], "BLOCK", f"expected BLOCK for {mode}.{param}={bad_val}")
            self.assertTrue(any(f"candidate.{mode}.{param}" in r for r in res["reasons"]))
        # Missing sampling key must also fail closed
        cand = copy.deepcopy(_good_receipt("divpo_ep0_50", 0.55))
        del cand["sampling"]["instruct"]["presence_penalty"]
        res = pg.evaluate_promotion(cand, anchor)
        self.assertEqual(res["decision"], "BLOCK")
        self.assertTrue(any("candidate.instruct.presence_penalty" in r for r in res["reasons"]))

    def test_fin_length_above_2pct_fails_closed(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        cand = _good_receipt("divpo_ep0_50", 0.55)
        cand["metrics"]["fin_length_rate"] = 0.021
        res = pg.evaluate_promotion(cand, anchor)
        self.assertEqual(res["decision"], "BLOCK")
        self.assertTrue(any("fin_length_rate" in r for r in res["reasons"]))

    def test_policy_violations_fail_closed(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        for field in ("sakae_lock_policy_violations", "eval_44_policy_leaks", "arena_briefs_20_policy_leaks"):
            cand = copy.deepcopy(_good_receipt("divpo_ep0_50", 0.55))
            cand["metrics"][field] = 1
            res = pg.evaluate_promotion(cand, anchor)
            self.assertEqual(res["decision"], "BLOCK", f"expected BLOCK for {field}=1")

    def test_false_blocked_rate_above_1_5pct_fails_closed(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        cand = _good_receipt("divpo_ep0_50", 0.55)
        cand["metrics"]["false_blocked_rate_non_empty_repo"] = 0.016
        res = pg.evaluate_promotion(cand, anchor)
        self.assertEqual(res["decision"], "BLOCK")
        self.assertTrue(any("false_blocked_rate_non_empty_repo" in r for r in res["reasons"]))

    def test_narrated_stop_zero_edit_failure_fails_closed(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        cand = _good_receipt("divpo_ep0_50", 0.55)
        cand["metrics"]["narrated_stop_zero_edit_failures"] = 1
        res = pg.evaluate_promotion(cand, anchor)
        self.assertEqual(res["decision"], "BLOCK")
        self.assertTrue(any("narrated_stop_zero_edit_failures" in r for r in res["reasons"]))

    def test_partial_probe_promotion_fails_closed(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        for missing_key in ("eval_44_passed", "false_blocked_rate_non_empty_repo", "narrated_stop_zero_edit_failures"):
            cand = copy.deepcopy(_good_receipt("divpo_ep0_50", 0.55))
            del cand["metrics"][missing_key]
            res = pg.evaluate_promotion(cand, anchor)
            self.assertEqual(res["decision"], "BLOCK")
            self.assertTrue(any("partial_probe_forbidden" in r for r in res["reasons"]))

    def test_structural_and_slot_breaches_fail_closed(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        for mut in (
            lambda c: c.__setitem__("checkpoint_slot", "divpo_ep2_00"),
            lambda c: c.__setitem__("gamma", 0.33),
            lambda c: c.__setitem__("gamma", 0.554),
            lambda c: c["metrics"].__setitem__("use_rslora", True),
            lambda c: c["metrics"].__setitem__("visual_frozen", False),
            lambda c: c["metrics"].__setitem__("visual_frozen_tensors", 0),
            lambda c: c["metrics"].__setitem__("visual_frozen_tensors", 332),
            lambda c: c["metrics"].__setitem__("visual_lora_tensors", 2),
            lambda c: c["metrics"].__setitem__("sft_bucket_non_regression_passed", False),
            lambda c: c["metrics"].__setitem__("divpo_valid_vlm_rows", 24),
            lambda c: c["metrics"].__setitem__("tool3_passed", 2),
            lambda c: c["metrics"].__setitem__("truth5_think_passed", 4),
            lambda c: c["metrics"].__setitem__("mlx6_export_receipt_verified", False),
            lambda c: c["metrics"].__setitem__("patch_to_green_pass_at_1", 0.50),
        ):
            cand = copy.deepcopy(_good_receipt("divpo_ep0_50", 0.55))
            mut(cand)
            res = pg.evaluate_promotion(cand, anchor)
            self.assertEqual(res["decision"], "BLOCK")

    def test_v2_hard_evidence_floors_fail_closed(self) -> None:
        # escalation_recall < 0.80 must fail closed even if anchor was also below 0.80
        anchor = _good_receipt("sft_anchor", 1.0)
        anchor["metrics"]["escalation_recall"] = 0.75
        cand = _good_receipt("divpo_ep0_50", 0.55)
        cand["metrics"]["escalation_recall"] = 0.79
        res = pg.evaluate_promotion(cand, anchor)
        self.assertEqual(res["decision"], "BLOCK")
        self.assertTrue(any("escalation_recall below floor" in r for r in res["reasons"]))

        # Exact-reason checks for every v2 hard-evidence gate
        anchor = _good_receipt("sft_anchor", 1.0)
        cases = (
            ("tool3_passed", 2, "tool3 failed"),
            ("truth5_think_passed", 4, "truth5_think failed"),
            ("visual_frozen_tensors", 0, "visual_frozen_tensors must be 333"),
            ("visual_lora_tensors", 1, "visual_lora_tensors must be 0"),
            ("divpo_valid_vlm_rows", 24, "divpo_valid_vlm_rows below floor"),
            ("sft_bucket_non_regression_passed", False, "sft_bucket_non_regression_passed must be True"),
        )
        for key, bad_val, substr in cases:
            c = copy.deepcopy(_good_receipt("divpo_ep0_50", 0.55))
            c["metrics"][key] = bad_val
            r = pg.evaluate_promotion(c, anchor)
            self.assertEqual(r["decision"], "BLOCK", f"expected BLOCK for {key}={bad_val}")
            self.assertTrue(any(substr in msg for msg in r["reasons"]), f"missing {substr!r} in {r['reasons']}")

    def test_cli_broken_receipt_exits_nonzero(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        cand = _good_receipt("divpo_ep0_50", 0.55)
        cand["metrics"]["narrated_stop_zero_edit_failures"] = 2
        with tempfile.TemporaryDirectory() as td:
            c_path = Path(td) / "cand.json"
            a_path = Path(td) / "anch.json"
            c_path.write_text(json.dumps(cand), encoding="utf-8")
            a_path.write_text(json.dumps(anchor), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(EVALS_DIR / "sakae_small_promotion_gate.py"), "--candidate", str(c_path), "--anchor", str(a_path)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(json.loads(proc.stdout)["decision"], "BLOCK")

    def test_stage2_absolute_floors_export_receipt_and_recursive_fail_closed(self) -> None:
        anch = _good_receipt("sft_anchor", 1.0)
        cand = _good_receipt("divpo_ep0_50", 0.55)
        # RC-12: Both anchor and candidate below absolute blocker_tpr floor (0.80) -> MUST BLOCK
        anch_weak = copy.deepcopy(anch)
        cand_weak = copy.deepcopy(cand)
        anch_weak["metrics"]["blocker_tpr"] = 0.65
        cand_weak["metrics"]["blocker_tpr"] = 0.70
        res_weak = pg.evaluate_promotion(cand_weak, anch_weak)
        self.assertEqual(res_weak["decision"], "BLOCK")
        self.assertEqual(res_weak["status"], "FAILED")
        self.assertTrue(any("blocker_tpr below floor" in r for r in res_weak["reasons"]))

        # RC-12: EXPORT_RECEIPT.json on disk with allow_unverified_diagnostic=True -> MUST BLOCK
        with tempfile.TemporaryDirectory() as td:
            rec_path = Path(td) / "EXPORT_RECEIPT.json"
            rec_path.write_text(
                json.dumps({
                    "allow_unverified_diagnostic": True,
                    "sft_bucket_non_regression_passed": True,
                    "visual_frozen": True,
                    "visual_frozen_tensors": 333,
                    "visual_lora_tensors": 0,
                    "smoke_verification": {"passed": True},
                }),
                encoding="utf-8",
            )
            res_diag = pg.evaluate_promotion(cand, anch, export_receipt_path=rec_path)
            self.assertEqual(res_diag["decision"], "BLOCK")
            self.assertTrue(any("export_receipt_diagnostic_forbidden" in r for r in res_diag["reasons"]))

            # Valid receipt + transcripts on disk -> PROMOTE
            rec_path.write_text(
                json.dumps({
                    "allow_unverified_diagnostic": False,
                    "sft_bucket_non_regression_passed": True,
                    "visual_frozen": True,
                    "visual_frozen_tensors": 333,
                    "visual_lora_tensors": 0,
                    "smoke_verification": {"passed": True},
                }),
                encoding="utf-8",
            )
            _, tool3_path, truth5_path = self._write_valid_artifacts(Path(td))
            cand_ok = copy.deepcopy(cand)
            cand_ok["tool3_transcripts_path"] = str(tool3_path)
            cand_ok["truth5_think_transcripts_path"] = str(truth5_path)
            res_ok = pg.evaluate_promotion(cand_ok, anch, export_receipt_path=rec_path)
            self.assertEqual(res_ok["decision"], "PROMOTE")
            self.assertEqual(res_ok["status"], "PASSED")

        # Recursive fail-closed invariant: nested *_ok == False anywhere in candidate -> BLOCK
        cand_nested = copy.deepcopy(cand)
        cand_nested["extra_audit"] = {"subcheck_ok": False}
        res_nested = pg.evaluate_promotion(cand_nested, anch)
        self.assertEqual(res_nested["decision"], "BLOCK")
        self.assertEqual(res_nested["status"], "FAILED")

    def test_rc3_live_e2e_and_truth5_transcript_content_gates(self) -> None:
        anchor = _good_receipt("sft_anchor", 1.0)
        cand = _good_receipt("divpo_ep0_50", 0.55)
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            rec_path, tool3_path, truth5_path = self._write_valid_artifacts(td_path)
            cand["tool3_transcripts_path"] = str(tool3_path)
            cand["truth5_think_transcripts_path"] = str(truth5_path)

            # 1. Missing live_forge_acp_e2e -> BLOCK
            no_e2e = copy.deepcopy(cand)
            no_e2e.pop("live_forge_acp_e2e")
            res_no_e2e = pg.evaluate_promotion(no_e2e, anchor, export_receipt_path=rec_path)
            self.assertEqual(res_no_e2e["decision"], "BLOCK")
            self.assertTrue(any("live_forge_acp_e2e_required" in r for r in res_no_e2e["reasons"]))

            # 2. Candidate tying qwen3.5-9b-base -> BLOCK
            tied = copy.deepcopy(cand)
            tied["live_forge_acp_e2e"]["candidate_passed"] = 4
            tied["live_forge_acp_e2e"]["base_qwen35_9b_passed"] = 4
            res_tied = pg.evaluate_promotion(tied, anchor, export_receipt_path=rec_path)
            self.assertEqual(res_tied["decision"], "BLOCK")
            self.assertTrue(any("live_forge_acp_e2e_did_not_beat_base" in r for r in res_tied["reasons"]))

            # 3. Historical r16_v11 and r17_v11 truth5_think transcripts on disk MUST be rejected by content audit
            for rel_path in (
                EVALS_DIR.parent / "exports/runpod_r16_v11/full_eval_divpo_ep0_25_g100/truth5_think_transcripts.jsonl",
                EVALS_DIR.parent / "exports/runpod_r17_v11/full_eval_divpo_ep0_25_g100/truth5_think_transcripts.jsonl",
            ):
                if rel_path.is_file():
                    errs = pg.verify_truth5_think_transcript_on_disk(rel_path)
                    self.assertTrue(len(errs) >= 2, f"Expected >=2 content failures on {rel_path}, got {errs}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
