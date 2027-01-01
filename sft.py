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
LOCK_SHA256 = "3d91c980a363286960e56c2a0425db68410b58a1e8edda23c3b0106b3b7a5fed"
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


def _render_text_content(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
        return "".join(parts).strip()
    return ""


def count_stripped_assistant_turns(messages: list[dict[str, Any]]) -> int:
    """Count assistant turns whose <think> blocks are stripped by Qwen3.5 chat_template.jinja.

    Mirrors chat_template.jinja lines 67-77 and 100-104:
    - Finds `last_query_index`: the last `user` message whose content is NOT a `<tool_response>...</tool_response>`.
    - Every `assistant` turn with `idx <= last_query_index` has `<think>...</think>` stripped by the template
      and MUST be masked to -100 so SFT never trains the model to emit think-less assistant turns.
    - Every `assistant` turn with `idx > last_query_index` (including intermediate tool-call & error-recovery
      turns within the final user query) preserves `<think>...</think>` and IS supervised.
    """
    last_query_index = -1
    for idx in range(len(messages) - 1, -1, -1):
        msg = messages[idx]
        if msg.get("role") == "user":
            rendered = _render_text_content(msg.get("content"))
            if not (rendered.startswith("<tool_response>") and rendered.endswith("</tool_response>")):
                last_query_index = idx
                break
    if last_query_index < 0:
        return 0
    return sum(1 for idx, msg in enumerate(messages) if msg.get("role") == "assistant" and idx <= last_query_index)


def build_assistant_labels(
    input_ids: list[int],
    asst_prefix_ids: list[int],
    im_end_id: int,
    *,
    supervise_last_only: bool = False,
    skip_first_n_assistant_turns: int = 0,
    mask_empty_think_prefix_ids: list[int] | None = None,
) -> list[int]:
    """Mask everything to -100 except supervised assistant response tokens (including <|im_end|>).

    When `mask_empty_think_prefix_ids` is provided (e.g. `tok.encode("<think>\\n\\n</think>\\n\\n")`),
    any supervised assistant span starting with that empty-think prefix has those prefix tokens
    masked to -100 so `mode="instruct"` rows never train the model to emit empty `<think>\\n\\n</think>`.
    """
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
    if skip_first_n_assistant_turns > 0:
        spans = spans[skip_first_n_assistant_turns:]
    if supervise_last_only and spans:
        spans = [spans[-1]]
    et_len = len(mask_empty_think_prefix_ids) if mask_empty_think_prefix_ids else 0
    labels = [-100] * n
    for s, e in spans:
        if et_len > 0 and s + et_len <= e and input_ids[s : s + et_len] == mask_empty_think_prefix_ids:
            s += et_len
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
    # Only mask earlier assistant turns whose <think> blocks were stripped by chat_template.jinja
    # when enable_thinking=True (`mode == "think"`). On `mode == "instruct"` multi-turn rows,
    # earlier assistant turns are valid supervised responses (not think-stripped!).
    skip_stripped = max(
        count_stripped_assistant_turns(msgs) if enable_thinking else 0,
        int(row.get("skip_first_n_assistant_turns") or 0),
    )
    tok_obj = getattr(processor, "tokenizer", processor)
    empty_think_ids = tok_obj.encode("<think>\n\n</think>\n\n", add_special_tokens=False)
    labels = build_assistant_labels(
        ids,
        asst_prefix_ids,
        im_end_id,
        supervise_last_only=bool(row.get("supervise_last_assistant_only", False)),
        skip_first_n_assistant_turns=skip_stripped,
        mask_empty_think_prefix_ids=empty_think_ids,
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
    const res = compile(code, { generate: 'client', runes: true, experimental: { async: true } });
    return { ok: true, warnings: (res.warnings || []).length };
  } catch (err) {
    return { ok: false, warnings: 0 };
  }
});
process.stdout.write(JSON.stringify(out));
"""


def filter_warning_svelte_rows(rows: list[dict[str, Any]], verifier_dir: Path | None) -> tuple[list[dict[str, Any]], int]:
    """Drop training rows whose ```svelte blocks fail the configured Svelte compiler or emit compiler warnings."""
    if verifier_dir is None or not verifier_dir.is_dir():
        return rows, 0
    import subprocess

    blocks: list[str] = []
    owners: list[int] = []
    for idx, row in enumerate(rows):
        tool_svelte: dict[str, str] = {}
        for msg in row.get("messages") or []:
            if msg.get("role") == "assistant":
                if isinstance(msg.get("content"), str):
                    for b in _FENCE_SVELTE_RE.findall(msg["content"]):
                        if b.strip():
                            blocks.append(b.strip())
                            owners.append(idx)
                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function") if isinstance(tc, dict) else None
                    if not isinstance(fn, dict):
                        continue
                    fname = fn.get("name")
                    fargs = fn.get("arguments")
                    if isinstance(fargs, str):
                        try:
                            fargs = json.loads(fargs)
                        except Exception:
                            fargs = {}
                    if not isinstance(fargs, dict):
                        continue
                    fp = str(fargs.get("file_path") or fargs.get("path") or "")
                    if fp.endswith(".svelte"):
                        if fname == "write_file" and isinstance(fargs.get("content"), str):
                            tool_svelte[fp] = fargs["content"]
                        elif fname == "edit_file" and fp in tool_svelte:
                            tool_svelte[fp] = tool_svelte[fp].replace(
                                str(fargs.get("old_string", "")),
                                str(fargs.get("new_string", "")),
                                1,
                            )
        for code in tool_svelte.values():
            if code.strip():
                blocks.append(code.strip())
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


def compute_token_weights(
    token_counts: list[int],
    max_tokens_cap: int = 1024,
    row_multipliers: list[float] | None = None,
) -> list[float]:
    """Capped token-normalized weights summing to 1.0, with optional per-row gradient multipliers.

    Preserves exact linear proportionality for short rows while capping per-row weight at
    `max_tokens_cap` (1024), and allows explicit class-balance multipliers (e.g. boosting
    short Ship-Auditor PASS rows so PASS:FAIL receive equal supervised gradient without
    duplicating rows).
    """
    mults = row_multipliers if (row_multipliers is not None and len(row_multipliers) == len(token_counts)) else [1.0] * len(token_counts)
    capped = [float(min(max(0, int(c)), max_tokens_cap)) * max(0.0, float(m)) for c, m in zip(token_counts, mults)]
    total = sum(capped)
    if total <= 0.0:
        n = max(1, len(token_counts))
        return [1.0 / n] * len(token_counts)
    return [c / total for c in capped]


def row_auditor_verdict(row: dict[str, Any]) -> str | None:
    msgs = row.get("messages") or []
    asst = [m for m in msgs if m.get("role") == "assistant"]
    if not asst:
        return None
    c = str(asst[-1].get("content", "")).strip()
    if not (c.startswith("{") and '"verdict"' in c):
        return None
    try:
        v = str(json.loads(c).get("verdict", "")).upper()
        return v if v in ("PASS", "FAIL", "ESCALATE") else None
    except Exception:
        return None


_SVELTE_REACTIVITY_POISON_RE = re.compile(
    r"import\s*\{[^}]*\b(?:state|derived|readonly)\b[^}]*\}\s*from\s*['\"]svelte/reactivity['\"]"
)


def filter_poisoned_reactivity_rows(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Drop any row containing the hallucinated `import { state|derived|readonly } from 'svelte/reactivity'`."""
    clean: list[dict[str, Any]] = []
    dropped = 0
    for row in rows:
        blob = "\n".join(str(m.get("content") or "") for m in (row.get("messages") or []))
        if _SVELTE_REACTIVITY_POISON_RE.search(blob):
            dropped += 1
        else:
            clean.append(row)
    return clean, dropped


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


def _chunked_causal_lm_loss(
    model: Any,
    batch_dev: dict[str, Any],
    *,
    weight: float = 1.0,
    backward: bool = False,
    chunk_size: int = 1024,
) -> float:
    """Exact fp32 shifted cross-entropy over supervised tokens only, chunked to avoid OOM on 32k×248k logits."""
    import torch
    import torch.nn.functional as F

    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    labels = batch_dev["labels"]
    model_inputs = {k: v for k, v in batch_dev.items() if k != "labels"}
    outputs = base.model(**model_inputs)
    hidden_states = outputs[0]
    shift_hidden = hidden_states[:, :-1, :].reshape(-1, hidden_states.size(-1))
    shift_labels = labels[:, 1:].reshape(-1)
    valid_mask = shift_labels != -100
    n_valid = int(valid_mask.sum().item())
    if n_valid == 0:
        return 0.0
    valid_hidden = shift_hidden[valid_mask]
    valid_labels = shift_labels[valid_mask]

    if not backward:
        total_nll = 0.0
        for start in range(0, n_valid, chunk_size):
            end = min(start + chunk_size, n_valid)
            logits = base.lm_head(valid_hidden[start:end]).float()
            total_nll += float(F.cross_entropy(logits, valid_labels[start:end], reduction="sum").item())
        return (total_nll / n_valid) * weight

    valid_hidden_leaf = valid_hidden.detach().requires_grad_(True)
    scale = weight / float(n_valid)
    total_loss = 0.0
    for start in range(0, n_valid, chunk_size):
        end = min(start + chunk_size, n_valid)
        logits = base.lm_head(valid_hidden_leaf[start:end]).float()
        chunk_loss = F.cross_entropy(logits, valid_labels[start:end], reduction="sum") * scale
        chunk_loss.backward()
        total_loss += float(chunk_loss.item())
        del logits, chunk_loss
    valid_hidden.backward(valid_hidden_leaf.grad)
    del valid_hidden_leaf, valid_hidden, shift_hidden, hidden_states, outputs
    return total_loss


def _stratified_valid_slice(rows: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Deterministic round-robin stratification across (mode, domain) so val_loss never blinds to think/Rust/Svelte5."""
    if limit == 0 or len(rows) <= limit:
        return list(rows)
    buckets: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in rows:
        key = (str(r.get("mode") or "none"), str(r.get("domain") or "none"))
        buckets.setdefault(key, []).append(r)
    ordered_keys = sorted(buckets.keys())
    out: list[dict[str, Any]] = []
    pos = 0
    while len(out) < limit:
        progressed = False
        for k in ordered_keys:
            b = buckets[k]
            if pos < len(b):
                out.append(b[pos])
                progressed = True
                if len(out) >= limit:
                    break
        if not progressed:
            break
        pos += 1
    return out


def _valid_domain_bucket(row: dict[str, Any]) -> str:
    if row_auditor_verdict(row) is not None:
        return "auditor_instruct" if str(row.get("mode", "think")) != "think" else "auditor_think"
    if any(isinstance(m.get("content"), list) for m in (row.get("messages") or [])):
        return "vlm"
    if any(m.get("role") == "tool" for m in (row.get("messages") or [])):
        return "multiturn"
    dom = str(row.get("domain") or "").lower()
    if "rust" in dom or "wasm" in dom:
        return "rust_wasm"
    if "svelte" in dom or "sk35" in dom or "drizzle" in dom:
        return "svelte5_sk35"
    blob = "\n".join(str(m.get("content") or "") for m in (row.get("messages") or []) if m.get("role") == "assistant")
    if "```rust" in blob:
        return "rust_wasm"
    if "```svelte" in blob:
        return "svelte5_sk35"
    return "other"


