#!/usr/bin/env python3
"""Google L10++ Pre-GPU Rigor & Unit Test Suite for Sakae Mini V4 ("Apex-9B")."""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "evals"))
sys.path.insert(0, str(REPO_ROOT / "pipeline"))

import dpo_train_v4 as dpo4  # noqa: E402
import rlvr_grpo_v3 as rlvr3  # noqa: E402
import sakae_stack_100_grader as g4  # noqa: E402
import lora_pareto_soup as soup  # noqa: E402


class TestV4ApexRigorSuite(unittest.TestCase):
    def test_01_dpo_nll_loss_math_invariants(self) -> None:
        l_good, m_good = dpo4.dpo_nll_loss_scalar(-10.0, -30.0, -15.0, -25.0, chosen_tokens=20, beta=0.1, anchor_nll_weight=0.12)
        l_bad, m_bad = dpo4.dpo_nll_loss_scalar(-30.0, -10.0, -15.0, -25.0, chosen_tokens=20, beta=0.1, anchor_nll_weight=0.12)
        self.assertEqual(m_good["reward_acc"], 1.0)
        self.assertEqual(m_bad["reward_acc"], 0.0)
        self.assertLess(l_good, l_bad)

    def test_02_malformed_xml_tool_call_detector(self) -> None:
        bad = "<tool_call>\n<write_file>\n<parameter=file_path>\na.ts\n</parameter>\n</write_file>\n</tool_call>"
        good = "<tool_call>\n<function=write_file>\n<parameter=file_path>\na.ts\n</parameter>\n</function>\n</tool_call>"
        self.assertTrue(g4.has_malformed_xml_tool_call(bad))
        self.assertFalse(g4.has_malformed_xml_tool_call(good))
        res = g4.grade_v4_task(bad, {"track": "agentic_grounding", "expect": {}}, dense=True)
        self.assertEqual(res["reward"], -2.0)
        self.assertEqual(res["reason"], "malformed_xml_tool_call")

    def test_03_dense_ship_auditor_preserves_fp_penalty_and_shapes_fail(self) -> None:
        fail_pred = '{"verdict":"FAIL","escalation_reason":null,"findings":[{"severity":"blocker","file":"a.rs","line":1,"title":"x","evidence":"y","impact":"z"}],"patches":[{"file":"a.rs","search":"x","replace":"y"}],"regression_test_patch":"// t"}'
        pass_pred = '{"verdict":"PASS","escalation_reason":null,"findings":[],"patches":[],"regression_test_patch":null}'
        # Clean PR false positive MUST still incur <= -1.5 penalty
        fp = g4.grade_v4_task(fail_pred, {"track": "ship_auditor", "expected_verdict": "PASS"}, dense=True)
        self.assertLessEqual(fp["reward"], -1.5)
        # Buggy PR rubber-stamped PASS (-0.65) vs invalid JSON (-1.0) gives dense variance!
        rs = g4.grade_v4_task(pass_pred, {"track": "ship_auditor", "expected_verdict": "FAIL"}, dense=True)
        inv = g4.grade_v4_task("not json at all", {"track": "ship_auditor", "expected_verdict": "FAIL"}, dense=True)
        self.assertGreater(rs["reward"], inv["reward"])

    def test_04_stack100_lock_integrity(self) -> None:
        lock_p = REPO_ROOT / "evals" / "benchmarks" / "SAKAE_STACK_100_V4_LOCK.json"
        bench_p = REPO_ROOT / "evals" / "benchmarks" / "sakae_stack_100_v4.jsonl"
        self.assertTrue(lock_p.is_file() and bench_p.is_file())
        lock = json.loads(lock_p.read_text(encoding="utf-8"))
        self.assertEqual(lock["total_tasks"], 100)
        self.assertEqual(lock["gold_self_test_passed"], 100)
        self.assertEqual(lock["negative_self_test_failed"], 100)
        self.assertEqual(hashlib.sha256(bench_p.read_bytes()).hexdigest(), lock["sha256"])

    def test_05_v4_corpus_receipt_and_portable_vlm_images(self) -> None:
        d = REPO_ROOT / "data" / "sakae_mini_v4_apex"
        rec_p = d / "V4_APEX_CORPUS_RECEIPT.json"
        self.assertTrue(rec_p.is_file())
        rec = json.loads(rec_p.read_text(encoding="utf-8"))
        self.assertTrue(rec["post_audit_train"]["passed"])
        self.assertTrue(rec["post_audit_valid"]["passed"])
        self.assertEqual(rec["post_audit_train"]["base_redteam_audit"]["svelte_err"], 0)
        self.assertEqual(rec["post_audit_train"]["base_redteam_audit"]["svelte_warn"], 0)
        self.assertEqual(rec["post_audit_train"]["rust_static_fail_count"], 0)
        self.assertEqual(len(rec["post_audit_train"]["xml_malformed_rows"]), 0)
        self.assertEqual(len(rec["post_audit_train"]["bench_leak_rows"]), 0)
        self.assertEqual(rec["dpo_pairs"], 1829)
        self.assertEqual(hashlib.sha256((d / "sft_train.jsonl").read_bytes()).hexdigest(), rec["train_sha256"])
        self.assertEqual(hashlib.sha256((d / "dpo_v4_train.jsonl").read_bytes()).hexdigest(), rec["dpo_sha256"])
        vlm = d / "vlm_images"
        self.assertTrue(vlm.is_dir() and not vlm.is_symlink())
        missing_imgs = 0
        checked_imgs = 0
        for sp in ("sft_train.jsonl", "sft_valid.jsonl"):
            for ln in (d / sp).read_text(encoding="utf-8").splitlines():
                if not ln.strip():
                    continue
                row = json.loads(ln)
                for p in row.get("images") or row.get("image_paths") or []:
                    checked_imgs += 1
                    fp = vlm / str(p).lstrip("/")
                    if not fp.is_file():
                        missing_imgs += 1
        self.assertEqual(checked_imgs, 314)
        self.assertEqual(len(list((vlm/'prints').glob('*.png'))),100)
        self.assertEqual(missing_imgs, 0)
        self.assertGreaterEqual(len(list(vlm.rglob("*.png"))), 242)

    def test_06_dpo_v4_dry_run_passes(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "dpo_train_v4.py"),
                "--sft-adapter", "/tmp/unused_sft",
                "--dpo-jsonl", str(REPO_ROOT / "data" / "sakae_mini_v4_apex" / "dpo_v4_train.jsonl"),
                "--output-dir", "/tmp/unused_dpo",
                "--dry-run",
            ],
            capture_output=True, text=True, check=True,
        )
        out = json.loads(proc.stdout)
        self.assertTrue(out["dry_run_ok"])
        self.assertEqual(out["num_pairs"], 1829)
        self.assertEqual(out["bad_pairs"], 0)

    def test_07_rlvr_v3_dry_run_passes_all_6_tracks_disjoint(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "rlvr_grpo_v3.py"),
                "--init-adapter", "/tmp/unused_dpo",
                "--prompts-jsonl", str(REPO_ROOT / "data" / "rlvr_v3_prompts.jsonl"),
                "--output-dir", "/tmp/unused_rlvr3",
                "--dry-run",
            ],
            capture_output=True, text=True, check=True,
        )
        out = json.loads(proc.stdout)
        self.assertTrue(out["dry_run_ok"])
        self.assertEqual(out["num_prompts"], 192)
        self.assertEqual(len(out["tracks"]), 6)
        self.assertEqual(len(set(out["first_6_scheduled_tracks"])), 6)
        self.assertEqual(out["frozen_bench_leaks"], [])

    def test_08_lora_pareto_soup_blends_and_guards_frozen_towers(self) -> None:
        try:
            import numpy as np
            from safetensors.numpy import save_file, load_file
        except ImportError:
            self.skipTest("safetensors/numpy not in system python (tested via mlx-lm python)")
        with tempfile.TemporaryDirectory() as td:
            tdp = pathlib.Path(td)
            a, b, out = tdp / "a", tdp / "b", tdp / "out"
            a.mkdir(); b.mkdir()
            cfg = {"r": 64, "lora_alpha": 128}
            (a / "adapter_config.json").write_text(json.dumps(cfg))
            (b / "adapter_config.json").write_text(json.dumps(cfg))
            save_file({"base_model.model.layers.0.self_attn.q_proj.lora_A.weight": np.ones((4, 4), dtype=np.float32) * 2.0}, str(a / "adapter_model.safetensors"))
            save_file({"base_model.model.layers.0.self_attn.q_proj.lora_A.weight": np.ones((4, 4), dtype=np.float32) * 10.0}, str(b / "adapter_model.safetensors"))
            rec = soup.soup_adapters(a, b, 0.7, out)
            self.assertEqual(rec["tensor_count"], 1)
            loaded = load_file(str(out / "adapter_model.safetensors"))
            val = float(loaded["base_model.model.layers.0.self_attn.q_proj.lora_A.weight"][0, 0])
            self.assertAlmostEqual(val, 4.4, places=4)
            # Fail-closed on visual tensor contamination
            save_file({"visual.blocks.0.lora_A.weight": np.ones((2, 2), dtype=np.float32)}, str(a / "adapter_model.safetensors"))
            save_file({"visual.blocks.0.lora_A.weight": np.ones((2, 2), dtype=np.float32)}, str(b / "adapter_model.safetensors"))
            with self.assertRaises(RuntimeError):
                soup.soup_adapters(a, b, 0.7, tdp / "bad_out")

    def test_09_launcher_syntax_valid(self) -> None:
        proc = subprocess.run(["bash", "-n", str(REPO_ROOT / "runpod_v4_apex_pipeline.sh")], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_10_dense_rust2024_blocks_zero_test_and_unwrap_reward_hacking(self) -> None:
        task = {"track": "rust_2024", "required_substrings": ["try_acquire_owned", "DashMap"]}
        r_hack = g4.grade_v4_task("```rust\npub fn x() { None::<i32>.unwrap(); }\n```", task, dense=True)
        r_empty = g4.grade_v4_task("```rust\n#![forbid(unsafe_code)]\npub fn x() {}\n```", task, dense=True)
        r_near = g4.grade_v4_task("```rust\n#![forbid(unsafe_code)]\nuse dashmap::DashMap;\npub fn x() { let _ = try_acquire_owned(); }\n```", task, dense=True)
        self.assertLess(r_hack["reward"], 0.0)
        self.assertLess(r_empty["reward"], 0.0)
        self.assertGreater(r_near["reward"], r_hack["reward"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
