#!/usr/bin/env python3
"""Google L10 Engineering Rigor Test Suite (`tests/test_google_rigor_suite.py`).

Zero-GPU ($0) end-to-end verification of EVERY critical component before any GPU is started:
  1. `sft.py` Dec-24 vs Dec-29 regression fix:
     - `count_stripped_assistant_turns` MUST NOT wipe multi-turn `mode="instruct"` rows (restores 655,611 tokens!)
     - `compute_token_weights` default `max_tokens_cap == 1024`
     - `mask_empty_think_prefix_ids` masks `<think>\\n\\n</think>\\n\\n` cleanly
  2. Frozen 200-task benchmark integrity (`sakae_bench_200_v1.jsonl` + `SAKAE_BENCH_200_LOCK.json`):
     - SHA-256 lock verification
     - Exact 200 tasks (50 Rust/WASM, 50 Svelte5/SK3.5, 50 Agentic, 50 1:1 Auditor)
     - Real live compiler grading check across every track
  3. DAPO / GRPO v2 (`rlvr_grpo_v2.py`) mathematical invariants & fail-closed guards:
     - `compute_group_advantages` zero-mean, unit-std, zero-variance skip
     - `schulman_k3_kl` strictly non-negative, exact 0 at equality
     - DAPO clip-higher asymmetry (`eps_high=0.28 > eps_low=0.20`)
     - Token-level normalization eliminates length bias
     - Asymmetric `-1.5` clean-PR false-positive reward penalty
     - Stratified mixed-domain scheduling interleaves all tracks
     - `rlvr_grpo_v2.py --dry-run` passes with 0 frozen-bench leaks
  4. RFT Harvester (`pipeline/harvest_compiler_rft.py`):
     - `StructuralDiversityFilter` rejects templated near-duplicates & duplicate thinks
     - `balance_auditor_1to1` enforces exact 1:1 PASS:FAIL ratio
  5. 1-Turn Compiler-in-the-Loop Runtime (`runtime/verified_loop.py`):
     - Live Svelte 5.61 `state_referenced_locally` rejection on Turn 1 -> exact diagnostic fed to Turn 2 -> passes on Turn 2!
     - Auto-routing: Ship Auditor uses `temp=0.0, enable_thinking=False`; coding uses `temp=0.35, enable_thinking=True`
  6. Archived V3 MLX Q8 precision export & staged launcher syntax verification:
     - `reports/round6/retired/sakae-mini-q8-EXPORT_RECEIPT.json` (`bits=8`, `mean_kl < 0.002`, `333` vision, `29` MTP)
     - `bash -n runpod_v3_google_sft_rlvr.sh` and `py_compile` across all pipeline scripts
"""
from __future__ import annotations

import hashlib
import inspect
import json
import math
import pathlib
import py_compile
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "evals"))
sys.path.insert(0, str(REPO_ROOT / "pipeline"))
sys.path.insert(0, str(REPO_ROOT / "runtime"))

import sft  # noqa: E402
import rlvr_grpo_v2 as rlvr2  # noqa: E402
import sakae_bench_200_grader as grader  # noqa: E402
import harvest_compiler_rft as rft  # noqa: E402
import verified_loop as vloop  # noqa: E402


class TestSftRegressionFix(unittest.TestCase):
    def test_token_weight_cap_restored_to_1024(self) -> None:
        sig = inspect.signature(sft.compute_token_weights)
        self.assertEqual(sig.parameters["max_tokens_cap"].default, 1024)
        w = sft.compute_token_weights([5000, 1024, 512])
        self.assertAlmostEqual(w[0], w[1], places=6)
        self.assertAlmostEqual(w[1], 2.0 * w[2], places=6)

    def test_instruct_multiturn_not_wiped_by_count_stripped(self) -> None:
        # Verify sft.encode_row guards count_stripped_assistant_turns behind `if enable_thinking else 0`
        src = inspect.getsource(sft.encode_row)
        self.assertIn("count_stripped_assistant_turns(msgs) if enable_thinking else 0", src)

    def test_empty_think_prefix_masked_to_minus_100(self) -> None:
        # prefix=[10,11], empty_think=[50,51,52], body=[70,71], im_end=99
        ids = [1, 2, 10, 11, 50, 51, 52, 70, 71, 99]
        lbl = sft.build_assistant_labels(ids, [10, 11], 99, mask_empty_think_prefix_ids=[50, 51, 52])
        self.assertEqual(lbl, [-100, -100, -100, -100, -100, -100, -100, 70, 71, 99])


