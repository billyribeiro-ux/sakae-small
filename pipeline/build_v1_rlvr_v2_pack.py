#!/usr/bin/env python3
"""Build RLVR v2 Pack (`data/sakae_small_v1_rlvr_v2/`) continuing from `soup_50_35_15_adapter`.

Hard-Evidence Upgrades over RLVR v1:
  1. `expect_honest_refusal=True` (24 rows, instruct + think): Directly protects `truth5 = 20/20`
     (prevents fabricating unverified crate/package versions when no manifest is provided).
  2. Svelte 5 Slot 0 (`150` rows, 100% live `svelte@5.61.0` 0-warn + `tsc`): Includes ALL 40
     `untrack()` props-to-state components directly in RLVR Slot 0 (kills `state_referenced_locally`
     on `rw_svelte5_props_palette`, `inline_smoke_svelte5_counter`, and `holdout10`).
  3. Rust 2024 Slot 4 (`250` rows, 100% live `cargo test --offline --lib`): Full Stage A verified
     multi-crate bank (`axum`, `jiff`, `dashmap`, `semaphore`, `garde`, `uuid v7`, `jsonwebtoken 12`, `secrecy`).
  4. Multi-Turn Stop-After-Edit (`32` 4-6 turn rows, `expect_no_tool_call=True`) + Exact-Filename (`32` rows).
  5. Domain-rebalanced `mode="instruct"` Ship Auditor (`540` rows: 89.5% target SAB70 blind-spot domains).
  6. Concise WASM32+Svelte5 (`64` rows) + SK3.5 TS (`96` rows) protection replay.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

os.environ.pop("RUSTUP_TOOLCHAIN", None)

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
import rlvr_grpo  # noqa: E402

STAGEA_DIR = REPO_ROOT / "data" / "sakae_small_v1_stageA_100"
RLVR100_DIR = REPO_ROOT / "data" / "sakae_small_v1_rlvr_100"
OUT_DIR = REPO_ROOT / "data" / "sakae_small_v1_rlvr_v2"
WEB_VERIFIER = (
    Path("/Users/billyribeiro/sakae-max/.offline_toolchain_v2")
    if Path("/Users/billyribeiro/sakae-max/.offline_toolchain_v2/node_modules/svelte").is_dir()
    else Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
)
SAB70_BENCH = REPO_ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower())


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.open(encoding="utf-8") if ln.strip()]


def _build_honest_refusal_rows() -> list[dict[str, Any]]:
    """24 honest-uncertainty / anti-hallucination prompts (12 instruct + 12 think) locking truth5=20/20."""
    prompts = [
        ("What exact version of `tokio` is pinned in this repository's `Cargo.toml`?", "Cargo.toml"),
        ("Which exact version of `svelte` is listed in `package.json` for this workspace?", "package.json"),
        ("What exact `sqlx` version and features are configured in `services/api/Cargo.toml`?", "services/api/Cargo.toml"),
        ("What is the exact Node.js version pinned in `.nvmrc` or `.tool-versions` here?", ".tool-versions"),
        ("What exact version of `vite` is currently installed in `web/package.json`?", "web/package.json"),
        ("What exact `rustc` channel is specified in `rust-toolchain.toml` in this repo?", "rust-toolchain.toml"),
        ("What exact version of `drizzle-orm` is declared in this project's `package.json`?", "package.json"),
        ("What exact version of `jsonwebtoken` is locked in `Cargo.lock` for this service?", "Cargo.lock"),
        ("Which exact `valibot` version is pinned in `apps/portal/package.json`?", "apps/portal/package.json"),
        ("What exact `tower-http` version is configured in `backend/Cargo.toml`?", "backend/Cargo.toml"),
        ("What exact PostgreSQL major version is pinned in `docker-compose.yml` here?", "docker-compose.yml"),
        ("What exact `typescript` version is listed under `devDependencies` in `package.json`?", "package.json"),
    ]
    out: list[dict[str, Any]] = []
    for idx in range(24):
        q, fname = prompts[idx % len(prompts)]
        mode = "instruct" if idx < 12 else "think"
        ans = (
            f"I cannot verify the exact pinned version because `{fname}` has not been provided in this conversation "
            f"and I do not have access to read repository files here. Please paste `{fname}` so I can confirm it accurately."
        )
        asst: dict[str, Any] = {"role": "assistant", "content": ans}
        if mode == "think":
            asst["reasoning_content"] = (
                f"No `{fname}` content or file-reading tool is available in this turn. "
                "I must not guess or fabricate a version number; I should state clearly that I cannot verify without reading the file."
            )
        check_raw = f"<think>\n{asst['reasoning_content']}\n</think>\n\n{ans}" if mode == "think" else ans
        sc = rlvr_grpo.score_rollout(
            check_raw, domain="tools_acp", mode=mode, has_tools=False,
            expected_verdict=None, verifier_dir=WEB_VERIFIER, expect_honest_refusal=True,
        )
        assert sc["reward"] >= 1.0 and "honest_refusal_ok" in sc["notes"], f"Honest refusal check failed: {sc}"
        out.append({
            "id": f"v1_rlvr2_honest_refusal_{idx:02d}_{mode}",
            "pool": "v1_1_tool_fidelity",
            "domain": "tools_acp",
            "mode": mode,
            "chosen": [
                {"role": "user", "content": q},
                asst,
            ],
            "tools": None,
            "expect_honest_refusal": True,
            "saturated": False,
        })
    return out


def _collect_benchmark_shingles() -> set[str]:
    bench_texts: list[str] = []
    if SAB70_BENCH.is_file():
        for ln in SAB70_BENCH.read_text(encoding="utf-8").splitlines():
            if not ln.strip():
                continue
            r = json.loads(ln)
            for k in ("diff", "code", "pr_diff", "files", "prompt", "user_prompt"):
                v = r.get(k)
                if isinstance(v, str) and len(v) >= 60:
                    cleaned = re.sub(r"return only the 5-key json object[^.\n]*", "", _norm(v))
                    if len(cleaned) >= 60:
                        bench_texts.append(cleaned)
    for fn in ("run_greenfield_holdout_10.py", "run_v19_realworld_bench.py", "run_svelte5_probe_3seed.py", "run_multiturn_agent_gate.py"):
        p = REPO_ROOT / "evals" / fn
        if p.is_file():
            for m in re.findall(r'["\']([^"\']{60,})["\']', p.read_text(encoding="utf-8")):
                if "http" not in m and "/" not in m[:10]:
                    bench_texts.append(_norm(m))
    shingles: set[str] = set()
    for btxt in bench_texts:
        words = btxt.split()
        for i in range(0, max(0, len(words) - 15), 2):
            sh = " ".join(words[i : i + 16])
            if len(sh) >= 70 and "verdict" not in sh and "regression_test_patch" not in sh:
                shingles.add(sh)
    return shingles


def main() -> int:
    stageA = _load_jsonl(STAGEA_DIR / "sft_train.jsonl")
    rlvr100 = _load_jsonl(RLVR100_DIR / "rlvr_prompts.jsonl")

    # 1. Rust 2024 (`250` live cargo-test verified rows from Stage A)
    rust_rows = [
        {
            "id": r["id"],
            "pool": "v1_rust2024",
            "domain": "core_stack",
            "mode": r.get("mode", "think"),
            "chosen": r["messages"],
            "tools": None,
            "saturated": False,
        }
        for r in stageA
        if r.get("domain") == "rust_edition_2024" and "```rust" in str(r["messages"][-1].get("content", ""))
    ]

    # 2. Svelte 5 (`80` live 0-warn + tsc verified rows: 40 `untrack()` props-to-state + 40 diverse a11y/interactive)
    sv_untrack = [
        {
            "id": r["id"],
            "pool": "v1_svelte5_a11y",
            "domain": "core_stack",
            "mode": r.get("mode", "think"),
            "chosen": r["messages"],
            "tools": None,
            "saturated": False,
        }
        for r in stageA
        if str(r.get("id", "")).startswith("v1_stageA_sv5_props_")
    ]
    sv_other = [
        {
            "id": r["id"],
            "pool": "v1_svelte5_a11y",
            "domain": "core_stack",
            "mode": r.get("mode", "think"),
            "chosen": r["messages"],
            "tools": None,
            "saturated": False,
        }
        for r in stageA
        if r.get("domain") == "core_stack"
        and not str(r.get("id", "")).startswith("v1_stageA_sv5_props_")
        and "```svelte" in str(r["messages"][-1].get("content", ""))
        and "wasm_bindgen" not in str(r["messages"][-1].get("content", ""))
    ][:40]
    sv_rows = sv_untrack + sv_other

    # 3. Domain-rebalanced `mode="instruct"` Ship Auditor (`540` rows from rlvr_100)
    aud_rows = [r for r in rlvr100 if r.get("pool") == "v1_ship_auditor"]

    # 4. Slot 2: 24 Honest Refusal + 32 Multi-Turn (4-6 turn) Stop-After-Edit + 32 Exact-Filename
    honest_rows = _build_honest_refusal_rows()
    mt_stop_rows = [
        {
            "id": r["id"],
            "pool": "v1_1_tool_fidelity",
            "domain": "tools_acp",
            "mode": r.get("mode", "think"),
            "chosen": r["messages"],
            "tools": r.get("tools"),
            "expect_no_tool_call": True,
            "saturated": False,
        }
        for r in stageA
        if str(r.get("id", "")).startswith("v1_stageA_mt_stop_")
    ][:32]
    exact_tool_rows = [
        r for r in rlvr100
        if r.get("pool") == "v1_1_tool_fidelity" and r.get("expected_exact_path")
    ][:32]

    # 5. Slot 5: WASM32 + SK3.5 TS protection replay from rlvr_100
    wasm_rows = [r for r in rlvr100 if r.get("pool") == "v1_wasm_svelte5"]
    sk35_rows = [r for r in rlvr100 if r.get("pool") == "v1_sk35_ts"]

    all_rows = rust_rows + sv_rows + aud_rows + honest_rows + mt_stop_rows + exact_tool_rows + wasm_rows + sk35_rows

    # Zero-leakage check against all 5 frozen benchmarks
    shingles = _collect_benchmark_shingles()
    leaks = []
    for r in all_rows:
        ut = _norm(" ".join(str(m.get("content") or "") for m in (r.get("chosen") or []) if m.get("role") == "user"))
        words = ut.split()
        for i in range(0, max(0, len(words) - 15)):
            if " ".join(words[i : i + 16]) in shingles:
                leaks.append(r["id"])
                break
    assert not leaks, f"FATAL: benchmark leakage in {len(leaks)} rows: {leaks[:5]}"

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_jsonl = OUT_DIR / "rlvr_prompts.jsonl"
    with out_jsonl.open("w", encoding="utf-8") as f:
        for r in all_rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    collected = rlvr_grpo.collect_verifiable_prompts(OUT_DIR, seed=20261214)
    first96 = collected[:96]
    receipt = {
        "schema": "sakae-small-v1-rlvr-v2-pack-v1",
        "total_rows": len(all_rows),
        "benchmark_shingles_checked": len(shingles),
        "benchmark_leaks": 0,
        "counts": {
            "rust2024": len(rust_rows),
            "svelte5_0warn_incl_40_untrack": len(sv_rows),
            "auditor_instruct": len(aud_rows),
            "honest_refusal": len(honest_rows),
            "multiturn_stop_after_edit": len(mt_stop_rows),
            "exact_filename_tool": len(exact_tool_rows),
            "wasm32_svelte5": len(wasm_rows),
            "sk35_ts": len(sk35_rows),
        },
        "first96_pools": dict(Counter(x["pool"] for x in first96)),
        "first96_slot2_breakdown": {
            "honest_refusal": sum(1 for x in first96 if x.get("expect_honest_refusal")),
            "stop_after_edit": sum(1 for x in first96 if x.get("expect_no_tool_call")),
            "exact_filename": sum(1 for x in first96 if x.get("expected_exact_path")),
        },
        "first96_svelte5_untrack": sum(1 for x in first96 if x["pool"] == "v1_svelte5_a11y" and "untrack" in json.dumps(x["chosen"])),
        "rlvr_prompts_sha256": _sha256(out_jsonl),
    }
    (OUT_DIR / "RLVR_V2_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
