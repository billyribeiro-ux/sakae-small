#!/usr/bin/env python3
"""Fuse language LoRA, check bit-specific KL and reload staged MLX before publication."""
from __future__ import annotations

import argparse
import datetime
import gc
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np

MODEL_ID = "Qwen/Qwen3.5-9B"
MODEL_REV = "c202236235762e1c871ad0ccb60c8ee5ba337b9a"
CT_SHA256 = "a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715"
LOCK_SHA256 = "3d91c980a363286960e56c2a0425db68410b58a1e8edda23c3b0106b3b7a5fed"

EXPECTED_LORA_MODULES = 248
EXPECTED_LORA_TENSORS = 496
EXPECTED_VISUAL_TENSORS = 333
EXPECTED_MTP_SOURCE_TENSORS = 15
EXPECTED_MTP_QUANTIZED_TENSORS = 29
Q_BITS, Q_GROUP_SIZE, Q_MODE = 6, 64, "affine"
KL_LIMITS = {8:(0.002,0.005),6:(0.008,0.015)}
MAX_MEAN_KL, MAX_PEAK_KL = KL_LIMITS[6]

_MTP_QUANT_PROJ_RE = re.compile(r"^language_model\.mtp\.layers\.\d+\.(?:mlp|self_attn)\.\w+_proj\.weight$")
_MTP_RMSNORM_RE = re.compile(
    r"^language_model\.mtp\.(?:pre_fc_norm_(?:embedding|hidden)|norm|layers\.\d+\."
    r"(?:input_layernorm|post_attention_layernorm|self_attn\.[qk]_norm))\.weight$"
)
_CAL_PROMPTS = [
    "Inspect package.json and explain the Vite 8 sveltekit({}) configuration.",
    "Write a minimal Svelte 5 $state counter component.",
    "Audit an Axum 0.8 handler for missing auth checks.",
    "Debug a Svelte 5 route that overflows at 320px after switching tabs.",
    "Add an animation with cancellation and a reduced-motion fallback.",
    "Find and repair a double-submit race and write the regression test.",
    "Implement a tenant-scoped Drizzle mutation using a transaction.",
    "Plan a workspace edit after a file read failed with a stale path.",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_base_snapshot(explicit: Path | None = None) -> Path:
    if explicit is not None and explicit.is_dir():
        return explicit
    rel = Path(f"models--{MODEL_ID.replace('/', '--')}") / "snapshots" / MODEL_REV
    for root in (
        os.environ.get("HF_HUB_CACHE", ""),
        str(Path(os.environ["HF_HOME"]) / "hub") if os.environ.get("HF_HOME") else "",
        str(Path.home() / ".cache" / "huggingface" / "hub"),
    ):
        if root and (Path(root) / rel).is_dir():
            return Path(root) / rel
    raise FileNotFoundError(f"Pinned HF snapshot not found locally: {MODEL_ID}@{MODEL_REV}")


def compute_bf16_vs_q6_kl(
    bf16_logits: list[np.ndarray],
    q6_logits: list[np.ndarray],
    *,
    max_mean_kl: float = MAX_MEAN_KL,
    max_peak_kl: float = MAX_PEAK_KL,
) -> dict[str, Any]:
    if not bf16_logits or len(bf16_logits) != len(q6_logits):
        raise ValueError("KL input length mismatch")
    kls: list[float] = []
    for l_bf, l_q6 in zip(bf16_logits, q6_logits):
        a = np.asarray(l_bf, dtype=np.float64).reshape(-1)
        b = np.asarray(l_q6, dtype=np.float64).reshape(-1)
        if a.shape != b.shape or not (np.all(np.isfinite(a)) and np.all(np.isfinite(b))):
            raise ValueError("Non-finite logits in KL parity check")
        a -= np.max(a)
        b -= np.max(b)
        log_p = a - np.log(np.sum(np.exp(a)))
        log_q = b - np.log(np.sum(np.exp(b)))
        kls.append(max(0.0, float(np.sum(np.exp(log_p) * (log_p - log_q)))))
    mean_kl, peak_kl = float(sum(kls) / len(kls)), float(max(kls))
    passed = math.isfinite(mean_kl) and math.isfinite(peak_kl) and mean_kl <= max_mean_kl and peak_kl <= max_peak_kl
    return {
        "prompts_checked": len(kls),
        "mean_kl": round(mean_kl, 6),
        "max_kl": round(peak_kl, 6),
        "max_mean_kl_contract": max_mean_kl,
        "max_peak_kl_contract": max_peak_kl,
        "bf16_vs_q6_kl_parity_passed": bool(passed),
    }


def convert_peft_to_mlx(peft_dir: Path, mlx_dir: Path, *, expected_tensors: int = EXPECTED_LORA_TENSORS) -> dict[str, Any]:
    import mlx.core as mx

    cfg = json.loads((peft_dir / "adapter_config.json").read_text(encoding="utf-8"))
    if cfg.get("use_rslora"):
        raise ValueError("use_rslora must be False")
    r, alpha = int(cfg["r"]), int(round(float(cfg["lora_alpha"])))
    scale = float(alpha) / float(r)

    peft_w = mx.load(str(peft_dir / "adapter_model.safetensors"))
    mlx_w: dict[str, Any] = {}
    rel_keys: set[str] = set()
    visual_keys = 0

    for k, v in sorted(peft_w.items()):
        if "visual" in k or "vision_tower" in k:
            visual_keys += 1
        if not bool(mx.all(mx.isfinite(v)).item()):
            raise ValueError(f"Non-finite PEFT weight: {k}")
        rest = k
        for pref in (
            "base_model.model.model.language_model.",
            "base_model.model.language_model.model.",
            "base_model.model.model.",
            "base_model.model.",
        ):
            if rest.startswith(pref):
                rest = rest[len(pref) :]
                break
        if rest.endswith(".lora_A.weight"):
            submod = rest[: -len(".lora_A.weight")]
            mlx_key = f"language_model.model.{submod}.lora_a"
        elif rest.endswith(".lora_B.weight"):
            submod = rest[: -len(".lora_B.weight")]
            mlx_key = f"language_model.model.{submod}.lora_b"
        else:
            raise ValueError(f"Unexpected PEFT key: {k}")
        parts = submod.split(".")
        if not (parts[0] == "layers" and parts[1].isdigit()):
            raise ValueError(f"Unexpected LoRA submod: {submod}")
        rel_keys.add(".".join(parts[2:]))
        mlx_w[mlx_key] = mx.transpose(v)

    if visual_keys != 0:
        raise ValueError(f"Vision tower contaminated: {visual_keys} visual LoRA keys")
    if len(mlx_w) != expected_tensors:
        raise ValueError(f"Expected {expected_tensors} LoRA tensors, got {len(mlx_w)}")

    mlx_dir.mkdir(parents=True, exist_ok=True)
    mx.save_safetensors(str(mlx_dir / "adapters.safetensors"), mlx_w)
    mlx_cfg = {
        "fine_tune_type": "lora",
        "num_layers": -1,
        "lora_parameters": {"rank": r, "scale": scale, "dropout": 0.0, "keys": sorted(rel_keys)},
    }
    (mlx_dir / "adapter_config.json").write_text(json.dumps(mlx_cfg, indent=2) + "\n", encoding="utf-8")
    return {"rank": r, "lora_alpha": alpha, "scale": scale, "lora_tensors": len(mlx_w), "visual_lora_tensors": 0, "keys": sorted(rel_keys)}


DEFAULT_GENERATION_CONFIG: dict[str, Any] = {
    "do_sample": True,
    "temperature": 0.6,
    "top_p": 0.95,
    "top_k": 20,
    "presence_penalty": 0.4,
    "repetition_penalty": None,
    "eos_token_id": [248046, 248044],
    "pad_token_id": 248044,
}


def write_generation_config(out_dir: Path, *, temperature: float | None = None) -> dict[str, Any]:
    """Bake verified serving defaults into exported model's generation_config.json."""
    cfg = dict(DEFAULT_GENERATION_CONFIG)
    if temperature is not None:
        cfg["temperature"] = float(temperature)
    (out_dir / "generation_config.json").write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    return cfg


def attach_frozen_vision_and_mtp(out_dir: Path, snap_dir: Path, q_config: dict[str, Any], *, bits: int = Q_BITS) -> dict[str, Any]:
    import mlx.core as mx

    wm = json.loads((snap_dir / "model.safetensors.index.json").read_text(encoding="utf-8"))["weight_map"]
    vis_by_shard: dict[str, list[str]] = {}
    mtp_by_shard: dict[str, list[str]] = {}
    for k, shard in wm.items():
        if k.startswith(("model.visual.", "model.language_model.visual.", "vision_tower.")):
            vis_by_shard.setdefault(shard, []).append(k)
        elif k.startswith(("mtp.", "model.mtp.", "language_model.mtp.", "model.language_model.mtp.")):
            mtp_by_shard.setdefault(shard, []).append(k)

    vis_w: dict[str, Any] = {}
    for shard, keys in sorted(vis_by_shard.items()):
        tensors = mx.load(str(snap_dir / shard))
        for k in sorted(keys):
            arr = tensors[k]
            if mx.issubdtype(arr.dtype, mx.floating) and arr.dtype != mx.bfloat16:
                arr = arr.astype(mx.bfloat16)
            mk = "vision_tower." + k.split("visual.", 1)[-1] if "visual." in k else k
            vis_w[mk] = arr
        del tensors
        gc.collect()
        mx.clear_cache()

    if len(vis_w) != EXPECTED_VISUAL_TENSORS:
        raise RuntimeError(f"Expected {EXPECTED_VISUAL_TENSORS} vision_tower tensors, got {len(vis_w)}")
    mx.save_safetensors(str(out_dir / "vision-tower.safetensors"), vis_w)
    vis_keys, vis_bytes = sorted(vis_w.keys()), sum(int(a.nbytes) for a in vis_w.values())
    del vis_w

    mtp_w: dict[str, Any] = {}
    for shard, keys in sorted(mtp_by_shard.items()):
        tensors = mx.load(str(snap_dir / shard))
        for k in sorted(keys):
            arr = tensors[k]
            if mx.issubdtype(arr.dtype, mx.floating) and arr.dtype != mx.bfloat16:
                arr = arr.astype(mx.bfloat16)
            mk = "language_model.mtp." + k.split("mtp.", 1)[-1]
            if _MTP_QUANT_PROJ_RE.match(mk) and arr.ndim == 2:
                base_k = mk[: -len(".weight")]
                qw, qs, qb = mx.quantize(arr, group_size=Q_GROUP_SIZE, bits=bits, mode=Q_MODE)
                mtp_w[f"{base_k}.weight"], mtp_w[f"{base_k}.scales"], mtp_w[f"{base_k}.biases"] = qw, qs, qb
            elif _MTP_RMSNORM_RE.match(mk) and arr.ndim == 1:
                mtp_w[mk] = (arr.astype(mx.float32) + 1.0).astype(mx.bfloat16)
            else:
                mtp_w[mk] = arr
        del tensors
        gc.collect()
        mx.clear_cache()

    if len(mtp_w) != EXPECTED_MTP_QUANTIZED_TENSORS:
        raise RuntimeError(f"Expected {EXPECTED_MTP_QUANTIZED_TENSORS} quantized MTP tensors, got {len(mtp_w)}")
    mx.save_safetensors(str(out_dir / "mtp-head.safetensors"), mtp_w)
    mtp_keys, mtp_bytes = sorted(mtp_w.keys()), sum(int(a.nbytes) for a in mtp_w.values())
    del mtp_w
    gc.collect()
    mx.clear_cache()

    idx_path = out_dir / "model.safetensors.index.json"
    idx_doc = json.loads(idx_path.read_text(encoding="utf-8"))
    for k in vis_keys:
        idx_doc["weight_map"][k] = "vision-tower.safetensors"
    for k in mtp_keys:
        idx_doc["weight_map"][k] = "mtp-head.safetensors"
    idx_doc.setdefault("metadata", {})["total_size"] = int(idx_doc["metadata"].get("total_size", 0)) + vis_bytes + mtp_bytes
    idx_path.write_text(json.dumps(idx_doc, indent=2) + "\n", encoding="utf-8")

    full_cfg = json.loads((snap_dir / "config.json").read_text(encoding="utf-8"))
    q_block = q_config.get("quantization") or {"group_size": Q_GROUP_SIZE, "bits": bits, "mode": Q_MODE}
    full_cfg["quantization"] = q_block
    full_cfg["quantization_config"] = q_config.get("quantization_config") or dict(q_block)
    (out_dir / "config.json").write_text(json.dumps(full_cfg, indent=2) + "\n", encoding="utf-8")

    for name in ("preprocessor_config.json", "video_preprocessor_config.json", "chat_template.jinja"):
        shutil.copy2(snap_dir / name, out_dir / name)
    if sha256_file(out_dir / "chat_template.jinja") != CT_SHA256:
        raise RuntimeError("chat_template.jinja SHA-256 mismatch")
    for opt in ("vocab.json", "merges.txt"):
        if (snap_dir / opt).is_file() and not (out_dir / opt).is_file():
            shutil.copy2(snap_dir / opt, out_dir / opt)

    return {"visual_frozen_tensors": len(vis_keys), "mtp_exported_tensors": len(mtp_keys)}


def publish(staged, target, verify):
    """Keep an existing export as a rollback, never recursively delete a live model."""
    backup=target.with_name(target.name+".rollback")
    if target.is_symlink() or backup.exists() or backup.is_symlink():
        raise FileExistsError("Inspect the previous rollback or symlink before exporting")
    if target.exists():
        if not (target/"EXPORT_RECEIPT.json").is_file():
            raise ValueError("Target is not a recognized export")
        target.rename(backup)
    try:
        staged.rename(target)
        verify(target)
    except BaseException:
        if not staged.exists() and target.exists():
            target.rename(staged)
        if backup.exists():
            backup.rename(target)
        raise


def export_mlx6(
    adapter_dir: Path,
    output_dir: Path,
    *,
    base_snapshot: Path | None = None,
    temperature: float | None = None,
    bits: int = Q_BITS,
) -> dict[str, Any]:
    import mlx.core as mx
    from mlx.utils import tree_flatten, tree_map_with_path, tree_unflatten
    from mlx_lm.utils import load, quantize_model, save

    t0 = time.time()
    snap = resolve_base_snapshot(base_snapshot)
    with tempfile.TemporaryDirectory(prefix="sakae_mlx6_") as td:
        mlx_adp = Path(td) / "mlx_adapter"
        conv = convert_peft_to_mlx(adapter_dir, mlx_adp)
        tmp_out = output_dir.with_name(f".{output_dir.name}.staging.{os.getpid()}")
        if tmp_out.exists():
            shutil.rmtree(tmp_out)
        try:
            mx.set_cache_limit(2 * 1024**3)
            model, tokenizer, config = load(str(snap), adapter_path=str(mlx_adp), lazy=True, return_config=True)
            lora_mods = [(n, m) for n, m in model.named_modules() if hasattr(m, "fuse")]
            if len(lora_mods) != EXPECTED_LORA_MODULES:
                raise RuntimeError(f"Expected {EXPECTED_LORA_MODULES} fused LoRA modules, got {len(lora_mods)}")
            model.update_modules(tree_unflatten([(n, m.fuse(dequantize=False)) for n, m in lora_mods]))
            cast_pred = getattr(model, "cast_predicate", lambda _: True)
            model.update(tree_map_with_path(lambda k, v: v.astype(mx.bfloat16) if (cast_pred(k) and mx.issubdtype(v.dtype, mx.floating)) else v, model.parameters()))
            del lora_mods
            gc.collect()

            bf16_logits: list[np.ndarray] = []
            for cp in _CAL_PROMPTS:
                out = model(mx.array([tokenizer.encode(cp)]))[0, -1, :].astype(mx.float32)
                mx.eval(out)
                bf16_logits.append(np.array(out, copy=True))

            model, q_config = quantize_model(model, config, group_size=Q_GROUP_SIZE, bits=bits, mode=Q_MODE)
            mx.eval(model.parameters())
            mx.clear_cache()

            q6_logits: list[np.ndarray] = []
            for cp in _CAL_PROMPTS:
                out = model(mx.array([tokenizer.encode(cp)]))[0, -1, :].astype(mx.float32)
                mx.eval(out)
                q6_logits.append(np.array(out, copy=True))
            mean,peak=KL_LIMITS[bits]
            kl = compute_bf16_vs_q6_kl(bf16_logits, q6_logits,max_mean_kl=mean,max_peak_kl=peak)
            if not kl["bf16_vs_q6_kl_parity_passed"]:
                raise RuntimeError(f"BF16-vs-Q{bits} KL parity FAILED: {kl}")

            for name, arr in tree_flatten(model.parameters()):
                if mx.issubdtype(arr.dtype, mx.floating) and not bool(mx.all(mx.isfinite(arr)).item()):
                    raise RuntimeError(f"Non-finite quantized tensor: {name}")

            save(tmp_out, str(snap), model, tokenizer, q_config, donate_model=True)
            del model, tokenizer
            gc.collect()
            mx.clear_cache()

            vlm_mtp = attach_frozen_vision_and_mtp(tmp_out, snap, q_config, bits=bits)
            gen_cfg = write_generation_config(tmp_out, temperature=temperature)
            receipt = {
                "schema": "sakae-small-mlx6-export-receipt-v3",
                "status": "PASSED",
                "adapter_hashes":{f.name:sha256_file(f) for f in adapter_dir.glob("adapter*") if f.is_file()},
                "payload_hashes":{f.name:sha256_file(f) for f in sorted(tmp_out.iterdir()) if f.is_file()},
                "calibration_prompts":_CAL_PROMPTS,
                "quantization_bits": bits,
                "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "base_model": MODEL_ID,
                "base_revision": MODEL_REV,
                "adapter_dir": str(adapter_dir),
                "lora_modules_fused": EXPECTED_LORA_MODULES,
                "lora_conversion": conv,
                "bf16_vs_q6_kl_parity": kl,
                "generation_config": gen_cfg,
                **vlm_mtp,
                "elapsed_sec": round(time.time() - t0, 1),
            }
            (tmp_out / "EXPORT_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
            def verify_reload(path):
                candidate,tok=load(str(path),lazy=True)
                for question,expected in zip(_CAL_PROMPTS,q6_logits,strict=True):
                    logits=candidate(mx.array([tok.encode(question)]))[0,-1,:].astype(mx.float32)
                    np.testing.assert_allclose(np.array(logits),expected,rtol=1e-3,atol=1e-3)
            verify_reload(tmp_out)
            publish(tmp_out,output_dir,verify_reload)
            return receipt
        finally:
            if tmp_out.exists():
                shutil.rmtree(tmp_out)


def main() -> int:
    ap = argparse.ArgumentParser(description="Clean MLX 6-bit exporter for Sakae Small (Qwen3.5-9B)")
    ap.add_argument("--adapter-dir", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--base-snapshot", type=Path, default=None)
    ap.add_argument("--temperature", type=float, default=0.35, help="Serving temperature baked into generation_config.json (v1.1 default: 0.35)")
    ap.add_argument("--bits", type=int, choices=(6, 8), default=6, help="Quantization bit-width (6 or 8, default: 6)")
    ap.add_argument("--eval-out-dir", type=Path, default=None, help="Optional dir to run real eval suites after export")
    args = ap.parse_args()

    receipt = export_mlx6(args.adapter_dir, args.output_dir, base_snapshot=args.base_snapshot, temperature=args.temperature, bits=args.bits)
    print(json.dumps(receipt, indent=2), flush=True)

    if args.eval_out_dir is not None:
        args.eval_out_dir.mkdir(parents=True, exist_ok=True)
        evals = Path(__file__).resolve().parent / "evals"
        cmds = [
            [sys.executable, str(evals / "run_svelte5_probe_3seed.py"), "--model-dir", str(args.output_dir), "--out-json", str(args.eval_out_dir / "svelte5_3seed.json")],
            [sys.executable, str(evals / "run_greenfield_holdout_10.py"), "--model-dir", str(args.output_dir), "--out-json", str(args.eval_out_dir / "holdout10.json")],
            [sys.executable, str(evals / "run_sakae_small_full_eval.py"), "--model-dir", str(args.output_dir), "--out-dir", str(args.eval_out_dir)],
        ]
        failures: list[str] = []
        for cmd in cmds:
            print(f"[eval] running: {' '.join(cmd)}", flush=True)
            rc = subprocess.run(cmd, check=False).returncode
            if rc != 0:
                failures.append(f"{Path(cmd[1]).name}:rc={rc}")
        if failures:
            print(f"[eval] gate failures: {', '.join(failures)}", flush=True)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