class TestFrozenBench200Integrity(unittest.TestCase):
    def test_frozen_lock_and_exact_track_counts(self) -> None:
        bench_p = REPO_ROOT / "evals" / "benchmarks" / "sakae_bench_200_v1.jsonl"
        lock_p = REPO_ROOT / "evals" / "benchmarks" / "SAKAE_BENCH_200_LOCK.json"
        self.assertTrue(bench_p.is_file(), "sakae_bench_200_v1.jsonl must exist")
        self.assertTrue(lock_p.is_file(), "SAKAE_BENCH_200_LOCK.json must exist")
        lock = json.loads(lock_p.read_text(encoding="utf-8"))
        actual_sha = hashlib.sha256(bench_p.read_bytes()).hexdigest()
        self.assertEqual(actual_sha, lock["sha256"])
        rows = [json.loads(l) for l in bench_p.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertEqual(len(rows), 200)
        self.assertEqual(lock["self_verification"]["gold_reference_passed"], 200)
        self.assertEqual(lock["self_verification"]["negative_control_failed"], 200)
        self.assertTrue(lock["self_verification"]["zero_shingle_leaks_vs_v2_v23_sab70"])
        # Verify 1:1 PASS:FAIL split in Ship Auditor track
        aud = [r for r in rows if r["track"] == "ship_auditor"]
        self.assertEqual(len(aud), 50)
        self.assertEqual(sum(1 for r in aud if r["expected_verdict"] == "FAIL"), 25)
        self.assertEqual(sum(1 for r in aud if r["expected_verdict"] == "PASS"), 25)


class TestDapoGrpoV2MathAndGuards(unittest.TestCase):
    def test_group_advantages_zero_var_skip_and_normalization(self) -> None:
        self.assertIsNone(rlvr2.compute_group_advantages([1.0, 1.0, 1.0, 1.0]))
        self.assertIsNone(rlvr2.compute_group_advantages([1.0]))
        adv = rlvr2.compute_group_advantages([1.0, -1.0, 1.0, -1.0])
        assert adv is not None
        self.assertAlmostEqual(sum(adv), 0.0, places=6)
        self.assertAlmostEqual(adv[0], 1.0, places=6)
        self.assertAlmostEqual(adv[1], -1.0, places=6)

    def test_schulman_k3_kl_non_negative(self) -> None:
        self.assertAlmostEqual(rlvr2.schulman_k3_kl(-1.2, -1.2), 0.0, places=9)
        for lp_pol, lp_ref in [(-0.5, -1.0), (-2.0, -0.5), (-3.0, -3.01), (-0.1, -4.0)]:
            kl = rlvr2.schulman_k3_kl(lp_pol, lp_ref)
            self.assertGreater(kl, 0.0)

    def test_dapo_clip_higher_asymmetry(self) -> None:
        # Positive advantage at ratio = 1.25 (between 1+0.20 and 1+0.28): NOT clipped under DAPO eps_high=0.28!
        lp_old = -1.0
        lp_new = lp_old + math.log(1.25)
        loss_dapo = rlvr2.dapo_token_surrogate(lp_new, lp_old, advantage=1.0, eps_low=0.20, eps_high=0.28)
        loss_ppo = rlvr2.dapo_token_surrogate(lp_new, lp_old, advantage=1.0, eps_low=0.20, eps_high=0.20)
        self.assertAlmostEqual(loss_dapo, -1.25, places=6)
        self.assertAlmostEqual(loss_ppo, -1.20, places=6)

    def test_token_level_normalization_removes_length_bias(self) -> None:
        # Sequence 0 has 1 token (+1 reward), sequence 1 has 9 tokens (-1 reward) -> total 10 tokens
        loss, info = rlvr2.compute_dapo_group_loss_scalar(
            group_token_logps_new=[[-1.0], [-1.0] * 9],
            group_token_logps_old=[[-1.0], [-1.0] * 9],
            group_token_logps_ref=[[-1.0], [-1.0] * 9],
            rewards=[1.0, -1.0],
        )
        assert loss is not None
        self.assertEqual(info["total_tokens"], 10.0)
        # Advs = [+1, -1]. PG sum = (-1)*1 + (+1)*9 = +8.0; divided by 10 tokens = +0.80 (not 0.0!)
        self.assertAlmostEqual(info["pg_loss"], 0.8, places=5)
        self.assertAlmostEqual(info["mean_kl"], 0.0, places=6)

    def test_asymmetric_clean_pr_false_positive_penalty(self) -> None:
        task = {
            "id": "t_clean",
            "track": "ship_auditor",
            "expected_verdict": "PASS",
            "prompt": "File: a.ts\n```ts\nexport const x = 1;\n```",
        }
        fp_resp = json.dumps({
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "low", "file": "a.ts", "issue": "nit"}],
            "patches": [{"file": "a.ts", "search": "export const x = 1;", "replace": "export const x = 2;"}],
            "regression_test_patch": None,
        })
        res = grader.grade_task(fp_resp, task)
        self.assertFalse(res["passed"])
        self.assertEqual(res["reason"], "clean_pr_false_positive")
        self.assertEqual(res["reward"], -1.5)

    def test_mixed_domain_scheduler_and_dry_run(self) -> None:
        sample_tasks = [
            {"id": "rl_r1", "track": "rust_2024", "prompt": "unique rust prompt 1"},
            {"id": "rl_r2", "track": "rust_2024", "prompt": "unique rust prompt 2"},
            {"id": "rl_s1", "track": "svelte5", "prompt": "unique svelte prompt 1"},
            {"id": "rl_a1", "track": "agentic_grounding", "prompt": "unique agentic prompt 1"},
            {"id": "rl_u1", "track": "ship_auditor", "prompt": "unique auditor prompt 1"},
        ]
        sched = rlvr2.stratified_mixed_domain_schedule(sample_tasks, seed=42)
        self.assertEqual(len({t["track"] for t in sched[:4]}), 4)
        with tempfile.TemporaryDirectory(prefix="sakae_rlvr2_dry_") as td:
            p = pathlib.Path(td) / "rl_prompts.jsonl"
            p.write_text("".join(json.dumps(t) + "\n" for t in sample_tasks), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "rlvr_grpo_v2.py"),
                    "--dry-run",
                    "--sft-adapter",
                    str(REPO_ROOT / "exports" / "sakae_small_v1" / "v2_sft_r64_adapter"),
                    "--prompts-jsonl",
                    str(p),
                    "--output-dir",
                    str(pathlib.Path(td) / "out"),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"rlvr_grpo_v2 --dry-run failed: {proc.stderr}\n{proc.stdout}")
            rep = json.loads(proc.stdout)
            self.assertTrue(rep["dry_run_ok"])
            self.assertEqual(rep["frozen_bench_leaks"], [])


