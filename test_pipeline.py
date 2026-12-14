#!/usr/bin/env python3
"""Unit tests for the clean 3-script Sakae Small pipeline (sft.py, rlvr_grpo.py, export_mlx6.py)."""
from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import numpy as np

import export_mlx6
import rlvr_grpo
import sft


class TestSakaePipeline(unittest.TestCase):
    def test_lora_target_regex_exact_qwen35_9b_coverage(self) -> None:
        rx = re.compile(sft.LORA_TARGET_REGEX)
        matched: list[str] = []
        for layer in range(32):
            if layer % 4 == 3:
                for p in ("q_proj", "k_proj", "v_proj", "o_proj"):
                    matched.append(f"model.language_model.layers.{layer}.self_attn.{p}")
            else:
                for p in ("in_proj_qkv", "in_proj_z", "in_proj_b", "in_proj_a", "out_proj"):
                    matched.append(f"model.language_model.layers.{layer}.linear_attn.{p}")
            for p in ("gate_proj", "up_proj", "down_proj"):
                matched.append(f"model.language_model.layers.{layer}.mlp.{p}")

        self.assertEqual(len(matched), 248)
        self.assertEqual(len(matched), sft.EXPECTED_LORA_MODULES)
        self.assertTrue(all(rx.match(k) for k in matched))

        forbidden = [
            "model.visual.blocks.0.attn.qkv",
            "model.visual.blocks.0.mlp.linear_fc1",
            "model.visual.merger.linear_fc1",
            "mtp.layers.0.self_attn.q_proj",
            "mtp.layers.0.mlp.gate_proj",
            "model.language_model.layers.0.linear_attn.conv1d",
            "model.language_model.layers.0.input_layernorm",
            "lm_head",
        ]
        self.assertFalse(any(rx.match(k) for k in forbidden))

    def test_build_assistant_labels_multiturn_and_masking(self) -> None:
        ids = [1, 2, 10, 11, 20, 21, 99, 3, 4, 10, 11, 30, sft.IMAGE_TOKEN_ID, 31, 99]
        labels_all = sft.build_assistant_labels(ids, [10, 11], 99, supervise_last_only=False)
        self.assertEqual(labels_all, [-100, -100, -100, -100, 20, 21, 99, -100, -100, -100, -100, 30, -100, 31, 99])

        labels_last = sft.build_assistant_labels(ids, [10, 11], 99, supervise_last_only=True)
        self.assertEqual(labels_last, [-100] * 11 + [30, -100, 31, 99])
        self.assertEqual(sft.build_assistant_labels([], [10, 11], 99), [])

    def test_compute_group_advantages_edge_cases(self) -> None:
        self.assertIsNone(rlvr_grpo.compute_group_advantages([1.0]))
        self.assertIsNone(rlvr_grpo.compute_group_advantages([0.5, 0.5, 0.5, 0.5]))
        adv = rlvr_grpo.compute_group_advantages([0.0, 1.0, 0.0, 1.0])
        self.assertIsNotNone(adv)
        assert adv is not None
        self.assertEqual(len(adv), 4)
        self.assertLess(abs(sum(adv)), 1e-5)
        self.assertGreater(adv[1], 0.0)
        self.assertLess(adv[0], 0.0)

    def test_score_rollout_real_svelte5_and_policy_verifiers(self) -> None:
        verifier_dir = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
        if not (verifier_dir / "node_modules" / "svelte").is_dir():
            self.skipTest("local svelte@5.61.0 sandbox not present")

        good_svelte = (
            "<think>Use Svelte 5 runes $state and $derived with onclick.</think>\n"
            "```svelte\n"
            '<script lang="ts">\n'
            "  let count = $state(0);\n"
            "  const doubled = $derived(count * 2);\n"
            "</script>\n"
            "<button onclick={() => (count += 1)}>{count} / {doubled}</button>\n"
            "```\n"
        )
        res_good = rlvr_grpo.score_rollout(
            good_svelte, domain="core_stack", mode="think", has_tools=False, expected_verdict=None, verifier_dir=verifier_dir
        )
        self.assertIs(res_good["svelte_ok"], True)
        self.assertEqual(res_good["leaks"], 0)
        self.assertGreaterEqual(res_good["reward"], 1.0)

        bad_svelte = (
            "<think>Using legacy Svelte 4 syntax and Tailwind.</think>\n"
            "```svelte\n"
            "<script>\n"
            "  export let count = 0;\n"
            "</script>\n"
            '<button on:click={() => count++} class="bg-red-500">@tailwind base;</button>\n'
            "```\n"
        )
        res_bad = rlvr_grpo.score_rollout(
            bad_svelte, domain="core_stack", mode="think", has_tools=False, expected_verdict=None, verifier_dir=verifier_dir
        )
        self.assertGreaterEqual(res_bad["leaks"], 1)
        self.assertLess(res_bad["reward"], 0.0)

        ctrl_leak = "<think>ok reasoning here long enough</think><|im_end|>hi"
        res_ctrl = rlvr_grpo.score_rollout(
            ctrl_leak, domain="core_stack", mode="think", has_tools=False, expected_verdict=None, verifier_dir=verifier_dir
        )
        self.assertEqual(res_ctrl["reward"], -1.5)

        rust_bad = "<think>Using chrono for timestamps in Rust 2024.</think>\n```rust\nuse chrono::Utc;\n```"
        res_rust = rlvr_grpo.score_rollout(
            rust_bad, domain="core_stack", mode="think", has_tools=False, expected_verdict=None, verifier_dir=verifier_dir
        )
        self.assertEqual(res_rust["leaks"], 1)
        self.assertLess(res_rust["reward"], 0.0)

    def test_bf16_vs_q6_kl_parity(self) -> None:
        a = np.array([1.0, 2.0, -0.5, 0.2], dtype=np.float32)
        same = export_mlx6.compute_bf16_vs_q6_kl([a, a], [a, a])
        self.assertTrue(same["bf16_vs_q6_kl_parity_passed"])
        self.assertEqual(same["mean_kl"], 0.0)

        bad = export_mlx6.compute_bf16_vs_q6_kl([a], [np.array([-5.0, -5.0, 5.0, 5.0])])
        self.assertFalse(bad["bf16_vs_q6_kl_parity_passed"])

        with self.assertRaises(ValueError):
            export_mlx6.compute_bf16_vs_q6_kl([np.array([np.nan, 1.0])], [np.array([1.0, 1.0])])

    def test_convert_peft_to_mlx_all_linear(self) -> None:
        import mlx.core as mx

        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            peft_dir = tmp_path / "peft"
            peft_dir.mkdir()
            (peft_dir / "adapter_config.json").write_text(
                json.dumps({"r": 16, "lora_alpha": 32, "use_rslora": False}), encoding="utf-8"
            )
            weights = {
                "base_model.model.model.language_model.layers.0.linear_attn.in_proj_qkv.lora_A.weight": mx.zeros((16, 32)),
                "base_model.model.model.language_model.layers.0.linear_attn.in_proj_qkv.lora_B.weight": mx.zeros((64, 16)),
                "base_model.model.model.language_model.layers.3.self_attn.q_proj.lora_A.weight": mx.zeros((16, 32)),
                "base_model.model.model.language_model.layers.3.self_attn.q_proj.lora_B.weight": mx.zeros((32, 16)),
            }
            mx.save_safetensors(str(peft_dir / "adapter_model.safetensors"), weights)

            out_dir = tmp_path / "mlx"
            info = export_mlx6.convert_peft_to_mlx(peft_dir, out_dir, expected_tensors=4)
            self.assertEqual(info["visual_lora_tensors"], 0)
            self.assertEqual(info["lora_tensors"], 4)
            self.assertIn("linear_attn.in_proj_qkv", info["keys"])
            self.assertIn("self_attn.q_proj", info["keys"])
            loaded = mx.load(str(out_dir / "adapters.safetensors"))
            self.assertEqual(loaded["language_model.model.layers.0.linear_attn.in_proj_qkv.lora_a"].shape, (32, 16))
            self.assertEqual(loaded["language_model.model.layers.0.linear_attn.in_proj_qkv.lora_b"].shape, (16, 64))


if __name__ == "__main__":
    unittest.main(verbosity=2)
