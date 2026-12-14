"""Certification test suite for Sakae Clean v7 (`data/sakae_clean_v7/` + `sakae_small_config_clean_v7.json`)."""
from __future__ import annotations

import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
V7_DIR = PROJECT_ROOT / "data" / "sakae_clean_v7"
V7_CFG = PROJECT_ROOT / "trainer" / "sakae_small_config_clean_v7.json"


def test_v7_audit_receipt_exit_gate() -> None:
    receipt = json.loads((V7_DIR / "V7_AUDIT_RECEIPT.json").read_text(encoding="utf-8"))
    assert receipt["status"] == "PASSED"
    assert receipt["zero_benchmark_contamination"] is True
    assert receipt["svelte5_compiler_zero_warnings"]["passed"] is True
    assert receipt["svelte5_compiler_zero_warnings"].get("warnings_count", 0) == 0
    assert receipt["greenfield_compiler_summary"]["all_verified_pass"] is True
    assert receipt["policy_leaks"] == 0
    assert receipt["bench_marker_hits"] == 0
    assert receipt["bad_tokenizer_rows"] == 0
    assert receipt["vlm_integrity"]["unmasked_image_tokens_248056"] == 0
    assert receipt["disjointness"]["sft"]["valid_rows_ge_070_count"] == 0
    assert receipt["disjointness"]["divpo"]["valid_rows_ge_070_count"] == 0

    for split_key in ("divpo_train_pools_audit", "divpo_valid_pools_audit"):
        pools = receipt[split_key]
        assert len(pools) == 8
        for pname, pinfo in pools.items():
            assert pinfo["passed"] is True, f"{split_key}:{pname} failed"
            assert pinfo["post_tokenization_collapses"] == 0
            assert pinfo["axes"]["char_len"] < 1.0, f"{split_key}:{pname} char_len == 1.0"
            assert pinfo["axes"]["token_len"] < 1.0, f"{split_key}:{pname} token_len == 1.0"


def test_v7_release_manifest_and_cpu_check_data_receipts() -> None:
    manifest = json.loads((V7_DIR / "RELEASE_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["release"] == "sakae_clean_v7"
    assert manifest["status"] == "PASS"

    sft_chk = json.loads((V7_DIR / "SFT_CHECK_DATA_CPU.json").read_text(encoding="utf-8"))
    assert sft_chk["status"] == "PASSED"
    assert sft_chk["policy_leaks"] == 0
    assert sft_chk["truncated_tags"] == 0
    assert sft_chk["train_valid_prefix_overlap"] == 0
    assert sft_chk["visual_labels_masked"] is True
    assert sft_chk["vlm_image_decode_failures"] == 0

    div_chk = json.loads((V7_DIR / "DIVPO_CHECK_DATA_CPU.json").read_text(encoding="utf-8"))
    assert div_chk["status"] == "PASSED"
    assert div_chk["policy_leaks"] == 0
    assert div_chk["comparison_overlap"] == 0
    assert div_chk["truncated_tags"] == 0
    assert div_chk["divpo_valid_vlm_floor_passed"] is True
    assert div_chk["visual_labels_masked_verified"] is True
    assert div_chk["vlm_image_decode_failures"] == 0
    assert len(div_chk["enforced_pool_distinct_pairs"]) == 8
    for pname, cnt in div_chk["enforced_pool_distinct_pairs"].items():
        assert cnt >= 25, f"Enforced pool {pname} has {cnt} < 25 pairs"


def test_v7_stage2a_config_telemetry_backed_guards() -> None:
    cfg = json.loads(V7_CFG.read_text(encoding="utf-8"))
    sft = cfg["stage2a_sft"]
    assert sft["lr_min_guard"] <= sft["lr"] <= sft["lr_max_guard"]
    assert sft["lr"] < 9.0e-6
    assert sft["epochs"] == 1.0
    assert sft["weight_decay"] >= 0.05
    assert sft["max_overfit_gap"] == 0.2
    assert sft["max_base_to_sft_module_frob"] == 0.3
    assert sft["max_base_to_sft_frob"] == 2.3
    assert sft["max_base_to_sft_spectral"] == 0.28
    assert "v7_telemetry_rationale" in sft
