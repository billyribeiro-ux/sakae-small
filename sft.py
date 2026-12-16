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
        # Never slice code or multimodal sequences mid-block (prevents training on truncated/unclosed code!)
        return None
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


_FENCE_SVELTE_RE = re.compile(r"```svelte\n(.*?)```", re.DOTALL)
_SVELTE_FILTER_SCRIPT = r"""
const fs = require('fs');
const { compile } = require('svelte/compiler');
const blocks = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = blocks.map((code) => {
  try {
    const res = compile(code, { generate: 'client', runes: true });
    return { ok: true, warnings: (res.warnings || []).length };
  } catch (err) {
    return { ok: false, warnings: 0 };
  }
});
process.stdout.write(JSON.stringify(out));
"""


def filter_warning_svelte_rows(rows: list[dict[str, Any]], verifier_dir: Path | None) -> tuple[list[dict[str, Any]], int]:
    """Drop training rows whose ```svelte blocks fail svelte@5.61.0 or emit compiler warnings."""
    if verifier_dir is None or not verifier_dir.is_dir():
        return rows, 0
    import subprocess

    blocks: list[str] = []
    owners: list[int] = []
    for idx, row in enumerate(rows):
        for msg in row.get("messages") or []:
            if msg.get("role") == "assistant" and isinstance(msg.get("content"), str):
                for b in _FENCE_SVELTE_RE.findall(msg["content"]):
                    if b.strip():
                        blocks.append(b.strip())
                        owners.append(idx)
    if not blocks:
        return rows, 0
    bad_idx: set[int] = set()
    for start in range(0, len(blocks), 100):
        chunk = blocks[start : start + 100]
        proc = subprocess.run(
            ["node", "-e", _SVELTE_FILTER_SCRIPT],
            input=json.dumps(chunk),
            cwd=str(verifier_dir),
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Svelte filter failed: {proc.stderr[:200]}")
        for offset, res in enumerate(json.loads(proc.stdout)):
            if not res.get("ok") or int(res.get("warnings", 0)) > 0:
                bad_idx.add(owners[start + offset])
    clean = [r for i, r in enumerate(rows) if i not in bad_idx]
    return clean, len(bad_idx)


def _strip_reasoning_content(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for m in messages:
        mm = dict(m)
        mm.pop("reasoning_content", None)
        out.append(mm)
    return out


def count_auditor_verdicts(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        msgs = row.get("messages") or []
        asst = [m for m in msgs if m.get("role") == "assistant"]
        if not asst:
            continue
        c = str(asst[-1].get("content", "")).strip()
        if not (c.startswith("{") and '"verdict"' in c):
            continue
        try:
            v = str(json.loads(c).get("verdict", "")).upper()
            if v in ("PASS", "FAIL", "ESCALATE"):
                counts[v] = counts.get(v, 0) + 1
        except Exception:
            continue
    return counts


def compute_token_weights(token_counts: list[int], max_tokens_cap: int = 1024) -> list[float]:
    """Capped token-normalized weights summing to 1.0.

    Preserves exact linear proportionality for short rows (so 25-token PASS JSONs never
    overpower 450-token FAIL JSONs) while capping per-row weight at `max_tokens_cap` (1024)
    so 5,000-token animation/WebGL files cannot starve Rust 2024, Ship Auditor, or Tools/ACP.
    """
    capped = [min(max(0, int(c)), max_tokens_cap) for c in token_counts]
    total = sum(capped)
    if total <= 0:
        n = max(1, len(token_counts))
        return [1.0 / n] * len(token_counts)
    return [float(c) / float(total) for c in capped]


_RUST_FENCE_RE = re.compile(r"```(?:rust|rs)\n(.*?)```", re.DOTALL)
_RUST_AXUM07_COLON_RE = re.compile(r'route\s*\(\s*"[^"]*/:[a-zA-Z_]')
_RUST_UNWRAP_RE = re.compile(r"(?:\.unwrap\s*\(|\.expect\s*\()")


def filter_contaminated_rust_rows(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Drop Rust SFT rows containing Axum 0.7 `/:param` routes or non-test `.unwrap()`/`.expect()`."""
    clean: list[dict[str, Any]] = []
    dropped = 0
    for row in rows:
        bad = False
        for msg in row.get("messages") or []:
            if msg.get("role") == "assistant" and isinstance(msg.get("content"), str):
                for code in _RUST_FENCE_RE.findall(msg["content"]):
                    if _RUST_AXUM07_COLON_RE.search(code):
                        bad = True
                        break
                    # Check non-test production code (before #[cfg(test)] or #[tokio::test] or #[test])
                    prod_part = re.split(r"#\[(?:cfg\(test\)|tokio::test|test)\]", code, maxsplit=1)[0]
                    if _RUST_UNWRAP_RE.search(prod_part):
                        bad = True
                        break
            if bad:
                break
        if bad:
            dropped += 1
        else:
            clean.append(row)
    return clean, dropped


def apply_rust_empty_sys_mix(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip system prompt on 50% of Rust 2024 rows so zero-system-prompt Rust prompts activate cleanly."""
    out: list[dict[str, Any]] = []
    rs_idx = 0
    for row in rows:
        msgs = row.get("messages") or []
        asst = [m for m in msgs if m.get("role") == "assistant"]
        c = str(asst[-1].get("content", "")) if asst else ""
        if "```rust" in c and any(m.get("role") == "system" for m in msgs):
            rs_idx += 1
            if rs_idx % 2 == 0:
                no_sys = [m for m in msgs if m.get("role") != "system"]
                if len(no_sys) >= 2:
                    nr = dict(row)
                    nr["messages"] = no_sys
                    out.append(nr)
                    continue
        out.append(row)
    return out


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
    ap.add_argument("--unified-jsonl", type=Path, default=None, help="Pre-assembled, compiler-verified unified SFT JSONL (bypasses multi-file staging & runtime repeats)")
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--image-root", type=Path, default=Path("/workspace/vlm_images"))
    ap.add_argument("--lock-path", type=Path, default=Path("SAKAE_LOCK_2026_12_14.json"))
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--lr", type=float, default=3.0e-5)
    ap.add_argument("--lora-r", type=int, default=32, help="LoRA rank across all 248 LM linears (default 32 for 8-domain capacity)")
    ap.add_argument("--lora-alpha", type=int, default=64, help="LoRA alpha (default 64, scale=2.0)")
    ap.add_argument("--grad-accum", type=int, default=16)
    ap.add_argument("--weight-decay", type=float, default=0.05)
    ap.add_argument("--pass-repeat", type=int, default=2, help="Repeat Ship Auditor PASS rows under token-normalized CE to hit balanced PASS:FAIL verdict prior")
    ap.add_argument("--patch-repeat", type=int, default=2, help="Repeat verified v14 Rust2024+Svelte5 patch rows")
    ap.add_argument("--max-seq-len", type=int, default=8192)
    ap.add_argument("--seed", type=int, default=20261214)
    ap.add_argument("--verifier-dir", type=Path, default=None, help="Optional svelte@5.61.0 dir to filter warning-bearing Svelte rows")
    ap.add_argument("--extra-jsonl", type=Path, action="append", default=[], help="Optional extra verified JSONL files to append to SFT")
    ap.add_argument("--include-divpo-chosen", action="store_true", help="Include verified Svelte 5 + balanced Ship Auditor chosen rows from divpo_train.jsonl")
    ap.add_argument("--include-divpo-svelte5-chosen", action="store_true", help="Legacy alias: include compiler-verified Svelte 5 chosen rows from divpo_train.jsonl")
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
    model = attach_lora_and_verify(model, r=args.lora_r, lora_alpha=args.lora_alpha)

    if args.unified_jsonl is not None:
        if not args.unified_jsonl.is_file():
            raise FileNotFoundError(f"Unified SFT JSONL not found: {args.unified_jsonl}")
        train_rows = load_jsonl(args.unified_jsonl)
        # Still run safety filters as defense-in-depth (should drop 0 rows on verified v1 corpus)
        train_rows, filtered_svelte_warns = filter_warning_svelte_rows(train_rows, args.verifier_dir)
        train_rows, filtered_rust_bad = filter_contaminated_rust_rows(train_rows)
        auditor_counts = count_auditor_verdicts(train_rows)
        valid_path = args.unified_jsonl.parent / "sft_valid.jsonl"
        if not valid_path.is_file():
            valid_path = args.data_dir / "sft_valid.jsonl"
        valid_rows = load_jsonl(valid_path)
    else:
        train_rows = load_jsonl(args.data_dir / "sft_train.jsonl")
        if (args.include_divpo_chosen or args.include_divpo_svelte5_chosen) and (args.data_dir / "divpo_train.jsonl").is_file():
            sv_added = 0
            for dr in load_jsonl(args.data_dir / "divpo_train.jsonl"):
                pool = str(dr.get("pool", ""))
                chosen = dr.get("chosen")
                if not chosen:
                    continue
                row_mode = str(dr.get("mode", "think"))
                if pool == "svelte5_think_t1_compiler_verified":
                    msgs_clean = _strip_reasoning_content(chosen) if row_mode != "think" else chosen
                    train_rows.append({"id": dr.get("id", ""), "mode": row_mode, "messages": msgs_clean, "tools": dr.get("tools")})
                    sv_added += 1
                    if args.include_divpo_chosen and sv_added % 4 == 0:
                        # Also teach empty-system-prompt Svelte 5 generalization (holdout10 regime)
                        no_sys = [m for m in msgs_clean if m.get("role") != "system"]
                        if len(no_sys) >= 2:
                            train_rows.append({"id": f"{dr.get('id', '')}_nosys", "mode": row_mode, "messages": no_sys, "tools": dr.get("tools")})
                elif args.include_divpo_chosen and pool in (
                    "auditor_clean_pass_and_escalation",
                    "auditor_bug_fail_calibration",
                    "auditor_reason_and_patch_contrast",
                    "sab70_eos_and_rust2024_contract",
                    "v10_multistack_compiler_verified",
                ):
                    msgs_clean = _strip_reasoning_content(chosen) if row_mode != "think" else chosen
                    train_rows.append({"id": dr.get("id", ""), "mode": row_mode, "messages": msgs_clean, "tools": dr.get("tools")})

        default_v14_patch = args.data_dir / "v14_verified_patch.jsonl"
        extra_paths = list(args.extra_jsonl or [])
        if default_v14_patch.is_file() and default_v14_patch not in extra_paths:
            extra_paths.append(default_v14_patch)
        for ep in extra_paths:
            if ep.is_file():
                loaded_extra = load_jsonl(ep)
                for _ in range(max(1, args.patch_repeat)):
                    train_rows.extend(loaded_extra)

        default_v17_gold = args.data_dir / "v17_rust_svelte_gold.jsonl"
        if default_v17_gold.is_file() and default_v17_gold not in extra_paths:
            train_rows.extend(load_jsonl(default_v17_gold))

        default_v18_nuclear = args.data_dir / "v18_nuclear_inkling_svelte.jsonl"
        if default_v18_nuclear.is_file() and default_v18_nuclear not in extra_paths:
            train_rows.extend(load_jsonl(default_v18_nuclear))

        default_v18_rust_aud = args.data_dir / "v18_nuclear_rust_and_auditor.jsonl"
        if default_v18_rust_aud.is_file() and default_v18_rust_aud not in extra_paths:
            train_rows.extend(load_jsonl(default_v18_rust_aud))

        default_v18_motion = args.data_dir / "v18_nuclear_motion_and_svelte_fixes.jsonl"
        if default_v18_motion.is_file() and default_v18_motion not in extra_paths:
            train_rows.extend(load_jsonl(default_v18_motion))

        v19_staging_dir = args.data_dir.parent / "v19_staging"
        if v19_staging_dir.is_dir():
            for v19_fp in sorted(v19_staging_dir.glob("*.jsonl")):
                if v19_fp not in extra_paths:
                    train_rows.extend(load_jsonl(v19_fp))

        if args.pass_repeat > 1:
            pass_rows: list[dict[str, Any]] = []
            for row in train_rows:
                msgs = row.get("messages") or []
                asst = [m for m in msgs if m.get("role") == "assistant"]
                if not asst:
                    continue
                c = str(asst[-1].get("content", "")).strip()
                if c.startswith("{") and '"verdict"' in c:
                    try:
                        if str(json.loads(c).get("verdict", "")).upper() == "PASS":
                            pass_rows.append(row)
                    except Exception:
                        pass
            for _ in range(args.pass_repeat - 1):
                train_rows.extend(pass_rows)

        train_rows, filtered_svelte_warns = filter_warning_svelte_rows(train_rows, args.verifier_dir)
        train_rows, filtered_rust_bad = filter_contaminated_rust_rows(train_rows)
        train_rows = apply_rust_empty_sys_mix(train_rows)
        auditor_counts = count_auditor_verdicts(train_rows)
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
    print(
        f"[sft] rows={len(train_rows)} target_rows={total_rows} opt_steps={total_opt_steps} "
        f"lr={args.lr:.2e} filtered_sv={filtered_svelte_warns} auditor={auditor_counts} init_val={init_val:.4f}",
        flush=True,
    )

    opt_step, skipped = 0, 0
    loss_curve: list[dict[str, Any]] = []
    val_curve: list[dict[str, Any]] = [{"step": 0, "val_loss": round(init_val, 4)}]
    best_val = init_val
    best_step = 0
    args.output_dir.mkdir(parents=True, exist_ok=True)
    eval_steps = {max(1, int(round(total_opt_steps * frac))) for frac in (0.50, 0.75)}
    optimizer.zero_grad(set_to_none=True)

    row_idx = 0
    while opt_step < total_opt_steps:
        # Collect one macro-batch of encoded rows to compute exact token-normalized CE weights
        macro_batches: list[dict[str, Any]] = []
        macro_tok_counts: list[int] = []
        while len(macro_batches) < args.grad_accum:
            row = train_rows[row_idx % len(train_rows)]
            row_idx += 1
            batch = encode_row(row, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
            if batch is None:
                skipped += 1
                continue
            n_tok = int((batch["labels"] != -100).sum().item())
            macro_batches.append(batch)
            macro_tok_counts.append(n_tok)

        weights = compute_token_weights(macro_tok_counts)
        accum_loss = 0.0
        for batch, w in zip(macro_batches, weights):
            batch_dev = {k: v.to(model.device) for k, v in batch.items()}
            loss = model(**batch_dev).loss * w
            loss.backward()
            accum_loss += float(loss.item())
            del batch_dev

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
        if opt_step in eval_steps and opt_step < total_opt_steps:
            v_loss = evaluate_valid(model, valid_rows, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
            val_curve.append({"step": opt_step, "val_loss": round(v_loss, 4)})
            print(f"[sft] val_check step={opt_step} val_loss={v_loss:.4f} (best={best_val:.4f})", flush=True)
            if v_loss < best_val:
                best_val = v_loss
                best_step = opt_step
                best_dir = args.output_dir / "best_val_checkpoint"
                best_dir.mkdir(parents=True, exist_ok=True)
                model.save_pretrained(str(best_dir))

    final_val = evaluate_valid(model, valid_rows, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
    val_curve.append({"step": opt_step, "val_loss": round(final_val, 4)})
    if final_val <= best_val or best_step == 0:
        best_val = final_val
        best_step = opt_step
    # ALWAYS save the final 100%-annealed end-of-epoch adapter to args.output_dir
    # (never silently revert a 1-epoch cosine run back to a half-trained step-50% checkpoint!)
    model.save_pretrained(str(args.output_dir))
    receipt = {
        "schema": "sakae-small-sft-receipt-v3",
        "base_model": MODEL_ID,
        "base_revision": MODEL_REV,
        "lora_r": args.lora_r,
        "lora_alpha": args.lora_alpha,
        "lora_modules": EXPECTED_LORA_MODULES,
        "lora_tensors": EXPECTED_LORA_TENSORS,
        "target_regex": LORA_TARGET_REGEX,
        "visual_lora_tensors": 0,
        "mtp_lora_tensors": 0,
        "token_normalized_loss": True,
        "token_weight_cap": 1024,
        "filtered_contaminated_rust_rows": filtered_rust_bad,
        "peak_lr": args.lr,
        "epochs": args.epochs,
        "total_train_rows": len(train_rows),
        "auditor_verdict_counts": auditor_counts,
        "opt_steps": opt_step,
        "saved_best_step": best_step,
        "skipped_rows": skipped,
        "filtered_warning_svelte_rows": filtered_svelte_warns,
        "init_val_loss": round(init_val, 4),
        "best_val_loss": round(best_val, 4),
        "final_val_loss": round(final_val, 4),
        "val_curve": val_curve,
        "elapsed_sec": round(time.time() - t0, 1),
        "loss_curve": loss_curve,
    }
    (args.output_dir / "SFT_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"[sft] DONE init_val={init_val:.4f} final_val={final_val:.4f} saved={args.output_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