def evaluate_valid_detailed(
    model: Any,
    rows: list[dict[str, Any]],
    processor: Any,
    asst_prefix_ids: list[int],
    im_end_id: int,
    max_seq_len: int,
    image_root: Path | None,
    limit: int = 0,
) -> tuple[float, dict[str, float]]:
    import torch

    model.eval()
    selected_loss,selected_count=0.0,0
    bucket_sum: dict[str, float] = {}
    bucket_cnt: dict[str, int] = {}
    eval_rows = _stratified_valid_slice(rows, limit)
    if not eval_rows:
        raise ValueError("Validation split is empty")
    with torch.no_grad():
        for row in eval_rows:
            batch = encode_row(row, processor, asst_prefix_ids, im_end_id, max_seq_len, image_root)
            if batch is None:
                raise ValueError(f"Invalid validation row {row.get('id')}")
            batch = {k: v.to(model.device) for k, v in batch.items()}
            loss = _chunked_causal_lm_loss(model, batch, weight=1.0, backward=False)
            if not math.isfinite(loss):
                raise FloatingPointError(f"Nonfinite validation loss {row.get('id')}")
            else:
                if row.get('_v4_split')!='related':
                    selected_loss+=loss
                    selected_count+=1
                buckets=[_valid_domain_bucket(row)]
                if '_v4_split' in row:
                    buckets.extend(['cohort/all','cohort/'+row['_v4_split']])
                for b in buckets:
                    bucket_sum[b] = bucket_sum.get(b, 0.0) + loss
                    bucket_cnt[b] = bucket_cnt.get(b, 0) + 1
    model.train()
    per_domain = {k: round(bucket_sum[k] / bucket_cnt[k], 4) for k in sorted(bucket_sum)}
    if not selected_count:
        raise ValueError('No validation rows eligible for checkpoint selection')
    return selected_loss / selected_count, per_domain


