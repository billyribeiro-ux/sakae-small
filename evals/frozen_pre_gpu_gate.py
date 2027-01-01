#!/usr/bin/env python3
"""
FROZEN PERMANENT PRE-GPU INVARIANT GATE (`evals/frozen_pre_gpu_gate.py`).

Read-only gate that EVERY RunPod launcher `.sh` MUST pass before provisioning GPU:
  1. Parses exact `--unified-jsonl`, `--image-root`, and `--grad-accum` from the `.sh` launcher.
  2. `exact_full_prompt_dups == 0` across 100% of `sft_train.jsonl`.
  3. `len(sft_train) % grad_accum == 0`.
  4. Real `sft.resolve_image_path()` check on 100% of VLM image references using the exact
     `--image-root` parsed from the `.sh` launcher.
  5. Hard numeric thresholds:
     - `median_think_words >= 60`
     - `0` banned legacy ID prefixes (`v2_u_rs_`, `v2_u_sv_`, `v1_stageA_mt_stop_`)
     - `0` supervised empty-think assistant turns in `mode == "think"` rows
  6. Runs `python3 sft.py --dry-run ...` with the exact parsed launcher arguments.

Usage:
  python3 evals/frozen_pre_gpu_gate.py --launcher runpod_v3_1_grounded_sft_rlvr.sh
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
import sft

BANNED_ID_PREFIXES = ("v2_u_rs_", "v2_u_sv_", "v1_stageA_mt_stop_")
MIN_MEDIAN_THINK_WORDS = 60


def parse_launcher_args(launcher: pathlib.Path) -> dict[str, Any]:
    txt = launcher.read_text(encoding="utf-8")
    # Resolve shell variables WORKSPACE, DATA_DIR, TRAIN_JSONL
    vars_map: dict[str, str] = {"WORKSPACE": str(REPO_ROOT)}
    for m in re.finditer(r'^([A-Z0-9_]+)="([^"]+)"', txt, re.MULTILINE):
        k, v = m.group(1), m.group(2)
        if k == "WORKSPACE":
            continue
        # Strip ${VAR:-default} wrapper if present
        dm = re.fullmatch(r"\$\{[A-Z0-9_]+:-([^}]+)\}", v)
        if dm:
            v = dm.group(1)
        for _ in range(4):
            for vk, vv in list(vars_map.items()):
                v = v.replace(f"${{{vk}}}", vv).replace(f"${vk}", vv)
        vars_map[k] = v

    def expand(val: str) -> str:
        out = val.strip().strip('"').strip("'")
        for _ in range(4):
            for vk, vv in vars_map.items():
                out = out.replace(f"${{{vk}}}", vv).replace(f"${vk}", vv)
        return out

    m_train = re.search(r"--unified-jsonl\s+(\S+)", txt)
    m_img = re.search(r"--image-root\s+(\S+)", txt)
    m_ga = re.search(r"--grad-accum\s+(\S+)", txt)
    if not m_train:
        raise ValueError(f"Launcher {launcher.name} missing --unified-jsonl")
    if not m_img:
        raise ValueError(f"Launcher {launcher.name} missing explicit --image-root")
    if not m_ga:
        raise ValueError(f"Launcher {launcher.name} missing --grad-accum")

    return {
        "unified_jsonl": pathlib.Path(expand(m_train.group(1))),
        "image_root": pathlib.Path(expand(m_img.group(1))),
        "grad_accum": int(expand(m_ga.group(1))),
    }


def normalized_user_prompt(row: dict[str, Any]) -> str:
    parts = []
    for m in row.get("messages", []):
        if m.get("role") == "user":
            c = m.get("content")
            parts.append(c.strip() if isinstance(c, str) else json.dumps(c, sort_keys=True, ensure_ascii=False))
    return "\n---\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser(description="Frozen permanent pre-GPU invariant gate")
    ap.add_argument("--launcher", type=pathlib.Path, required=True)
    args = ap.parse_args()

    launcher = args.launcher if args.launcher.is_absolute() else (REPO_ROOT / args.launcher)
    failures: list[str] = []

    # 0. Bash syntax check
    bproc = subprocess.run(["bash", "-n", str(launcher)], capture_output=True, text=True)
    if bproc.returncode != 0:
        failures.append(f"bash -n failed: {bproc.stderr.strip()}")

    parsed = parse_launcher_args(launcher)
    train_path: pathlib.Path = parsed["unified_jsonl"]
    image_root: pathlib.Path = parsed["image_root"]
    grad_accum: int = parsed["grad_accum"]

    rows = [json.loads(l) for l in train_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    # 1. Exact full-prompt duplicates == 0
    seen: set[str] = set()
    exact_dups = 0
    for r in rows:
        k = normalized_user_prompt(r)
        if k in seen:
            exact_dups += 1
        seen.add(k)
    if exact_dups != 0:
        failures.append(f"exact_full_prompt_dups={exact_dups} (must be 0)")

    # 2. Divisibility by grad_accum
    if len(rows) % grad_accum != 0:
        failures.append(f"len(sft_train)={len(rows)} % grad_accum={grad_accum} == {len(rows) % grad_accum} (must be 0)")

    # 3. 100% VLM resolve_image_path check using exact launcher --image-root
    vlm_resolved = 0
    vlm_missing = 0
    for r in rows:
        for m in r.get("messages", []):
            c = m.get("content")
            if isinstance(c, list):
                for part in c:
                    if isinstance(part, dict) and part.get("type") == "image":
                        try:
                            sft.resolve_image_path(str(part.get("image") or part.get("path") or ""), image_root)
                            vlm_resolved += 1
                        except FileNotFoundError:
                            vlm_missing += 1
    if vlm_missing != 0:
        failures.append(f"vlm_missing={vlm_missing} under image_root={image_root}")

    # 4. Banned legacy ID prefixes == 0
    banned_hits = [str(r.get("id", "")) for r in rows if str(r.get("id", "")).startswith(BANNED_ID_PREFIXES)]
    if banned_hits:
        failures.append(f"banned_legacy_id_prefixes={len(banned_hits)} (first 3: {banned_hits[:3]})")

    # 5. Median think words >= 60 AND 0 supervised empty-think turns in mode=='think' rows
    think_words: list[int] = []
    empty_think_turns = 0
    for r in rows:
        is_think_row = str(r.get("mode", "")).lower() == "think"
        for m in r.get("messages", []):
            if m.get("role") == "assistant":
                rc = (m.get("reasoning_content") or "").strip()
                c = m.get("content") or ""
                if not rc and isinstance(c, str):
                    mt = re.search(r"<think>(.*?)</think>", c, re.DOTALL)
                    rc = mt.group(1).strip() if mt else ""
                if rc:
                    think_words.append(len(rc.split()))
                elif is_think_row:
                    empty_think_turns += 1
    think_words.sort()
    median_think = think_words[len(think_words) // 2] if think_words else 0
    if median_think < MIN_MEDIAN_THINK_WORDS:
        failures.append(f"median_think_words={median_think} < {MIN_MEDIAN_THINK_WORDS}")
    if empty_think_turns != 0:
        failures.append(f"supervised_empty_think_turns={empty_think_turns} (must be 0)")

    # 6. Run real sft.py --dry-run
    dry_cmd = [
        sys.executable,
        str(REPO_ROOT / "sft.py"),
        "--dry-run",
        "--unified-jsonl",
        str(train_path),
        "--image-root",
        str(image_root),
        "--grad-accum",
        str(grad_accum),
        "--output-dir",
        "/tmp/sakae_dry_run_unused",
    ]
    dry_proc = subprocess.run(dry_cmd, capture_output=True, text=True)
    if dry_proc.returncode != 0:
        failures.append(f"sft.py --dry-run failed: {(dry_proc.stderr or dry_proc.stdout).strip()[:300]}")

    report = {
        "schema": "sakae-frozen-pre-gpu-gate-v1",
        "launcher": str(launcher),
        "verdict": "PASS" if not failures else "FAIL",
        "failures": failures,
        "metrics": {
            "train_rows": len(rows),
            "grad_accum": grad_accum,
            "train_mod_grad_accum": len(rows) % grad_accum,
            "exact_full_prompt_dups": exact_dups,
            "vlm_images_resolved": vlm_resolved,
            "vlm_images_missing": vlm_missing,
            "banned_legacy_id_count": len(banned_hits),
            "median_think_words": median_think,
            "supervised_empty_think_turns": empty_think_turns,
            "sft_dry_run_exit_code": dry_proc.returncode,
        },
    }
    print(json.dumps(report, indent=2))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