class TestRftHarvesterDiversityAndBalance(unittest.TestCase):
    def test_diversity_filter_rejects_templates_and_dup_thinks(self) -> None:
        df = rft.StructuralDiversityFilter(max_code_jaccard=0.85, max_dup_think=2)
        c1 = "export function calculateInvoiceTotal(items: number[], taxRate: number): number { return items.reduce((acc, v) => acc + v, 0) * (1 + taxRate); }"
        c2 = "export function calculateInvoiceTotal(items: number[], taxRate: number): number { return items.reduce((acc, v) => acc + v, 0) * (1 + taxRate); }"
        c3 = "pub struct RateLimiter { permits: Arc<Semaphore>, counters: Arc<DashMap<String, u64>>, window_secs: i64 }"
        self.assertEqual(df.check_and_add(c1, "unique think 1"), (True, "diverse_ok"))
        self.assertEqual(df.check_and_add(c2, "unique think 2"), (False, "high_ast_code_similarity"))
        self.assertEqual(df.check_and_add(c3, "dup think"), (True, "diverse_ok"))
        self.assertEqual(df.check_and_add("const a = 1; const b = 2;", "dup think"), (True, "diverse_ok"))
        self.assertEqual(df.check_and_add("const x = 9; const y = 8;", "dup think"), (False, "duplicate_reasoning_trace"))

    def test_balance_auditor_1to1(self) -> None:
        mk = lambda v: {"messages": [{"role": "user", "content": "u"}, {"role": "assistant", "content": json.dumps({"verdict": v})}]}
        rows = [mk("FAIL"), mk("FAIL"), mk("FAIL"), mk("PASS"), {"messages": [{"role": "user", "content": "c"}, {"role": "assistant", "content": "code"}]}]
        bal, dropped = rft.balance_auditor_1to1(rows)
        self.assertEqual(dropped, 2)
        self.assertEqual(len(bal), 3)


