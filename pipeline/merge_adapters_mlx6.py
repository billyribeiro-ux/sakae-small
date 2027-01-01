#!/usr/bin/env python3
"""Exact lossless LoRA Model-Soup merger -> MLX6 exporter ($0 local).

Given multiple PEFT LoRA adapters trained from the exact same base model
(`Qwen/Qwen3.5-9B`, rev `c202236235762e1c871ad0ccb60c8ee5ba337b9a`) and weights
`w_1, w_2, ...`, builds an EXACT rank-summed PEFT adapter:
  A_cat = vstack([A_1, A_2, ...])
  B_cat = hstack([(w_1 * s_1 / s_out) * B_1, (w_2 * s_2 / s_out) * B_2, ...])
so `s_out * (B_cat @ A_cat) == sum_i w_i * s_i * (B_i @ A_i)` with ZERO SVD error,
then invokes `export_mlx6.export_mlx6()` directly (preserving all 333 frozen vision
tensors, 29 frozen MTP tensors, and BF16-vs-Q6 KL parity gate).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import tempfile

import mlx.core as mx

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import export_mlx6  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="Exact lossless LoRA soup merger -> MLX6")
    ap.add_argument("--spec", action="append", required=True, help="adapter_dir=weight (repeatable)")
    ap.add_argument("--output-dir", type=pathlib.Path, required=True)
    ap.add_argument("--temperature", type=float, default=0.35)
    args = ap.parse_args()

    items: list[tuple[pathlib.Path, float, dict, dict]] = []
    for raw in args.spec:
        p_str, w_str = raw.rsplit("=", 1)
        p = pathlib.Path(p_str)
        w = float(w_str)
        cfg = json.loads((p / "adapter_config.json").read_text(encoding="utf-8"))
        tensors = mx.load(str(p / "adapter_model.safetensors"))
        items.append((p, w, cfg, tensors))

    base_keys = set(items[0][3].keys())
    for p, _, _, t in items[1:]:
        if set(t.keys()) != base_keys:
            raise RuntimeError(f"Key mismatch in {p}")

    total_r = sum(int(cfg["r"]) for _, _, cfg, _ in items)
    # Use scale_out = 1.0 (alpha = total_r) and fold each adapter's (w_i * alpha_i / r_i) into B_i
    merged: dict[str, mx.array] = {}
    for k in sorted(base_keys):
        if k.endswith(".lora_A.weight"):
            # shape: (r, in_dim) -> concat along axis 0
            parts = [t[k].astype(mx.float32) for _, _, _, t in items]
            merged[k] = mx.concatenate(parts, axis=0).astype(mx.bfloat16)
        elif k.endswith(".lora_B.weight"):
            # shape: (out_dim, r) -> scale and concat along axis 1
            parts = []
            for _, w, cfg, t in items:
                s_i = float(cfg["lora_alpha"]) / float(cfg["r"])
                parts.append(t[k].astype(mx.float32) * (w * s_i))
            merged[k] = mx.concatenate(parts, axis=1).astype(mx.bfloat16)
        else:
            raise RuntimeError(f"Unexpected tensor key: {k}")

    out_cfg = dict(items[0][2])
    out_cfg["r"] = total_r
    out_cfg["lora_alpha"] = total_r  # scale_out = 1.0 exact

    with tempfile.TemporaryDirectory(prefix="sakae_soup_") as td:
        tmp_adp = pathlib.Path(td) / "soup_adapter"
        tmp_adp.mkdir()
        (tmp_adp / "adapter_config.json").write_text(json.dumps(out_cfg, indent=2) + "\n", encoding="utf-8")
        mx.save_safetensors(str(tmp_adp / "adapter_model.safetensors"), merged)
        receipt = export_mlx6.export_mlx6(tmp_adp, args.output_dir, temperature=args.temperature)
        receipt["soup_spec"] = [{"adapter": str(p), "weight": w} for p, w, _, _ in items]
        (args.output_dir / "EXPORT_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
