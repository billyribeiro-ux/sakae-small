#!/usr/bin/env python3
"""Minimal, transparent SFT trainer for Sakae Small (Qwen3.5-9B).

Targets ALL 248 language-model linear layers (24 Gated DeltaNet linear_attn +
8 full self_attn + 32 MLP), freezing the 333-tensor vision tower and MTP head.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import time
from pathlib import Path
from typing import Any

MODEL_ID = "Qwen/Qwen3.5-9B"
MODEL_REV = "c202236235762e1c871ad0ccb60c8ee5ba337b9a"
LOCK_SHA256 = "e4bc6cbdd5e2939916295f4f25a7a2c340c1efd2e6211da95858cbcc5226cea7"
CHAT_TEMPLATE_SHA256 = "a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715"
IMAGE_TOKEN_ID = 248056

# Exact regex targeting all 248 LM linear projections (120 linear_attn + 32 self_attn + 96 mlp).
# Excludes model.visual.* (333 tensors) and mtp.* (15 tensors) by construction.
LORA_TARGET_REGEX = (
    r"^model\.language_model\.layers\.\d+\."
    r"(?:linear_attn\.(?:in_proj_qkv|in_proj_z|in_proj_b|in_proj_a|out_proj)"
    r"|self_attn\.(?:q_proj|k_proj|v_proj|o_proj)"
    r"|mlp\.(?:gate_proj|up_proj|down_proj))$"
)
EXPECTED_LORA_MODULES = 248
EXPECTED_LORA_TENSORS = 496


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def resolve_image_path(path_str: str, image_root: Path | None) -> Path:
    p = Path(path_str)
    if p.is_file():
        return p
    if image_root is not None:
        candidate = image_root / path_str.lstrip("/")
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f"VLM image not found: {path_str} (image_root={image_root})")


def prepare_messages(row: dict[str, Any], image_root: Path | None) -> tuple[list[dict[str, Any]], list[Any]]:
    from PIL import Image

    images: list[Any] = []
    out_msgs: list[dict[str, Any]] = []
    for m in row["messages"]:
        msg = dict(m)
        content = msg.get("content")
        if isinstance(content, list):
            new_content = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "image":
                    img_path = resolve_image_path(str(part.get("image") or part.get("path") or ""), image_root)
                    images.append(Image.open(img_path).convert("RGB"))
                    new_content.append({"type": "image"})
                else:
                    new_content.append(part)
            msg["content"] = new_content
        out_msgs.append(msg)
    return out_msgs, images


def build_assistant_labels(
    input_ids: list[int],
    asst_prefix_ids: list[int],
    im_end_id: int,
    *,
    supervise_last_only: bool = False,
) -> list[int]:
    """Mask everything to -100 except assistant response tokens (including <|im_end|>)."""
    n = len(input_ids)
    plen = len(asst_prefix_ids)
    spans: list[tuple[int, int]] = []
    i = 0
    while i <= n - plen:
        if input_ids[i : i + plen] == asst_prefix_ids:
            start = i + plen
            end = start
            while end < n and input_ids[end] != im_end_id:
                end += 1
            if end < n:
                end += 1  # include <|im_end|>
            if end > start:
                spans.append((start, end))
            i = end
        else:
            i += 1
    if supervise_last_only and spans:
        spans = [spans[-1]]
    labels = [-100] * n
    for s, e in spans:
        for idx in range(s, e):
            if input_ids[idx] != IMAGE_TOKEN_ID:
                labels[idx] = input_ids[idx]
    return labels


def encode_row(
    row: dict[str, Any],
    processor: Any,
    asst_prefix_ids: list[int],
    im_end_id: int,
    max_seq_len: int,
    image_root: Path | None,
) -> dict[str, Any] | None:
    msgs, images = prepare_messages(row, image_root)
    enable_thinking = str(row.get("mode", "think")) == "think"
    kwargs: dict[str, Any] = {
        "tokenize": False,
        "add_generation_prompt": False,
        "enable_thinking": enable_thinking,
    }
    if row.get("tools"):
        kwargs["tools"] = row["tools"]
    text = processor.apply_chat_template(msgs, **kwargs)
    proc_kwargs: dict[str, Any] = {"text": [text], "return_tensors": "pt", "padding": False}
    if images:
        proc_kwargs["images"] = images
    batch = processor(**proc_kwargs)
    ids = batch["input_ids"][0].tolist()
    if len(ids) > max_seq_len:
        if images:
            return None  # never slice multimodal image tokens
        ids = ids[:max_seq_len]
        batch["input_ids"] = batch["input_ids"][:, :max_seq_len]
        batch["attention_mask"] = batch["attention_mask"][:, :max_seq_len]
    labels = build_assistant_labels(
        ids,
        asst_prefix_ids,
        im_end_id,
        supervise_last_only=bool(row.get("supervise_last_assistant_only", False)),
    )
    if sum(1 for x in labels if x != -100) < 4:
        return None
    import torch

    batch["labels"] = torch.tensor([labels], dtype=torch.long)
    return batch


def attach_lora_and_verify(model: Any, *, r: int = 16, lora_alpha: int = 32) -> Any:
    from peft import LoraConfig, get_peft_model

    for p in model.parameters():
        p.requires_grad = False
    cfg = LoraConfig(
        r=r,
        lora_alpha=lora_alpha,
        lora_dropout=0.0,
        bias="none",
        use_rslora=False,
        target_modules=LORA_TARGET_REGEX,
        task_type="CAUSAL_LM",
    )
    peft_model = get_peft_model(model, cfg)
    lora_names = [n for n, p in peft_model.named_parameters() if p.requires_grad]
    vis_trainable = [n for n in lora_names if "visual" in n]
    mtp_trainable = [n for n in lora_names if ".mtp." in n or n.startswith("mtp.")]
    if vis_trainable or mtp_trainable:
        raise RuntimeError(f"Frozen tower contaminated: visual={len(vis_trainable)} mtp={len(mtp_trainable)}")
    if len(lora_names) != EXPECTED_LORA_TENSORS:
        raise RuntimeError(f"Expected {EXPECTED_LORA_TENSORS} trainable LoRA tensors, got {len(lora_names)}")
    return peft_model


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def evaluate_valid(model: Any, rows: list[dict[str, Any]], processor: Any, asst_prefix_ids: list[int], im_end_id: int, max_seq_len: int, image_root: Path | None, limit: int = 128) -> float:
    import torch

    model.eval()
    total_loss, count = 0.0, 0
    with torch.no_grad():
        for row in rows[:limit]:
            batch = encode_row(row, processor, asst_prefix_ids, im_end_id, max_seq_len, image_root)
            if batch is None:
                continue
            batch = {k: v.to(model.device) for k, v in batch.items()}
            loss = float(model(**batch).loss.item())
            if math.isfinite(loss):
                total_loss += loss
                count += 1
    model.train()
    return total_loss / max(count, 1)


def main() -> int:
    ap = argparse.ArgumentParser(description="Clean all-linear SFT trainer for Sakae Small (Qwen3.5-9B)")
    ap.add_argument("--data-dir", type=Path, default=Path("data/sakae_clean_v10"))
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--image-root", type=Path, default=Path("/workspace/vlm_images"))
    ap.add_argument("--lock-path", type=Path, default=Path("SAKAE_LOCK_2026_12_14.json"))
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--lr", type=float, default=1e-5)
    ap.add_argument("--grad-accum", type=int, default=16)
    ap.add_argument("--weight-decay", type=float, default=0.04)
    ap.add_argument("--max-seq-len", type=int, default=8192)
    ap.add_argument("--seed", type=int, default=20261214)
    ap.add_argument("--include-divpo-svelte5-chosen", action="store_true", help="Also include compiler-verified Svelte 5 chosen rows from divpo_train.jsonl")
    ap.add_argument("--max-steps", type=int, default=0, help="Optional cap for smoke testing (0 = full epochs)")
    args = ap.parse_args()

    if args.lock_path.is_file() and sha256_file(args.lock_path) != LOCK_SHA256:
        raise RuntimeError(f"SAKAE_LOCK SHA-256 mismatch at {args.lock_path}")

    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    t0 = time.time()
    processor = AutoProcessor.from_pretrained(MODEL_ID, revision=MODEL_REV, min_pixels=65536, max_pixels=524288)
    tok = processor.tokenizer
    asst_prefix_ids = tok.encode("<|im_start|>assistant\n", add_special_tokens=False)
    im_end_id = int(tok.convert_tokens_to_ids("<|im_end|>"))

    model = AutoModelForImageTextToText.from_pretrained(
        MODEL_ID,
        revision=MODEL_REV,
        dtype=torch.bfloat16,
        device_map="auto",
    )
    model.config.use_cache = False
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model = attach_lora_and_verify(model, r=16, lora_alpha=32)

    train_rows = load_jsonl(args.data_dir / "sft_train.jsonl")
    if args.include_divpo_svelte5_chosen and (args.data_dir / "divpo_train.jsonl").is_file():
        for dr in load_jsonl(args.data_dir / "divpo_train.jsonl"):
            if dr.get("pool") == "svelte5_think_t1_compiler_verified" and dr.get("chosen"):
                train_rows.append({"id": dr.get("id", ""), "mode": dr.get("mode", "think"), "messages": dr["chosen"], "tools": dr.get("tools")})
    valid_rows = load_jsonl(args.data_dir / "sft_valid.jsonl")
    rng = random.Random(args.seed)
    rng.shuffle(train_rows)

    total_rows = int(round(len(train_rows) * args.epochs))
    total_opt_steps = max(1, math.ceil(total_rows / args.grad_accum))
    if args.max_steps > 0:
        total_opt_steps = min(total_opt_steps, args.max_steps)
    warmup_steps = max(1, int(round(total_opt_steps * 0.06)))

    trainable_params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable_params, lr=args.lr, weight_decay=args.weight_decay, betas=(0.9, 0.95))

    def lr_for_step(step: int) -> float:
        if step < warmup_steps:
            return args.lr * float(step + 1) / float(warmup_steps)
        prog = (step - warmup_steps) / max(1, total_opt_steps - warmup_steps)
        return args.lr * (0.1 + 0.9 * 0.5 * (1.0 + math.cos(math.pi * min(1.0, prog))))

    init_val = evaluate_valid(model, valid_rows, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
    print(f"[sft] rows={len(train_rows)} target_rows={total_rows} opt_steps={total_opt_steps} init_val={init_val:.4f}", flush=True)

    opt_step, micro_step, skipped = 0, 0, 0
    accum_loss = 0.0
    loss_curve: list[dict[str, Any]] = []
    optimizer.zero_grad(set_to_none=True)

    row_idx = 0
    while opt_step < total_opt_steps:
        row = train_rows[row_idx % len(train_rows)]
        row_idx += 1
        batch = encode_row(row, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
        if batch is None:
            skipped += 1
            continue
        batch = {k: v.to(model.device) for k, v in batch.items()}
        loss = model(**batch).loss / args.grad_accum
        loss.backward()
        accum_loss += float(loss.item())
        micro_step += 1

        if micro_step % args.grad_accum == 0:
            lr_now = lr_for_step(opt_step)
            for pg in optimizer.param_groups:
                pg["lr"] = lr_now
            grad_norm = float(torch.nn.utils.clip_grad_norm_(trainable_params, 1.0).item())
            optimizer.step()
            optimizer.zero_grad(set_to_none=True)
            opt_step += 1
            loss_curve.append({"step": opt_step, "loss": round(accum_loss, 4), "lr": lr_now, "grad_norm": round(grad_norm, 4)})
            if opt_step == 1 or opt_step % 10 == 0 or opt_step == total_opt_steps:
                print(f"[sft] step={opt_step}/{total_opt_steps} loss={accum_loss:.4f} grad_norm={grad_norm:.3f} lr={lr_now:.2e} elapsed={time.time()-t0:.0f}s", flush=True)
            accum_loss = 0.0

    final_val = evaluate_valid(model, valid_rows, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(args.output_dir))
    receipt = {
        "schema": "sakae-small-sft-receipt-v2",
        "base_model": MODEL_ID,
        "base_revision": MODEL_REV,
        "lora_r": 16,
        "lora_alpha": 32,
        "lora_modules": EXPECTED_LORA_MODULES,
        "lora_tensors": EXPECTED_LORA_TENSORS,
        "target_regex": LORA_TARGET_REGEX,
        "visual_lora_tensors": 0,
        "mtp_lora_tensors": 0,
        "epochs": args.epochs,
        "opt_steps": opt_step,
        "skipped_rows": skipped,
        "init_val_loss": round(init_val, 4),
        "final_val_loss": round(final_val, 4),
        "elapsed_sec": round(time.time() - t0, 1),
        "loss_curve": loss_curve,
    }
    (args.output_dir / "SFT_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"[sft] DONE init_val={init_val:.4f} final_val={final_val:.4f} saved={args.output_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