def evaluate_valid(model: Any, rows: list[dict[str, Any]], processor: Any, asst_prefix_ids: list[int], im_end_id: int, max_seq_len: int, image_root: Path | None, limit: int = 0) -> float:
    scalar, _ = evaluate_valid_detailed(model, rows, processor, asst_prefix_ids, im_end_id, max_seq_len, image_root, limit=limit)
    return scalar


def main() -> int:
    ap = argparse.ArgumentParser(description="Clean all-linear SFT trainer for Sakae Small (Qwen3.5-9B)")
    ap.add_argument("--data-dir", type=Path, default=Path("data/sakae_clean_v10"))
    ap.add_argument("--unified-jsonl", type=Path, default=None, help="Pre-assembled, compiler-verified unified SFT JSONL (bypasses multi-file staging & runtime repeats)")
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--image-root", type=Path, default=Path("/workspace/vlm_images"))
    ap.add_argument("--lock-path", type=Path, default=Path("SAKAE_LOCK_2026_12_14.json"))
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--lr", type=float, default=3.0e-5)
    ap.add_argument("--gdn-lr-mult", type=float, default=1.0, help="Relative LR multiplier for Gated DeltaNet linear_attn layers (e.g. 0.7 to protect recurrent state tracking while giving full LR to self_attn + MLP)")
    ap.add_argument("--save-eval-checkpoints", action="store_true", help="Also save intermediate checkpoints at 67%% and 83%% eval steps for local $0 checkpoint selection")
    ap.add_argument("--lora-r", type=int, default=32, help="LoRA rank across all 248 LM linears (default 32 for 8-domain capacity)")
    ap.add_argument("--lora-alpha", type=int, default=64, help="LoRA alpha (default 64, scale=2.0)")
    ap.add_argument("--full-lm-finetune", action="store_true", help="Unfreeze all LM backbone weights in BF16 (vision 333 + MTP 29 strictly frozen) instead of LoRA")
    ap.add_argument("--qlora-4bit", action="store_true", help="Load base model in 4-bit NF4 QLoRA (for 24GB GPUs like L4) with BF16 compute & PagedAdamW8bit")
    ap.add_argument("--grad-accum", type=int, default=16)
    ap.add_argument("--weight-decay", type=float, default=0.05)
    ap.add_argument("--resume-adapter", type=Path, default=None, help="Optional existing PEFT adapter directory to resume/anneal from instead of initializing fresh LoRA")
    ap.add_argument("--auditor-pass-weight", type=float, default=1.0, help="Gradient multiplier for Ship Auditor PASS rows (use 2.0-2.4 to equalize PASS vs FAIL supervised gradient without duplicating rows)")
    ap.add_argument("--multiturn-weight", type=float, default=1.0, help="Gradient multiplier for multi-turn tool-calling rows (role=='tool')")
    ap.add_argument("--pass-repeat", type=int, default=2, help="Repeat Ship Auditor PASS rows under token-normalized CE to hit balanced PASS:FAIL verdict prior")
    ap.add_argument("--patch-repeat", type=int, default=2, help="Repeat verified v14 Rust2024+Svelte5 patch rows")
    ap.add_argument("--max-seq-len", type=int, default=16384)
    ap.add_argument("--allow-skipped-rows", action="store_true", help="Disable fail-closed skipped_rows == 0 guard")
    ap.add_argument("--seed", type=int, default=20261214)
    ap.add_argument("--verifier-dir", type=Path, default=None, help="Optional svelte@5.61.0 dir to filter warning-bearing Svelte rows")
    ap.add_argument("--extra-jsonl", type=Path, action="append", default=[], help="Optional extra verified JSONL files to append to SFT")
    ap.add_argument("--include-divpo-chosen", action="store_true", help="Include verified Svelte 5 + balanced Ship Auditor chosen rows from divpo_train.jsonl")
    ap.add_argument("--include-divpo-svelte5-chosen", action="store_true", help="Legacy alias: include compiler-verified Svelte 5 chosen rows from divpo_train.jsonl")
    ap.add_argument("--max-steps", type=int, default=0, help="Optional cap for smoke testing (0 = full epochs)")
    ap.add_argument("--distinct-tail", type=Path, help="Use the validated independent subset for repeat exposures after a complete epoch")
    ap.add_argument("--dry-run", action="store_true", help="Run local 5s pre-GPU verification (resolve 100%% of VLM images, report final batch size and filters) without loading GPU weights")
    args = ap.parse_args()
    from v4_policy import diversity_profile,exposure_weights,tag_validation,separate_batches
    profile=diversity_profile(args.unified_jsonl.parent if args.unified_jsonl else None)

    if args.dry_run:
        if args.unified_jsonl is None or not args.unified_jsonl.is_file():
            raise FileNotFoundError(f"--dry-run requires existing --unified-jsonl, got: {args.unified_jsonl}")
        train_rows = load_jsonl(args.unified_jsonl)
        valid_path = args.unified_jsonl.parent / "sft_valid.jsonl"
        if not valid_path.is_file():
            valid_path = args.data_dir / "sft_valid.jsonl"
        valid_rows = load_jsonl(valid_path) if valid_path.is_file() else []
        valid_rows=tag_validation(profile,valid_rows)
        weights=exposure_weights(profile,'sft',train_rows)
        vlm_checked = 0
        for split_name, split_rows in (("train", train_rows), ("valid", valid_rows)):
            for r in split_rows:
                for m in r.get("messages", []):
                    content = m.get("content")
                    if isinstance(content, list):
                        for part in content:
                            if isinstance(part, dict) and part.get("type") == "image":
                                resolve_image_path(str(part.get("image") or part.get("path") or ""), args.image_root)
                                vlm_checked += 1
        _, bad_rust = filter_contaminated_rust_rows(train_rows)
        _, bad_react = filter_poisoned_reactivity_rows(train_rows)
        mod_rem = len(train_rows) % args.grad_accum
        shuffled=train_rows.copy()
        random.Random(args.seed).shuffle(shuffled)
        _,layout=separate_batches(shuffled,profile,'sft',args.grad_accum,round(len(shuffled)*args.epochs),distinct_tail=args.distinct_tail)
        summary = {
            "dry_run_ok": (bool(train_rows and valid_rows) and bad_rust == 0 and bad_react == 0),
            "train_rows": len(train_rows),
            "valid_rows": len(valid_rows),
            "grad_accum": args.grad_accum,
            "train_mod_grad_accum": mod_rem,
            "vlm_images_resolved": vlm_checked,
            "density_adjusted_rows":len(weights), "batch_conflicts":layout,
            "selection_rows":sum(r.get('_v4_split')!='related' for r in valid_rows),
            "image_root": str(args.image_root),
            "filtered_contaminated_rust_rows": bad_rust,
            "filtered_poisoned_reactivity_rows": bad_react,
        }
        print(json.dumps(summary, indent=2), flush=True)
        if not summary["dry_run_ok"]:
            raise RuntimeError(f"sft.py --dry-run FAILED: {summary}")
        return 0

    if args.lock_path.is_file() and sha256_file(args.lock_path) != LOCK_SHA256:
        raise RuntimeError(f"SAKAE_LOCK SHA-256 mismatch at {args.lock_path}")

    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    t0 = time.time()
    processor = AutoProcessor.from_pretrained(MODEL_ID, revision=MODEL_REV, size={"shortest_edge":65536,"longest_edge":524288})
    tok = processor.tokenizer
    asst_prefix_ids = tok.encode("<|im_start|>assistant\n", add_special_tokens=False)
    im_end_id = int(tok.convert_tokens_to_ids("<|im_end|>"))

    load_kwargs: dict[str, Any] = {
        "revision": MODEL_REV,
        "dtype": torch.bfloat16,
        "device_map": "auto",
    }
    if args.qlora_4bit:
        from transformers import BitsAndBytesConfig
        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        )
        print("[sft] QLoRA 4-bit NF4 (BF16 compute) enabled for 24GB GPU", flush=True)
    model = AutoModelForImageTextToText.from_pretrained(MODEL_ID, **load_kwargs)
    model.config.use_cache = False
    model.activation_checkpointing_enable(activation_checkpointing_kwargs={"use_reentrant": False})
    if args.full_lm_finetune:
        if args.resume_adapter is not None:
            raise ValueError("--full-lm-finetune cannot be combined with --resume-adapter")
        trainable_lm = 0
        frozen_vis = 0
        frozen_mtp = 0
        for name, param in model.named_parameters():
            if "visual" in name:
                param.requires_grad = False
                frozen_vis += 1
            elif ".mtp." in name or name.startswith("mtp."):
                param.requires_grad = False
                frozen_mtp += 1
            else:
                param.requires_grad = True
                trainable_lm += 1
        vis_t = [n for n, p in model.named_parameters() if p.requires_grad and "visual" in n]
        mtp_t = [n for n, p in model.named_parameters() if p.requires_grad and (".mtp." in n or n.startswith("mtp."))]
        if vis_t or mtp_t or trainable_lm == 0:
            raise RuntimeError(f"Full-LM freeze guard failed: trainable_lm={trainable_lm} vis_t={len(vis_t)} mtp_t={len(mtp_t)}")
        print(f"[sft] Full-LM BF16 mode enabled: trainable_lm={trainable_lm} frozen_vis={frozen_vis} frozen_mtp={frozen_mtp}", flush=True)
    elif args.resume_adapter is not None:
        from peft import PeftModel
        if not args.resume_adapter.is_dir():
            raise FileNotFoundError(f"Resume adapter dir not found: {args.resume_adapter}")
        model = PeftModel.from_pretrained(model, str(args.resume_adapter), is_trainable=True)
        lora_names = [n for n, p in model.named_parameters() if p.requires_grad]
        vis_t = [n for n in lora_names if "visual" in n]
        mtp_t = [n for n in lora_names if ".mtp." in n or n.startswith("mtp.")]
        if vis_t or mtp_t or len(lora_names) != EXPECTED_LORA_TENSORS:
            raise RuntimeError(f"Resumed adapter integrity fail: lora={len(lora_names)} vis={len(vis_t)} mtp={len(mtp_t)}")
        print(f"[sft] Resumed trainable LoRA adapter from {args.resume_adapter} ({len(lora_names)} tensors)", flush=True)
    else:
        model = attach_lora_and_verify(model, r=args.lora_r, lora_alpha=args.lora_alpha)

    if args.unified_jsonl is not None:
        if not args.unified_jsonl.is_file():
            raise FileNotFoundError(f"Unified SFT JSONL not found: {args.unified_jsonl}")
        train_rows = load_jsonl(args.unified_jsonl)
        # Still run safety filters as defense-in-depth (should drop 0 rows on verified v1 corpus)
        train_rows, filtered_svelte_warns = filter_warning_svelte_rows(train_rows, args.verifier_dir)
        train_rows, filtered_rust_bad = filter_contaminated_rust_rows(train_rows)
        train_rows, filtered_poison_react = filter_poisoned_reactivity_rows(train_rows)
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
        train_rows, filtered_poison_react = filter_poisoned_reactivity_rows(train_rows)
        train_rows = apply_rust_empty_sys_mix(train_rows)
        auditor_counts = count_auditor_verdicts(train_rows)
        valid_rows = load_jsonl(args.data_dir / "sft_valid.jsonl")
    factors=exposure_weights(profile,'sft',train_rows)
    valid_rows=tag_validation(profile,valid_rows)
    rng = random.Random(args.seed)
    rng.shuffle(train_rows)

    total_rows = int(round(len(train_rows) * args.epochs))
    if total_rows <= 0 or args.grad_accum <= 0:
        raise ValueError("Invalid training schedule")
    source_rows=len(train_rows)
    train_rows,layout=separate_batches(train_rows,profile,'sft',args.grad_accum,total_rows,distinct_tail=args.distinct_tail)
    total_opt_steps = max(1, math.ceil(total_rows / args.grad_accum))
    if args.max_steps > 0:
        total_opt_steps = min(total_opt_steps, args.max_steps)
    warmup_steps = max(1, int(round(total_opt_steps * 0.06)))

    trainable_named = [(n, p) for n, p in model.named_parameters() if p.requires_grad]
    trainable_params = [p for _, p in trainable_named]
    gdn_params = [p for n, p in trainable_named if ".linear_attn." in n]
    other_params = [p for n, p in trainable_named if ".linear_attn." not in n]
    if args.gdn_lr_mult != 1.0 and gdn_params and other_params:
        opt_param_groups = [
            {"params": other_params, "lr": args.lr, "lr_mult": 1.0},
            {"params": gdn_params, "lr": args.lr * float(args.gdn_lr_mult), "lr_mult": float(args.gdn_lr_mult)},
        ]
        print(
            f"[sft] Split param groups: non_gdn={len(other_params)} (1.0x lr) | "
            f"gdn_linear_attn={len(gdn_params)} ({args.gdn_lr_mult:.2f}x lr)",
            flush=True,
        )
    else:
        opt_param_groups = [{"params": trainable_params, "lr": args.lr, "lr_mult": 1.0}]

    if args.full_lm_finetune or args.qlora_4bit:
        try:
            import bitsandbytes as bnb
            optimizer = bnb.optim.PagedAdamW8bit(opt_param_groups, lr=args.lr, weight_decay=args.weight_decay, betas=(0.9, 0.95))
            print("[sft] Using bitsandbytes PagedAdamW8bit", flush=True)
        except Exception as exc:
            print(f"[sft] bitsandbytes unavailable ({exc}); falling back to fused AdamW", flush=True)
            optimizer = torch.optim.AdamW(opt_param_groups, lr=args.lr, weight_decay=args.weight_decay, betas=(0.9, 0.95), fused=bool(torch.cuda.is_available()))
    else:
        optimizer = torch.optim.AdamW(opt_param_groups, lr=args.lr, weight_decay=args.weight_decay, betas=(0.9, 0.95))

    def lr_for_step(step: int) -> float:
        if step < warmup_steps:
            return args.lr * float(step + 1) / float(warmup_steps)
        prog = (step - warmup_steps) / max(1, total_opt_steps - warmup_steps)
        return args.lr * (0.1 + 0.9 * 0.5 * (1.0 + math.cos(math.pi * min(1.0, prog))))

    # Fail-closed context-ceiling preflight: verify skipped_rows == 0 with exact processor + vision token counts
    if not args.allow_skipped_rows:
        preflight_skipped: list[str] = []
        for row in train_rows:
            if encode_row(row, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root) is None:
                preflight_skipped.append(str(row.get("id", "<unnamed>")))
        if preflight_skipped:
            raise RuntimeError(
                f"Fail-closed: {len(preflight_skipped)} train rows skipped at max_seq_len={args.max_seq_len} "
                f"(first 5: {preflight_skipped[:5]})"
            )

    init_val, init_val_domains = evaluate_valid_detailed(model, valid_rows, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
    print(
        f"[sft] rows={source_rows} target_rows={total_rows} opt_steps={total_opt_steps} "
        f"lr={args.lr:.2e} gdn_lr_mult={args.gdn_lr_mult:.2f} filtered_sv={filtered_svelte_warns} "
        f"auditor={auditor_counts} init_val={init_val:.4f} domains={init_val_domains}",
        flush=True,
    )

    opt_step, skipped = 0, 0
    loss_curve: list[dict[str, Any]] = []
    val_curve: list[dict[str, Any]] = [{"step": 0, "val_loss": round(init_val, 4), "domains": init_val_domains}]
    best_val = init_val
    best_step = 0
    args.output_dir.mkdir(parents=True, exist_ok=True)
    eval_steps = {max(1, int(round(total_opt_steps * frac))) for frac in (0.33, 0.50, 0.67, 0.83)}
    save_extra_steps = {max(1, int(round(total_opt_steps * frac))) for frac in (0.67, 0.83)}
    saved_eval_checkpoints: list[str] = []
    optimizer.zero_grad(set_to_none=True)

    row_idx = 0
    while opt_step < total_opt_steps:
        # Collect one macro-batch of encoded rows to compute exact token-normalized CE weights
        macro_batches: list[dict[str, Any]] = []
        macro_tok_counts: list[int] = []
        macro_mults: list[float] = []
        target_batch = min(args.grad_accum, total_rows - opt_step * args.grad_accum)
        batch_start = row_idx
        while len(macro_batches) < target_batch:
            if row_idx - batch_start >= len(train_rows) and not macro_batches:
                raise ValueError("No encodable training rows")
            row = train_rows[row_idx % len(train_rows)]
            row_idx += 1
            batch = encode_row(row, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
            if batch is None:
                if profile is not None:raise ValueError("Unencodable audited row "+str(row["id"]))
                skipped += 1
                continue
            n_tok = int((batch["labels"] != -100).sum().item())
            row_mult = float(row.get("loss_weight", 1.0) or 1.0)*factors.get(row.get("id"),1.0)
            if (
                args.auditor_pass_weight != 1.0
                and str(row.get("mode", "think")) != "think"
                and row_auditor_verdict(row) == "PASS"
            ):
                row_mult *= float(args.auditor_pass_weight)
            if args.multiturn_weight != 1.0 and any(m.get("role") == "tool" for m in (row.get("messages") or [])):
                # Do NOT amplify pure refusal/stop-immediately rows; only boost constructive tool-use/recovery
                asst_blob = " ".join(
                    str(m.get("reasoning_content") or "") + " " + str(m.get("content") or "")
                    for m in (row.get("messages") or [])
                    if m.get("role") == "assistant"
                ).lower()
                if "stop immediately" not in asst_blob:
                    row_mult *= float(args.multiturn_weight)
            macro_batches.append(batch)
            macro_tok_counts.append(n_tok)
            macro_mults.append(row_mult)

        weights = compute_token_weights(macro_tok_counts, row_multipliers=macro_mults)
        accum_loss = 0.0
        for batch, w in zip(macro_batches, weights):
            batch_dev = {k: v.to(model.device) for k, v in batch.items()}
            accum_loss += _chunked_causal_lm_loss(model, batch_dev, weight=w, backward=True)
            del batch_dev

        lr_now = lr_for_step(opt_step)
        for pg in optimizer.param_groups:
            pg["lr"] = lr_now * float(pg.get("lr_mult", 1.0))
        grad_norm = float(torch.nn.utils.clip_grad_norm_(trainable_params, 1.0, error_if_nonfinite=True).item())
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        opt_step += 1
        loss_curve.append({"step": opt_step, "loss": round(accum_loss, 4), "lr": lr_now, "grad_norm": round(grad_norm, 4)})
        if opt_step == 1 or opt_step % 10 == 0 or opt_step == total_opt_steps:
            print(f"[sft] step={opt_step}/{total_opt_steps} loss={accum_loss:.4f} grad_norm={grad_norm:.3f} lr={lr_now:.2e} elapsed={time.time()-t0:.0f}s", flush=True)
        if opt_step in eval_steps and opt_step < total_opt_steps:
            v_loss, v_domains = evaluate_valid_detailed(model, valid_rows, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
            val_curve.append({"step": opt_step, "val_loss": round(v_loss, 4), "domains": v_domains})
            print(f"[sft] val_check step={opt_step} val_loss={v_loss:.4f} (best={best_val:.4f}) domains={v_domains}", flush=True)
            if v_loss < best_val:
                best_val = v_loss
                best_step = opt_step
                save_target = args.output_dir if args.full_lm_finetune else (args.output_dir / "best_val_checkpoint")
                save_target.mkdir(parents=True, exist_ok=True)
                model.save_pretrained(str(save_target))
            if args.save_eval_checkpoints and not args.full_lm_finetune and opt_step in save_extra_steps:
                ckpt_dir = args.output_dir / f"checkpoint_step_{opt_step}"
                ckpt_dir.mkdir(parents=True, exist_ok=True)
                model.save_pretrained(str(ckpt_dir))
                saved_eval_checkpoints.append(str(ckpt_dir))

    final_val, final_val_domains = evaluate_valid_detailed(model, valid_rows, processor, asst_prefix_ids, im_end_id, args.max_seq_len, args.image_root)
    val_curve.append({"step": opt_step, "val_loss": round(final_val, 4), "domains": final_val_domains})
    if skipped > 0 and not args.allow_skipped_rows:
        raise RuntimeError(f"Fail-closed: skipped_rows={skipped} > 0 at max_seq_len={args.max_seq_len}")
    import shutil

    final_dir = args.output_dir / "final_checkpoint"
    best_dir = args.output_dir / "best_val_checkpoint"
    if args.full_lm_finetune:
        # Full-LM BF16 is ~18GB per copy: keep only single best checkpoint in args.output_dir to save disk
        if final_val <= best_val or best_step == 0:
            best_val = final_val
            best_step = opt_step
            model.save_pretrained(str(args.output_dir))
        processor.save_pretrained(str(args.output_dir))
    else:
        final_dir.mkdir(parents=True, exist_ok=True)
        model.save_pretrained(str(final_dir))
        if final_val <= best_val or best_step == 0 or not best_dir.is_dir():
            best_val = final_val
            best_step = opt_step
            best_dir.mkdir(parents=True, exist_ok=True)
            model.save_pretrained(str(best_dir))
            model.save_pretrained(str(args.output_dir))
        else:
            # Promote lowest-val-loss checkpoint as primary output adapter instead of overwriting with overfitted final step
            for fp in best_dir.iterdir():
                if fp.is_file():
                    shutil.copy2(fp, args.output_dir / fp.name)

    receipt = {
        "schema": "sakae-small-sft-receipt-v5",
        "training_mode": "full_lm_bf16" if args.full_lm_finetune else "lora",
        "base_model": MODEL_ID,
        "base_revision": MODEL_REV,
        "lora_r": 0 if args.full_lm_finetune else args.lora_r,
        "lora_alpha": 0 if args.full_lm_finetune else args.lora_alpha,
        "lora_modules": 0 if args.full_lm_finetune else EXPECTED_LORA_MODULES,
        "lora_tensors": 0 if args.full_lm_finetune else EXPECTED_LORA_TENSORS,
        "target_regex": LORA_TARGET_REGEX,
        "visual_lora_tensors": 0,
        "mtp_lora_tensors": 0,
        "token_normalized_loss": True,
        "token_weight_cap": 1024,
        "density_adjusted_rows":len(factors), "batch_conflicts":layout,
        "selection_rows":sum(r.get('_v4_split')!='related' for r in valid_rows),
        "auditor_pass_weight": args.auditor_pass_weight,
        "multiturn_weight": args.multiturn_weight,
        "resume_adapter": str(args.resume_adapter) if args.resume_adapter else None,
        "max_seq_len": args.max_seq_len,
        "filtered_contaminated_rust_rows": filtered_rust_bad,
        "filtered_poisoned_reactivity_rows": filtered_poison_react,
        "peak_lr": args.lr,
        "gdn_lr_mult": args.gdn_lr_mult,
        "saved_eval_checkpoints": saved_eval_checkpoints,
        "epochs": args.epochs,
        "total_train_rows": source_rows,
        "auditor_verdict_counts": auditor_counts,
        "opt_steps": opt_step,
        "saved_best_step": best_step,
        "primary_checkpoint": str(args.output_dir),
        "best_val_checkpoint": str(best_dir),
        "final_checkpoint": str(final_dir),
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
    print(f"[sft] DONE init_val={init_val:.4f} best_val={best_val:.4f} (step={best_step}) final_val={final_val:.4f} saved={args.output_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