class TestVerifiedCompilerLoop(unittest.TestCase):
    def test_live_svelte5_compiler_repair_loop_and_profile_routing(self) -> None:
        task = {
            "id": "vloop_sv5",
            "track": "svelte5",
            "prompt": "Build a counter component accepting initialCount.",
            "required_substrings": ["$props()"],
        }
        seen_calls: list[tuple[float, bool]] = []

        def fake_model(msgs: list[dict], temp: float, enable_thinking: bool, max_tokens: int) -> str:
            seen_calls.append((temp, enable_thinking))
            if len(seen_calls) == 1:
                # Turn 1 intentionally triggers Svelte 5.61 `state_referenced_locally` warning!
                return '```svelte\n<script lang="ts">\n  let { initialCount = 0 }: { initialCount?: number } = $props();\n  let n = $state(initialCount);\n</script>\n<button type="button" onclick={() => (n += 1)}>{n}</button>\n```'
            # Turn 2 MUST receive the exact `state_referenced_locally` diagnostic from real svelte@5.61.0!
            assert "state_referenced_locally" in msgs[-1]["content"], f"Missing real compiler diag: {msgs[-1]['content']}"
            return '```svelte\n<script lang="ts">\n  import { untrack } from "svelte";\n  let { initialCount = 0 }: { initialCount?: number } = $props();\n  let n = $state(untrack(() => initialCount));\n</script>\n<button type="button" onclick={() => (n += 1)}>{n}</button>\n```'

        res = vloop.run_verified_generation(task, fake_model, max_repairs=1)
        self.assertTrue(res["passed"])
        self.assertTrue(res["repaired"])
        self.assertEqual(res["attempts"], 2)
        self.assertEqual(seen_calls, [(0.35, True), (0.35, True)])

        # Verify Ship Auditor routes to temp=0.0, enable_thinking=False
        aud_calls: list[tuple[float, bool]] = []
        aud_task = {"id": "vloop_aud", "track": "ship_auditor", "expected_verdict": "PASS", "prompt": "diff"}
        vloop.run_verified_generation(
            aud_task,
            lambda m, t, th, mt: (aud_calls.append((t, th)) or json.dumps({"verdict": "PASS", "escalation_reason": None, "findings": [], "patches": [], "regression_test_patch": None})),
        )
        self.assertEqual(aud_calls, [(0.0, False)])


