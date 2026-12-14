#!/usr/bin/env python3
"""Unit tests for evals/run_sakae_small_extra_suites.py (zero holdout content inspection)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
if str(EVALS_DIR) not in sys.path:
    sys.path.insert(0, str(EVALS_DIR))

import run_sakae_small_extra_suites as extra  # noqa: E402


def test_pct_to_frac_handles_percent_and_fraction() -> None:
    assert extra._pct_to_frac(70.0) == 0.7
    assert extra._pct_to_frac(17.5) == 0.175
    assert extra._pct_to_frac(0.75) == 0.75
    assert extra._pct_to_frac(0.0) == 0.0
    assert extra._pct_to_frac(100.0) == 1.0


def test_eval_44_bundle_v2_has_44_canonical_messages() -> None:
    if not extra.EVAL_44_BUNDLE_PATH.is_file():
        import pytest
        pytest.skip(f"External sibling bundle not present: {extra.EVAL_44_BUNDLE_PATH}")
    rows = extra.load_eval_44_bundle()
    assert len(rows) == 44
    ids = [str(r["id"]) for r in rows]
    assert len(set(ids)) == 44
    for r in rows:
        msgs = r["messages"]
        assert len(msgs) >= 2
        assert msgs[0]["role"] == "system"
        assert msgs[1]["role"] == "user"
        # Canonical bundle includes full manifest + reference docs (>2000 chars)
        assert len(msgs[0]["content"]) > 2000


def test_compute_combined_fin_length_rate(tmp_path: Path) -> None:
    f1 = tmp_path / "sab70.jsonl"
    f2 = tmp_path / "eval44.jsonl"
    f3 = tmp_path / "arena20.jsonl"

    f1.write_text("\n".join(json.dumps({"finish_reason": "stop"}) for _ in range(70)) + "\n", encoding="utf-8")
    f2.write_text(
        "\n".join(json.dumps({"finish_reason": "length" if i < 2 else "stop"}) for i in range(44)) + "\n",
        encoding="utf-8",
    )
    f3.write_text(
        "\n".join(json.dumps({"finish_reason": "length" if i < 4 else "stop"}) for i in range(20)) + "\n",
        encoding="utf-8",
    )

    res = extra.compute_combined_fin_length_rate([f1, f2, f3])
    assert res["total"] == 134
    assert res["length"] == 6
    assert res["fin_length_rate"] == round(6 / 134, 4)
    assert res["per_file"]["sab70.jsonl"] == {"total": 70, "length": 0}
    assert res["per_file"]["eval44.jsonl"] == {"total": 44, "length": 2}
    assert res["per_file"]["arena20.jsonl"] == {"total": 20, "length": 4}
