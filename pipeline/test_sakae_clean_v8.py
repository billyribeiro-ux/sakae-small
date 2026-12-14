#!/usr/bin/env python3
"""Unit tests for Sakae Clean v8 config, dataset receipts, and generators."""
from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
V8_DATA_DIR = REPO_ROOT / "data" / "sakae_clean_v8"
V8_CFG_PATH = REPO_ROOT / "trainer" / "sakae_small_config_clean_v8.json"


def test_v8_config_hyperparameters_within_guards() -> None:
    cfg = json.loads(V8_CFG_PATH.read_text(encoding="utf-8"))
    sft = cfg["stage2a_sft"]
    div = cfg["stage2b_divpo"]
    assert sft["lr_min_guard"] <= sft["lr"] <= sft["lr_max_guard"]
    assert sft["lr"] == 8.5e-6
    assert sft["weight_decay"] == 0.04
    assert sft["epochs"] == 1.0
    assert sft["max_overfit_gap"] == 0.2
    assert sft["max_base_to_sft_module_frob"] == 0.3

    assert div["lr_min_guard"] <= div["lr"] <= div["lr_max_guard"]
    assert div["lr"] == 1.8e-6
    assert div["beta_min_guard"] <= div["beta"] <= div["beta_max_guard"]
    assert div["beta"] == 1.5
    assert div["nll_weight_min_guard"] <= div["nll_weight"] <= div["nll_weight_max_guard"]
    assert div["nll_weight"] == 0.35
    assert div["quarter_epoch_slots"] == ["ep0_25", "ep0_50", "ep0_75", "ep1_00"]


def test_v8_audit_receipt_and_no_shortcuts() -> None:
    rec = json.loads((V8_DATA_DIR / "V8_AUDIT_RECEIPT.json").read_text(encoding="utf-8"))
    assert rec["status"] == "PASSED"
    assert rec["zero_benchmark_contamination"] is True
    assert rec["policy_leaks"] == 0
    assert rec["auditor_strict_json_errors"] == 0
    assert rec["e2e_gate_errors"] == 0
    assert rec["svelte5_compiler_zero_warnings"]["passed"] is True
    assert rec["svelte5_compiler_zero_warnings"]["warnings_count"] == 0
    assert rec["greenfield_compiler_summary"]["all_verified_pass"] is True
    assert rec["vlm_integrity"]["unmasked_image_tokens_248056"] == 0

    # Verify rebalanced Pillar 1 verdicts (180 FAIL / 150 PASS / 90 ESCALATE)
    pv = rec["pillar1_verdicts_train"]
    assert pv["FAIL"] == 180
    assert pv["PASS"] == 150
    assert pv["ESCALATE"] == 90

    # Verify NO DivPO pool has a length/token/lex shortcut
    assert rec["divpo_train_pools_failed"] == []
    assert rec["divpo_valid_pools_failed"] == []
    for split_key in ("divpo_train_pools_audit", "divpo_valid_pools_audit"):
        for pool_name, info in rec[split_key].items():
            assert info["passed"] is True, f"{split_key}.{pool_name} failed"
            assert info["max_axis"] <= 0.65, f"{split_key}.{pool_name} max_axis={info['max_axis']}"


def test_v8_cpu_check_data_receipts() -> None:
    sft_cpu = json.loads((V8_DATA_DIR / "SFT_CHECK_DATA_CPU.json").read_text(encoding="utf-8"))
    div_cpu = json.loads((V8_DATA_DIR / "DIVPO_CHECK_DATA_CPU.json").read_text(encoding="utf-8"))
    assert sft_cpu["status"] == "PASSED"
    assert sft_cpu["policy_leaks"] == 0
    assert sft_cpu["train_valid_prefix_overlap"] == 0
    assert sft_cpu["visual_labels_masked"] is True

    assert div_cpu["status"] == "PASSED"
    assert div_cpu["policy_leaks"] == 0
    assert div_cpu["comparison_overlap"] == 0
    assert div_cpu["divpo_valid_vlm_floor_passed"] is True
    assert div_cpu["visual_labels_masked_verified"] is True
