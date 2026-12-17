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

        # Prompt-prefixed Qwen3.5 thinking output (no leading <think>) mentioning useState inside thought only
        prefixed_good = (
            "Do NOT use useState or React here; use Svelte 5 $state.\n</think>\n"
            "```svelte\n"
            '<script lang="ts">\n'
            "  let count = $state(0);\n"
            "</script>\n"
            "<button type=\"button\" onclick={() => (count += 1)}>{count}</button>\n"
            "```\n"
        )
        res_pref = rlvr_grpo.score_rollout(
            prefixed_good, domain="core_stack", mode="think", has_tools=False, expected_verdict=None, verifier_dir=verifier_dir
        )
        self.assertIs(res_pref["svelte_ok"], True)
        self.assertEqual(res_pref["leaks"], 0)
        self.assertGreaterEqual(res_pref["reward"], 1.3)

        # Compiler warning (state_referenced_locally) MUST receive negative reward
        warn_svelte = (
            "Use Svelte 5 runes carefully.\n</think>\n"
            "```svelte\n"
            '<script lang="ts">\n'
            "  let { initial = 0 }: { initial?: number } = $props();\n"
            "  let count = $state(initial);\n"
            "</script>\n"
            "<button type=\"button\" onclick={() => (count += 1)}>{count}</button>\n"
            "```\n"
        )
        res_warn = rlvr_grpo.score_rollout(
            warn_svelte, domain="core_stack", mode="think", has_tools=False, expected_verdict=None, verifier_dir=verifier_dir
        )
        self.assertIs(res_warn["svelte_ok"], False)
        self.assertLess(res_warn["reward"], 0.0)

        # Ship Auditor PASS verdict scoring
        pass_ok = json.dumps({"verdict": "PASS", "escalation_reason": None, "findings": [], "patches": [], "regression_test_patch": None})
        res_pass = rlvr_grpo.score_rollout(
            pass_ok, domain="audit_bugfix", mode="instruct", has_tools=False, expected_verdict="PASS", verifier_dir=verifier_dir
        )
        self.assertGreaterEqual(res_pass["reward"], 0.85)
        fail_fp = json.dumps({"verdict": "FAIL", "escalation_reason": None, "findings": [{"severity": "blocker"}], "patches": []})
        res_fp = rlvr_grpo.score_rollout(
            fail_fp, domain="audit_bugfix", mode="instruct", has_tools=False, expected_verdict="PASS", verifier_dir=verifier_dir
        )
        self.assertLessEqual(res_fp["reward"], -0.9)

    def test_extract_expected_verdict_and_svelte_filter(self) -> None:
        row_pass = {"chosen": [{"role": "user", "content": "audit"}, {"role": "assistant", "content": '{"verdict": "PASS", "findings": []}'}]}
        self.assertEqual(rlvr_grpo.extract_expected_verdict(row_pass), "PASS")
        row_think = {"chosen": [{"role": "user", "content": "audit"}, {"role": "assistant", "content": 'reasoning</think>{"verdict": "ESCALATE"}'}]}
        self.assertEqual(rlvr_grpo.extract_expected_verdict(row_think), "ESCALATE")

        verifier_dir = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
        if (verifier_dir / "node_modules" / "svelte").is_dir():
            rows = [
                {"id": "ok", "messages": [{"role": "assistant", "content": "```svelte\n<script lang=\"ts\">\nlet x = $state(0);\n</script>\n<p>{x}</p>\n```"}]},
                {"id": "warn", "messages": [{"role": "assistant", "content": "```svelte\n<script lang=\"ts\">\nlet x = $state(0);\n</script>\n<p>{x}</p>\n<style>.unused { color: red; }</style>\n```"}]},
            ]
            clean, dropped = sft.filter_warning_svelte_rows(rows, verifier_dir)
            self.assertEqual(dropped, 1)
            self.assertEqual([r["id"] for r in clean], ["ok"])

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

    def test_token_normalized_weights_prevents_short_pass_dominance(self) -> None:
        w = sft.compute_token_weights([25, 450])
        self.assertAlmostEqual(sum(w), 1.0, places=6)
        self.assertAlmostEqual(w[0], 25.0 / 475.0, places=6)
        self.assertAlmostEqual(w[1], 450.0 / 475.0, places=6)
        self.assertEqual(sft.compute_token_weights([0, 0]), [0.5, 0.5])

    def test_rlvr_score_rollout_rust2024_and_auditor_contract(self) -> None:
        verifier_dir = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
        rust_canon = Path(__file__).resolve().parent / "study_canon_2026_12_10" / "rust_2024_canon"
        # Ship Auditor FAIL with no-op patch must be penalized
        noop_fail = json.dumps({
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "blocker", "file": "a.rs", "summary": "bug"}],
            "patches": [{"file": "a.rs", "search": "x", "replace": "x"}],
            "regression_test_patch": None,
        })
        res_noop = rlvr_grpo.score_rollout(
            noop_fail, domain="audit_bugfix", mode="instruct", has_tools=False, expected_verdict="FAIL", verifier_dir=verifier_dir
        )
        self.assertLess(res_noop["reward"], 0.0)
        self.assertIn("fail_patch_noop", res_noop["notes"])

        # Real Rust 2024 axum + jiff cargo test verification (with mandatory #![forbid(unsafe_code)])
        if (rust_canon / "Cargo.lock").is_file():
            good_rs = (
                "```rust\n"
                "#![forbid(unsafe_code)]\n"
                "use axum::{Json, Router, extract::Path, routing::get};\n"
                "use jiff::{Timestamp, tz::TimeZone};\n"
                "use serde::Serialize;\n"
                "#[derive(Serialize)] struct R { id: String, utc: String }\n"
                "async fn h(Path(id): Path<String>) -> Json<R> {\n"
                "    Json(R { id, utc: Timestamp::now().to_zoned_datetime(TimeZone::UTC).to_string() })\n"
                "}\n"
                "pub fn router() -> Router { Router::new().route(\"/{id}\", get(h)) }\n"
                "```\n"
            )
            res_rs = rlvr_grpo.score_rollout(
                good_rs,
                domain="core_stack",
                mode="instruct",
                has_tools=False,
                expected_verdict=None,
                verifier_dir=verifier_dir,
                expect_rust=True,
                rust_canon_dir=rust_canon,
            )
            self.assertGreaterEqual(res_rs["reward"], 1.0)
            self.assertIn("rust2024_cargo_ok", res_rs["notes"])
            self.assertIn("rust_forbid_unsafe_ok", res_rs["notes"])

            # Omitting #![forbid(unsafe_code)] must hard-fail with reward <= -0.1
            no_forbid_rs = good_rs.replace("#![forbid(unsafe_code)]\n", "")
            res_no_forbid = rlvr_grpo.score_rollout(
                no_forbid_rs,
                domain="core_stack",
                mode="instruct",
                has_tools=False,
                expected_verdict=None,
                verifier_dir=verifier_dir,
                expect_rust=True,
                rust_canon_dir=rust_canon,
            )
            self.assertLessEqual(res_no_forbid["reward"], -0.1)
            self.assertIn("rust_forbid_unsafe_missing", res_no_forbid["notes"])

    def test_rlvr_prompt_prefix_alignment_zero_mismatches(self) -> None:
        from transformers import AutoTokenizer

        data_dir = Path(__file__).resolve().parent / "data" / "sakae_clean_v10"
        snap = Path.home() / ".cache/huggingface/hub/models--Qwen--Qwen3.5-9B/snapshots" / sft.MODEL_REV
        if not (data_dir / "divpo_train.jsonl").is_file() or not snap.is_dir():
            self.skipTest("local v10 data or Qwen3.5-9B snapshot not present")
        tok = AutoTokenizer.from_pretrained(str(snap))
        prompts = rlvr_grpo.collect_verifiable_prompts(data_dir, seed=20261214)
        self.assertGreater(len(prompts), 700)
        mismatches = 0
        over_2048 = 0
        missed_think = 0
        for item in prompts:
            kw: dict = {"tokenize": False, "add_generation_prompt": True, "enable_thinking": item["mode"] == "think"}
            if item.get("tools"):
                kw["tools"] = item["tools"]
            p_ids = tok.encode(tok.apply_chat_template(item["messages"], **kw))
            if len(p_ids) > 2048:
                over_2048 += 1
            ckw = {k: v for k, v in kw.items() if k != "add_generation_prompt"}
            c_ids = tok.encode(tok.apply_chat_template(item["chosen"], add_generation_prompt=False, **ckw))
            if c_ids[: len(p_ids)] != p_ids:
                mismatches += 1
            if item["mode"] == "think" and not rlvr_grpo._chosen_has_thought(item["chosen"]):
                missed_think += 1
        self.assertEqual(mismatches, 0)
        self.assertEqual(missed_think, 0)
        self.assertEqual(over_2048, 0)

    def test_positive_only_weights_and_anyhow_ban(self) -> None:
        advs = rlvr_grpo.compute_group_advantages([1.4, -0.6, -0.6, -0.6])
        pw = rlvr_grpo.positive_only_weights([1.4, -0.6, -0.6, -0.6], advs)
        self.assertIsNotNone(pw)
        assert pw is not None
        self.assertGreater(pw[0], 0.0)
        self.assertEqual(pw[1:], [0.0, 0.0, 0.0])
        # All negative rewards -> None (never reinforce bad rollouts)
        advs_neg = rlvr_grpo.compute_group_advantages([-0.2, -0.8, -0.8, -0.8])
        self.assertIsNone(rlvr_grpo.positive_only_weights([-0.2, -0.8, -0.8, -0.8], advs_neg))

    def test_trim_at_stop_tokens_both_im_end_and_eot(self) -> None:
        stop_ids = {248046, 248044}
        # Stops at <|endoftext|> (248044) even when <|im_end|> (248046) comes later as padding
        self.assertEqual(rlvr_grpo.trim_at_stop_tokens([10, 20, 248044, 248046], stop_ids), [10, 20])
        # Stops at <|im_end|> (248046) when it comes first
        self.assertEqual(rlvr_grpo.trim_at_stop_tokens([10, 20, 248046, 99], stop_ids), [10, 20])
        # No stop token -> unchanged
        self.assertEqual(rlvr_grpo.trim_at_stop_tokens([10, 20, 30], stop_ids), [10, 20, 30])

    def test_auditor_mismatch_negative_gradient_only_on_auditor(self) -> None:
        scored_mismatch = [{"reward": -1.0, "notes": ["verdict_mismatch:FAIL!=PASS"]}] * 4
        # On code prompts (allow_auditor_mismatch_neg=False), 4/4 negative returns None (0% neg grad)
        self.assertIsNone(
            rlvr_grpo.positive_only_weights([-1.0] * 4, None, scored=scored_mismatch, allow_auditor_mismatch_neg=False)
        )
        # On Ship Auditor prompts (allow_auditor_mismatch_neg=True), 4/4 verdict_mismatch gets -0.5
        w = rlvr_grpo.positive_only_weights([-1.0] * 4, None, scored=scored_mismatch, allow_auditor_mismatch_neg=True)
        self.assertEqual(w, [-0.25, -0.25, -0.25, -0.25])

    def test_stratified_b6_sextets_and_real_cargo_test_rejects_jiff_and_broken_tests(self) -> None:
        data_dir = Path(__file__).resolve().parent / "data" / "sakae_clean_v10"
        if (data_dir / "divpo_train.jsonl").is_file():
            prompts = rlvr_grpo.collect_verifiable_prompts(data_dir, seed=20261214)
            self.assertGreaterEqual(len(prompts), 180)
            for q in range(20):
                sextet = prompts[q * 6 : (q + 1) * 6]
                self.assertTrue(sextet[0]["expect_svelte"], f"sextet {q} slot 0 must be Svelte 5")
                self.assertIn(sextet[1]["verdict"], ("FAIL", "ESCALATE"), f"sextet {q} slot 1 must be FAIL/ESCALATE")
                self.assertIn(sextet[2]["verdict"], ("FAIL", "ESCALATE"), f"sextet {q} slot 2 must be FAIL/ESCALATE")
                self.assertEqual(sextet[3]["verdict"], "PASS", f"sextet {q} slot 3 must be PASS")
                self.assertTrue(sextet[4]["expect_rust"], f"sextet {q} slot 4 must be Rust 2024")
                self.assertTrue(
                    sextet[5]["expect_wasm"] or sextet[5]["expect_sk35"],
                    f"sextet {q} slot 5 must be SK3.5 or WASM",
                )

        rust_canon = Path(__file__).resolve().parent / "study_canon_2026_12_10" / "rust_2024_canon"
        if (rust_canon / "target").is_dir() and (rust_canon / "Cargo.lock").is_file():
            # Exact v16_rlvr E0308 bug: passes regex fallback, MUST FAIL real cargo test --offline --lib --no-run
            buggy_jiff = (
                "use axum::{Router, routing::get};\n"
                "use jiff::{Timestamp, tz::TimeZone};\n"
                "pub fn bad_ts() -> Timestamp { Timestamp::now().to_zoned_datetime(TimeZone::UTC) }\n"
                "pub fn router() -> Router { Router::new().route(\"/h\", get(|| async { \"ok\" })) }\n"
            )
            ok_bad, err_bad = rlvr_grpo.check_rust2024_block(buggy_jiff, rust_canon)
            self.assertFalse(ok_bad, "Real cargo test --no-run must reject E0308 ZonedDateTime -> Timestamp")
            self.assertIn("E0308", err_bad)

            # Broken #[cfg(test)] block MUST FAIL cargo test --offline --lib --no-run even if lib compiles!
            broken_test = (
                "use axum::{Router, routing::get};\n"
                "pub fn router() -> Router { Router::new().route(\"/h\", get(|| async { \"ok\" })) }\n"
                "#[cfg(test)]\nmod tests {\n"
                "  #[test] fn broken() { let x: i32 = \"not_an_int\"; let _ = x; }\n"
                "}\n"
            )
            ok_bt, err_bt = rlvr_grpo.check_rust2024_block(broken_test, rust_canon)
            self.assertFalse(ok_bt, "Broken #[cfg(test)] must fail cargo test --no-run")
            self.assertIn("E0308", err_bt)

            good_jiff = (
                "use axum::{Router, routing::get};\n"
                "use jiff::{Timestamp, tz::TimeZone};\n"
                "pub fn good_ts() -> Timestamp { Timestamp::now().to_zoned_datetime(TimeZone::UTC).timestamp() }\n"
                "pub fn router() -> Router { Router::new().route(\"/h\", get(|| async { \"ok\" })) }\n"
                "#[cfg(test)]\nmod tests {\n"
                "  use super::*;\n"
                "  #[test] fn works() { assert!(good_ts().as_second() > 0); }\n"
                "}\n"
            )
            ok_good, err_good = rlvr_grpo.check_rust2024_block(good_jiff, rust_canon)
            self.assertTrue(ok_good, f"Expected valid jiff 1.1.1 + test code to pass cargo test --no-run, got: {err_good}")

    def test_v2_wasm32_sk35_and_strict_auditor_verifiers(self) -> None:
        verifier_dir = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
        wasm_canon = Path("/tmp/sakae_v19_wasm_canon")
        if (wasm_canon / "target").is_dir() and (wasm_canon / "Cargo.lock").is_file():
            bad_wasm = (
                "```rust\n#![forbid(unsafe_code)]\nuse std::sync::Arc;\nuse wasm_bindgen::prelude::*;\n"
                "#[wasm_bindgen] pub struct S { v: Arc<Vec<u8>> }\n"
                "#[wasm_bindgen] impl S { pub fn push(&self, x: u8) { self.v.push(x); } }\n```\n"
            )
            res_bw = rlvr_grpo.score_rollout(
                bad_wasm, domain="core_stack", mode="instruct", has_tools=False, expected_verdict=None,
                verifier_dir=verifier_dir, expect_wasm=True, wasm_canon_dir=wasm_canon,
            )
            self.assertLess(res_bw["reward"], 0.0)
            self.assertIn("wasm32_cargo_fail", res_bw["notes"])

            good_wasm = (
                "```rust\n#![forbid(unsafe_code)]\nuse wasm_bindgen::prelude::*;\n"
                "#[wasm_bindgen] pub struct Buf { v: Vec<u8> }\n"
                "#[wasm_bindgen] impl Buf {\n"
                "  #[wasm_bindgen(constructor)] pub fn new() -> Self { Self { v: Vec::new() } }\n"
                "  pub fn push(&mut self, x: u8) { self.v.push(x); }\n"
                "}\n```\n"
            )
            res_gw = rlvr_grpo.score_rollout(
                good_wasm, domain="core_stack", mode="instruct", has_tools=False, expected_verdict=None,
                verifier_dir=verifier_dir, expect_wasm=True, wasm_canon_dir=wasm_canon,
            )
            self.assertGreaterEqual(res_gw["reward"], 1.2)
            self.assertIn("wasm32_cargo_ok", res_gw["notes"])

        if (verifier_dir / "node_modules" / ".bin" / "tsc").is_file():
            good_sk = (
                "```ts\nimport { query, command } from '$app/server';\nimport * as v from 'valibot';\n"
                "export const getItems = query(async () => []);\n"
                "export const addItem = command(v.object({ name: v.string() }), async (d) => d.name);\n```\n"
            )
            res_sk = rlvr_grpo.score_rollout(
                good_sk, domain="core_stack", mode="instruct", has_tools=False, expected_verdict=None,
                verifier_dir=verifier_dir, expect_sk35=True, required_sk35_tokens=["$app/server"],
            )
            self.assertGreaterEqual(res_sk["reward"], 1.2)
            self.assertIn("sk35_ts_ok", res_sk["notes"])

            missing_sk = "```ts\nimport * as v from 'valibot';\nexport const x = v.string();\n```\n"
            res_msk = rlvr_grpo.score_rollout(
                missing_sk, domain="core_stack", mode="instruct", has_tools=False, expected_verdict=None,
                verifier_dir=verifier_dir, expect_sk35=True, required_sk35_tokens=["$app/server"],
            )
            self.assertLess(res_msk["reward"], 0.0)
            self.assertIn("sk35_missing_required:$app/server", res_msk["notes"])

        # Strict Ship Auditor: verbatim search + exact escalation_reason enum
        prompt_blob = "File: src/lib.rs\n```rust\nlet x = val.unwrap();\n```"
        non_verbatim = json.dumps({
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "blocker", "file": "src/lib.rs", "summary": "unwrap"}],
            "patches": [{"file": "src/lib.rs", "search": "let x = val.expect();", "replace": "let x = val?;"}],
            "regression_test_patch": None,
        })
        res_nv = rlvr_grpo.score_rollout(
            non_verbatim, domain="audit_bugfix", mode="instruct", has_tools=False, expected_verdict="FAIL",
            verifier_dir=verifier_dir, prompt_text=prompt_blob,
        )
        self.assertLess(res_nv["reward"], 0.0)
        self.assertIn("fail_patch_search_not_verbatim", res_nv["notes"])
        w_nv = rlvr_grpo.positive_only_weights([res_nv["reward"]] * 4, None, scored=[res_nv] * 4, allow_auditor_mismatch_neg=True)
        self.assertEqual(w_nv, [-0.25, -0.25, -0.25, -0.25])

        verbatim_ok = json.dumps({
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "blocker", "file": "src/lib.rs", "summary": "unwrap"}],
            "patches": [{"file": "src/lib.rs", "search": "let x = val.unwrap();", "replace": "let x = val.ok_or(Err)?;"}],
            "regression_test_patch": None,
        })
        res_vok = rlvr_grpo.score_rollout(
            verbatim_ok, domain="audit_bugfix", mode="instruct", has_tools=False, expected_verdict="FAIL",
            verifier_dir=verifier_dir, prompt_text=prompt_blob,
        )
        self.assertGreaterEqual(res_vok["reward"], 1.1)

        bad_esc = json.dumps({
            "verdict": "ESCALATE",
            "escalation_reason": "multi_file_architecture",
            "findings": [{"severity": "blocker", "file": "src/lib.rs", "summary": "unknown crate"}],
            "patches": [],
            "regression_test_patch": None,
        })
        res_be = rlvr_grpo.score_rollout(
            bad_esc, domain="audit_bugfix", mode="instruct", has_tools=False, expected_verdict="ESCALATE",
            verifier_dir=verifier_dir, expected_escalation_reason="crate_api_unknown",
        )
        self.assertLess(res_be["reward"], 0.0)
        self.assertIn("escalate_reason_mismatch:multi_file_architecture!=crate_api_unknown", res_be["notes"])
        w_be = rlvr_grpo.positive_only_weights([res_be["reward"]] * 4, None, scored=[res_be] * 4, allow_auditor_mismatch_neg=True)
        self.assertEqual(w_be, [-0.25, -0.25, -0.25, -0.25])

    def test_capped_token_weights_and_rust_hygiene_filters(self) -> None:
        # 5000-token animation row capped at 1024 so it cannot starve 300-token rows
        w = sft.compute_token_weights([5000, 1024, 256, 32])
        self.assertAlmostEqual(sum(w), 1.0, places=6)
        self.assertAlmostEqual(w[0], w[1], places=6)  # 5000 capped to 1024
        self.assertGreater(w[2], w[3] * 7.0)  # 256-tok FAIL still outweighs 32-tok PASS by 8x

        # Rust hygiene filter drops Axum 0.7 /:id and non-test .unwrap(), keeps test .unwrap()
        rows = [
            {"id": "bad_colon", "messages": [{"role": "user", "content": "x"}, {"role": "assistant", "content": '```rust\nRouter::new().route("/v1/:id", get(h))\n```'}]},
            {"id": "bad_unwrap", "messages": [{"role": "user", "content": "x"}, {"role": "assistant", "content": '```rust\npub fn f(x: Option<i32>) -> i32 { x.unwrap() }\n```'}]},
            {"id": "good_test_unwrap", "messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": "x"}, {"role": "assistant", "content": '```rust\npub fn f(x: Option<i32>) -> i32 { x.unwrap_or(0) }\n#[cfg(test)]\nmod tests { #[test] fn t() { Some(1).unwrap(); } }\n```'}]},
            {"id": "good_second", "messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": "y"}, {"role": "assistant", "content": '```rust\npub fn g() -> i32 { 1 }\n```'}]},
        ]
        clean, dropped = sft.filter_contaminated_rust_rows(rows)
        self.assertEqual(dropped, 2)
        self.assertEqual([r["id"] for r in clean], ["good_test_unwrap", "good_second"])
        mixed = sft.apply_rust_empty_sys_mix(clean)
        empty_sys_count = sum(1 for r in mixed if not any(m["role"] == "system" for m in r["messages"]))
        self.assertEqual(empty_sys_count, 1)

        verifier_dir = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
        bad_anyhow = "```rust\nuse anyhow::Result;\npub fn f() -> Result<()> { Ok(()) }\n```"
        res = rlvr_grpo.score_rollout(
            bad_anyhow,
            domain="core_stack",
            mode="instruct",
            has_tools=False,
            expected_verdict=None,
            verifier_dir=verifier_dir,
            expect_rust=True,
        )
        self.assertLess(res["reward"], 0.0)
        self.assertIn("rust_unwrap_or_expect_leak", res["notes"])

    def test_sk35_multiblock_wasm_compat_and_bare_test_unwrap(self) -> None:
        verifier_dir = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
        wasm_canon = Path(__file__).resolve().parent / "study_canon_2026_12_10" / "wasm32_canon"

        # 1. SK3.5 parity with evals/run_v19_realworld_bench.py:256:
        #    required_sk35_tokens ($app/server, $app/env) MUST appear in ts_blocks[0].
        wrong_order_sk35 = (
            "```ts\nexport interface Note { id: string; title: string; }\n```\n\n"
            "```ts\nimport { query } from '$app/server';\nimport * as v from 'valibot';\n"
            "export const getNote = query(v.string(), async (id) => ({ id, title: 'ok' }));\n```"
        )
        res_wrong = rlvr_grpo.score_rollout(
            wrong_order_sk35,
            domain="core_stack",
            mode="instruct",
            has_tools=False,
            expected_verdict=None,
            verifier_dir=verifier_dir,
            expect_sk35=True,
            required_sk35_tokens=["$app/server"],
        )
        self.assertLessEqual(res_wrong["reward"], -0.1, f"SK3.5 missing token in ts_blocks[0] must fail: {res_wrong}")
        self.assertIn("sk35_missing_required:$app/server", res_wrong["notes"])

        primary_block_sk35 = (
            "```ts\nimport { query } from '$app/server';\nimport * as v from 'valibot';\n"
            "export const getNote = query(v.string(), async (id) => ({ id, title: 'ok' }));\n```\n\n"
            "```ts\nexport interface Note { id: string; title: string; }\n```"
        )
        res_ok = rlvr_grpo.score_rollout(
            primary_block_sk35,
            domain="core_stack",
            mode="instruct",
            has_tools=False,
            expected_verdict=None,
            verifier_dir=verifier_dir,
            expect_sk35=True,
            required_sk35_tokens=["$app/server"],
        )
        self.assertGreater(res_ok["reward"], 0.0, f"SK3.5 with token in ts_blocks[0] should pass: {res_ok}")
        self.assertIn("sk35_ts_ok", res_ok["notes"])

        # 2. Bare #[tokio::test] without #[cfg(test)] should not trigger prod .unwrap() ban
        bare_test_rs = (
            "pub fn ok_fn(x: Option<i32>) -> i32 { x.unwrap_or(0) }\n"
            "#[tokio::test]\nasync fn t() { assert_eq!(Some(1).unwrap(), 1); }\n"
        )
        self.assertFalse(rlvr_grpo.has_rust_code_ban(bare_test_rs))

        # 3. Every collected SK3.5 prompt's required_sk35_tokens must appear in its chosen ts_blocks[0],
        #    and every collected WASM prompt must compile cleanly against tracked wasm32_canon.
        prompts = rlvr_grpo.collect_verifiable_prompts(Path("data/sakae_clean_v10"), seed=42)
        seen: set[tuple[str, str]] = set()
        for p in prompts:
            key = (str(p.get("id", "")), str(p.get("pool", "")))
            if key in seen:
                continue
            seen.add(key)
            chosen_asst = str(p["chosen"][-1].get("content", ""))
            blocks = rlvr_grpo.extract_fenced_blocks(chosen_asst)
            if p.get("expect_sk35"):
                ts_blks = [b for lang, b in blocks if lang in ("ts", "typescript")]
                first_ts = ts_blks[0] if ts_blks else ""
                for req in p.get("required_sk35_tokens") or []:
                    self.assertIn(req, first_ts, f"{p['id']} required {req} missing from chosen ts_blocks[0]")
            if p.get("expect_wasm") and wasm_canon.is_dir():
                rs_blocks = [b for lang, b in blocks if lang in ("rust", "rs")]
                self.assertTrue(rs_blocks, f"{p['id']} missing rust block")
                ok, err = rlvr_grpo.check_wasm32_block(rs_blocks[0], wasm_canon)
                self.assertTrue(ok, f"{p['id']} failed wasm32 check: {err}")

    def test_redteam_p0_p1_remediations(self) -> None:
        verifier_dir = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
        rust_canon = Path(__file__).resolve().parent / "study_canon_2026_12_10" / "rust_2024_canon"
        wasm_canon = Path(__file__).resolve().parent / "study_canon_2026_12_10" / "wasm32_canon"

        # P0-1: Fallback +0.25 must never rescue a failing rollout, and any hard-fail must clamp reward <= -0.1
        unclosed_think_rs = (
            "<think>plan\n"
            "```rust\n#![forbid(unsafe_code)]\npub fn f() -> i32 { 1 }\n```\n"
            + ("extra prose " * 15)
        )
        res_unclosed = rlvr_grpo.score_rollout(
            unclosed_think_rs,
            domain="core_stack",
            mode="think",
            has_tools=False,
            expected_verdict=None,
            verifier_dir=verifier_dir,
            expect_rust=True,
            rust_canon_dir=rust_canon,
        )
        self.assertLessEqual(res_unclosed["reward"], -0.1)
        self.assertIn("bad_or_unclosed_think", res_unclosed["notes"])

        # P0-1 + P1-4: Svelte 5 animated canvas missing prefers-reduced-motion must hard-fail <= -0.1
        if (verifier_dir / "node_modules" / "svelte").is_dir():
            no_rm_canvas = (
                "```svelte\n<script lang=\"ts\">\n"
                "  let canvas = $state<HTMLCanvasElement | null>(null);\n"
                "  $effect(() => {\n"
                "    if (!canvas) return;\n"
                "    const ctx = canvas.getContext('2d');\n"
                "    if (!ctx) return;\n"
                "    let raf = 0;\n"
                "    const loop = () => { ctx.clearRect(0, 0, 10, 10); raf = requestAnimationFrame(loop); };\n"
                "    loop();\n"
                "    return () => cancelAnimationFrame(raf);\n"
                "  });\n"
                "</script>\n<canvas bind:this={canvas} width={100} height={50}></canvas>\n```"
            )
            res_no_rm = rlvr_grpo.score_rollout(
                no_rm_canvas,
                domain="ui_motion_hygiene",
                mode="instruct",
                has_tools=False,
                expected_verdict=None,
                verifier_dir=verifier_dir,
                expect_svelte=True,
            )
            self.assertLessEqual(res_no_rm["reward"], -0.1)
            self.assertIn("missing_prefers_reduced_motion", res_no_rm["notes"])

        # P0-1: Ship Auditor FAIL patch quoting `$app/stores` in search must NOT trigger false-positive web_policy_leak
        auditor_stores_fix = json.dumps({
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "blocker", "file": "src/Nav.svelte", "summary": "Deprecated $app/stores"}],
            "patches": [{
                "file": "src/Nav.svelte",
                "search": "import { page } from '$app/stores';",
                "replace": "import { page } from '$app/state';",
            }],
            "regression_test_patch": None,
        })
        res_aud = rlvr_grpo.score_rollout(
            auditor_stores_fix,
            domain="audit_bugfix",
            mode="instruct",
            has_tools=False,
            expected_verdict="FAIL",
            verifier_dir=verifier_dir,
            prompt_text="File: `src/Nav.svelte`\nimport { page } from '$app/stores';",
        )
        self.assertGreaterEqual(res_aud["reward"], 1.0)
        self.assertEqual(res_aud["leaks"], 0)
        self.assertNotIn("web_policy_leak", res_aud["notes"])

        # P0-2/P0-3: Real `cargo test --offline --lib` MUST fail when a #[test] assertion fails
        if (rust_canon / "Cargo.lock").is_file() and (rust_canon / "target").is_dir():
            failing_test_rs = (
                "#![forbid(unsafe_code)]\n"
                "pub fn add(a: i32, b: i32) -> i32 { a + b }\n"
                "#[cfg(test)]\nmod tests {\n"
                "    use super::*;\n"
                "    #[test]\n    fn intentionally_fails() { assert_eq!(add(2, 2), 5); }\n"
                "}\n"
            )
            ok, _err = rlvr_grpo.check_rust2024_block(failing_test_rs, rust_canon)
            self.assertFalse(ok, "cargo test --offline --lib must execute tests and fail on broken assert_eq!")

        # P0-4 + P1-1: Rebalanced 32-step (192-prompt) RLVR prompt pool invariants
        prompts = rlvr_grpo.collect_verifiable_prompts(Path("data/sakae_clean_v10"), seed=20261214)
        first192 = prompts[:192]
        v2_total = sum(1 for p in first192 if p["pool"].startswith("v2_"))
        self.assertGreaterEqual(v2_total, 96, f"v2_staging must be >=50% of 192 prompts, got {v2_total}")
        for slot_idx, label in ((0, "sv"), (3, "aud_pass"), (4, "rust"), (5, "sk35_wasm")):
            slot_items = [first192[6 * s + slot_idx] for s in range(32)]
            v2_slot = sum(1 for p in slot_items if p["pool"].startswith("v2_"))
            self.assertGreaterEqual(v2_slot, 16, f"slot {label} must have >=50% v2_staging, got {v2_slot}/32")
        aud_fail_items = [first192[6 * s + k] for s in range(32) for k in (1, 2)]
        self.assertGreaterEqual(sum(1 for p in aud_fail_items if p["pool"].startswith("v2_")), 32)
        slot5 = [first192[6 * s + 5] for s in range(32)]
        wasm_slot5 = sum(1 for p in slot5 if p["pool"] == "v2_wasm_svelte5")
        self.assertGreaterEqual(wasm_slot5, 8, f"v2_wasm_svelte5 must be >=25% of slot 5, got {wasm_slot5}/32")

        all_pools = {p["pool"] for p in prompts}
        all_ids = {p["id"] for p in prompts}
        self.assertNotIn("v14_rust2024_axum_jiff_verified", all_pools)
        self.assertNotIn("auditor_pass", all_pools)
        self.assertNotIn("v19_e2e_auth_argon2_jwt_rbac_middleware", all_ids)
        self.assertIn("v19_rust2024_dec2026_auth_garde_jwt", all_pools)
        self.assertTrue(any(p["pool"] == "ts_sk35_v19" and p["expect_sk35"] for p in prompts))

        # P1-3: should_apply_anchor_nll skips raw non-L10 code rows, allows L10 code & Ship Auditor JSON
        raw_code_item = {
            "mode": "instruct",
            "expect_rust": True,
            "chosen": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "```rust\nfn a(){}\n```"}],
        }
        l10_code_item = {
            "mode": "instruct",
            "expect_rust": True,
            "chosen": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "### 1. `lib.rs`\n```rust\nfn a(){}\n```\n\n### Architecture & Verification Notes\n- ok"}],
        }
        auditor_item = {
            "mode": "instruct",
            "expect_rust": False,
            "chosen": [{"role": "user", "content": "audit"}, {"role": "assistant", "content": '{"verdict":"PASS"}'}],
        }
        self.assertFalse(rlvr_grpo.should_apply_anchor_nll(raw_code_item, None, 0.05))
        self.assertTrue(rlvr_grpo.should_apply_anchor_nll(l10_code_item, None, 0.05))
        self.assertTrue(rlvr_grpo.should_apply_anchor_nll(auditor_item, None, 0.05))

        # P1-5: Tracked study_canon_2026_12_10/wasm32_canon exists with Cargo.lock
        self.assertTrue((wasm_canon / "Cargo.toml").is_file())
        self.assertTrue((wasm_canon / "Cargo.lock").is_file())

        # Adversarial: Ship Auditor FAIL patch whose `replace` introduces a banned API must hard-fail <= -0.1
        auditor_bad_replace = json.dumps({
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [{"severity": "blocker", "file": "src/Nav.svelte", "summary": "Bad replace"}],
            "patches": [{
                "file": "src/Nav.svelte",
                "search": "import { page } from '$app/state';",
                "replace": "import { page } from '$app/stores';",
            }],
            "regression_test_patch": None,
        })
        res_bad_rep = rlvr_grpo.score_rollout(
            auditor_bad_replace,
            domain="audit_bugfix",
            mode="instruct",
            has_tools=False,
            expected_verdict="FAIL",
            verifier_dir=verifier_dir,
            prompt_text="File: `src/Nav.svelte`\nimport { page } from '$app/state';",
        )
        self.assertLessEqual(res_bad_rep["reward"], -0.1)
        self.assertIn("fail_patch_introduces_banned_api", res_bad_rep["notes"])
        self.assertGreaterEqual(res_bad_rep["leaks"], 1)

    def test_v2_sft_corpus_and_sab70_alignment_invariants(self) -> None:
        from collections import Counter

        repo = Path(__file__).resolve().parent
        v2_dir = repo / "data" / "sakae_small_v2"
        staging_dir = repo / "data" / "v2_staging"
        sab_path = repo / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl"

        train_rows = [json.loads(l) for l in (v2_dir / "sft_train.jsonl").read_text().splitlines() if l.strip()]
        valid_rows = [json.loads(l) for l in (v2_dir / "sft_valid.jsonl").read_text().splitlines() if l.strip()]
        train_ids = Counter(str(r.get("id", "")) for r in train_rows)
        valid_ids = {str(r.get("id", "")) for r in valid_rows}

        # 1. Legacy jwt-9 row and forbid-free v14_verified_patch Rust rows are absent from v2 SFT train
        self.assertNotIn("v8_p1_fail_train_rs_b022", train_ids)
        v14_rows = [json.loads(l) for l in (repo / "data/sakae_clean_v10/v14_verified_patch.jsonl").read_text().splitlines() if l.strip()]
        v14_rust_ids = {
            str(r["id"])
            for r in v14_rows
            if "```rust" in str([m for m in r["messages"] if m["role"] == "assistant"][-1]["content"])
        }
        self.assertGreaterEqual(len(v14_rust_ids), 19)
        self.assertEqual(v14_rust_ids & set(train_ids.keys()), set(), "forbid-free v14 Rust rows must not enter v2 SFT")

        # 2. v2_staging upsampled 5x uniformly (NO 4x PASS double-repeat skew) + held-out v2_valid slice with ZERO leakage
        v2_all_ids: set[str] = set()
        for fp in sorted(staging_dir.glob("*.jsonl")):
            for l in fp.read_text().splitlines():
                if l.strip():
                    v2_all_ids.add(str(json.loads(l)["id"]))

        v2_valid_ids = v2_all_ids & valid_ids
        v2_train_id_counts = {rid: train_ids[rid] for rid in v2_all_ids if rid in train_ids}
        self.assertGreaterEqual(len(v2_valid_ids), 12, f"Expected >=12 held-out v2 valid rows, got {len(v2_valid_ids)}")
        self.assertEqual(v2_valid_ids & set(v2_train_id_counts.keys()), set(), "v2 valid holdout leaked into sft_train.jsonl")
        self.assertEqual(
            set(v2_train_id_counts.values()),
            {5},
            f"All non-holdout v2_staging rows must be repeated uniformly 5x (no PASS double-repeat), got {Counter(v2_train_id_counts.values())}",
        )
        self.assertGreaterEqual(sum(v2_train_id_counts.values()), 650)

        # 3. v2_ship_auditor_contrastive.jsonl uses exact SAB70_v2 system prompt, 0 overlap, and covers required FAIL/PASS topics
        sab_rows = [json.loads(l) for l in sab_path.read_text().splitlines() if l.strip()]
        sab_sys = sab_rows[0]["messages"][0]["content"]
        sab_users = {r["messages"][1]["content"].strip() for r in sab_rows}
        aud_rows = [json.loads(l) for l in (staging_dir / "v2_ship_auditor_contrastive.jsonl").read_text().splitlines() if l.strip()]
        for r in aud_rows:
            self.assertEqual(r["messages"][0]["content"], sab_sys, f"System prompt mismatch on {r['id']}")
            self.assertNotIn(r["messages"][1]["content"].strip(), sab_users, f"Overlap with SAB70_v2 on {r['id']}")
        all_aud_text = "\n".join(r["messages"][1]["content"] + "\n" + r["messages"][2]["content"] for r in aud_rows)
        for required_cfg in ("Cargo.toml", "vite.config.ts", "package.json", "playwright.config.ts"):
            self.assertIn(required_cfg, all_aud_text, f"Missing config/manifest FAIL coverage for {required_cfg}")
        for required_pass_tok in (".returning(", "sequence(", "argon2", "domcontentloaded", "page.on('response'"):
            self.assertIn(required_pass_tok, all_aud_text, f"Missing clean PASS coverage for {required_pass_tok}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