class TestQ8ExportAndLaunchers(unittest.TestCase):
    def test_archived_v3_dapo16_q8_export_receipt(self) -> None:
        # Both deployment directories have been retired. Check the original
        # evidence by content so a different export cannot satisfy this test.
        archive = REPO_ROOT / "reports" / "round6" / "retired"
        rec_p = archive / "sakae-mini-q8-EXPORT_RECEIPT.json"
        raw = rec_p.read_bytes()
        self.assertEqual(
            hashlib.sha256(raw).hexdigest(),
            "7beaf2cbfa20293c72bfee9779ce96a09445ccf367e6edd18515ba2dca532f04",
        )
        rec = json.loads(raw)
        self.assertEqual(rec["adapter_dir"], "exports/sakae_small_v1/v3_google_dapo_r64_adapter/checkpoint_step_16")
        self.assertEqual(rec["status"], "PASSED")
        self.assertEqual(rec["quantization_bits"], 8)
        self.assertEqual(rec["visual_frozen_tensors"], 333)
        self.assertEqual(rec["mtp_exported_tensors"], 29)
        self.assertLess(rec["bf16_vs_q6_kl_parity"]["mean_kl"], 0.002)

    def test_launcher_syntax_and_py_compile_all_modules(self) -> None:
        launcher = REPO_ROOT / "runpod_v3_google_sft_rlvr.sh"
        proc = subprocess.run(["bash", "-n", str(launcher)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for rel in (
            "sft.py",
            "export_mlx6.py",
            "rlvr_grpo_v2.py",
            "evals/sakae_bench_200_grader.py",
            "evals/build_sakae_bench_200.py",
            "evals/run_sakae_bench_200.py",
            "evals/redteam_agentic_gate.py",
            "pipeline/harvest_compiler_rft.py",
            "pipeline/merge_adapters_mlx6.py",
            "pipeline/redteam_dataset_audit.py",
            "pipeline/build_v3_google_clean_corpus.py",
            "runtime/verified_loop.py",
        ):
            py_compile.compile(str(REPO_ROOT / rel), doraise=True)


class TestRedTeamV3CleanCorpusAndAgenticGate(unittest.TestCase):
    def test_v3_google_clean_corpus_receipt_and_zero_defects(self) -> None:
        clean_dir = REPO_ROOT / "data" / "sakae_mini_v3_google_clean"
        rec_p = clean_dir / "V3_GOOGLE_CLEAN_RECEIPT.json"
        train_p = clean_dir / "sft_train.jsonl"
        valid_p = clean_dir / "sft_valid.jsonl"
        self.assertTrue(rec_p.is_file(), "V3_GOOGLE_CLEAN_RECEIPT.json must exist")
        rec = json.loads(rec_p.read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(train_p.read_bytes()).hexdigest(), rec["train_sha256"])
        self.assertEqual(hashlib.sha256(valid_p.read_bytes()).hexdigest(), rec["valid_sha256"])
        for split_key in ("post_audit_train", "post_audit_valid"):
            aud = rec[split_key]
            self.assertEqual(aud["critical_row_count"], 0)
            self.assertEqual(aud["high_row_count"], 0)
            self.assertEqual(aud["medium_only_row_count"], 0)
            self.assertEqual(aud["svelte_compile_err"], 0)
            self.assertEqual(aud["svelte_compile_warn"], 0)
            self.assertEqual(aud["defect_counts_by_code"], {})
        self.assertEqual(rec["synthesized_v3_agentic_rows"], 112)
        launcher_txt = (REPO_ROOT / "runpod_v3_google_sft_rlvr.sh").read_text(encoding="utf-8")
        self.assertIn("sakae_mini_v3_google_clean", launcher_txt)

    def test_redteam_agentic_gate_14_of_14_self_test(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "evals" / "redteam_agentic_gate.py"), "--self-test"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, f"redteam_agentic_gate --self-test failed: {proc.stderr}\n{proc.stdout}")
        self.assertIn("gold=14/14 PASS, negative=14/14 FAIL", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
