#!/usr/bin/env python3
"""Interpolate matching LoRA tensors and record provenance.
This computes a candidate blend. Select it only after independent evaluation."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
from typing import Any


def soup_adapters(adapter_a: pathlib.Path, adapter_b: pathlib.Path, weight_a: float, out_dir: pathlib.Path) -> dict[str, Any]:
    from safetensors import safe_open
    from safetensors.numpy import save_file
    import numpy as np

    if not (0.0 < weight_a < 1.0):
        raise ValueError(f"weight_a must be in (0, 1), got {weight_a}")
    weight_b = 1.0 - weight_a

    cfg_a = json.loads((adapter_a / "adapter_config.json").read_text(encoding="utf-8"))
    cfg_b = json.loads((adapter_b / "adapter_config.json").read_text(encoding="utf-8"))
    if cfg_a.get("r") != cfg_b.get("r") or cfg_a.get("lora_alpha") != cfg_b.get("lora_alpha"):
        raise RuntimeError(f"Incompatible LoRA configs: {cfg_a} vs {cfg_b}")

    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError("Use a new output directory")
    for key in ("base_model_name_or_path","target_modules","use_dora","use_rslora","peft_type","rank_pattern","alpha_pattern"):
        if cfg_a.get(key)!=cfg_b.get(key):
            raise RuntimeError(f"Incompatible {key}")
    st_a = adapter_a / "adapter_model.safetensors"
    st_b = adapter_b / "adapter_model.safetensors"
    merged: dict[str, Any] = {}
    with safe_open(str(st_a), framework="numpy") as fa, safe_open(str(st_b), framework="numpy") as fb:
        keys_a = set(fa.keys())
        keys_b = set(fb.keys())
        if keys_a != keys_b:
            raise RuntimeError(f"Tensor key mismatch: diff={len(keys_a ^ keys_b)}")
        for k in sorted(keys_a):
            if "visual" in k or ".mtp." in k or k.startswith("mtp."):
                raise RuntimeError(f"Frozen vision/MTP tensor found in adapter: {k}")
            ta = fa.get_tensor(k)
            tb = fb.get_tensor(k)
            if ta.shape!=tb.shape or ta.dtype!=tb.dtype or not np.isfinite(ta).all() or not np.isfinite(tb).all():
                raise ValueError(f"Incompatible or nonfinite tensor {k}")
            blended = (weight_a * ta.astype(np.float32) + weight_b * tb.astype(np.float32)).astype(ta.dtype)
            if not np.isfinite(blended).all():
                raise ValueError(f"Nonfinite blend {k}")
            merged[k] = blended

    out_dir.mkdir(parents=True, exist_ok=True)
    out_st = out_dir / "adapter_model.safetensors"
    save_file(merged, str(out_st))
    shutil.copy2(adapter_a / "adapter_config.json", out_dir / "adapter_config.json")
    receipt = {
        "schema": "sakae-v4-lora-pareto-soup-v1",
        "adapter_a": str(adapter_a),
        "adapter_b": str(adapter_b),
        "method":"linear interpolation of LoRA factors, not an exact delta blend",
        "source_sha256":[hashlib.sha256(st.read_bytes()).hexdigest() for st in (st_a,st_b)],
        "weight_a": weight_a,
        "weight_b": round(weight_b, 4),
        "tensor_count": len(merged),
        "sha256": hashlib.sha256(out_st.read_bytes()).hexdigest(),
    }
    (out_dir / "SOUP_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return receipt


def main() -> int:
    ap = argparse.ArgumentParser(description="Blend two compatible LoRA safetensors adapters")
    ap.add_argument("--adapter-a", type=pathlib.Path, required=True)
    ap.add_argument("--adapter-b", type=pathlib.Path, required=True)
    ap.add_argument("--weight-a", type=float, default=0.7)
    ap.add_argument("--out-dir", type=pathlib.Path, required=True)
    args = ap.parse_args()
    print(json.dumps(soup_adapters(args.adapter_a, args.adapter_b, args.weight_a, args.out_dir), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
