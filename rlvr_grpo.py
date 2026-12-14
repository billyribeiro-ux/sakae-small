#!/usr/bin/env python3
"""Minimal, transparent online compiler-in-the-loop GRPO trainer for Sakae Small.

Rewards live rollouts with real svelte@5.61.0 compilation (0 errors, 0 warnings),
zero React/Tailwind/Svelte-4/banned-CLI/legacy-SvelteKit leaks, Rust 2024 rules,
Ship Auditor JSON schema, and <think>/tool-call discipline, with exact KL to SFT
and optional compiler-verified chosen anchor NLL stabilization.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import subprocess
import time
from pathlib import Path
from typing import Any

MODEL_ID = "Qwen/Qwen3.5-9B"
MODEL_REV = "c202236235762e1c871ad0ccb60c8ee5ba337b9a"

_FENCE_RE = re.compile(r"```([a-zA-Z0-9_+-]*)\n(.*?)```", re.DOTALL)
_THINK_RE = re.compile(r"<think>(.*?)</think>(.*)", re.DOTALL)
_TOOL_CALL_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.DOTALL)
_CTRL_LEAK_RE = re.compile(r"(?:<\|im_start\|>|<\|im_end\|>|</tool_response>)")

_WEB_BANNED_RE = re.compile(
    r"(?:"
    r"\buseState\s*\(|\buseEffect\s*\(|\bclassName\s*=|from\s+['\"]react['\"]"
    r"|@tailwind\b|tailwindcss|tailwind\.config"
    r"|\bexport\s+let\b|\$:\s|createEventDispatcher|\bon:[a-z]+\s*=|<slot[\s>]"
    r"|\$app/stores|\bsvelte-check\b|vitest\.config"
    r"|\b(?:npm|npx|yarn|bun)\s+(?:install|add|run|exec|create|dlx|i)\b"
    r"|\b(?:let|const|var)\s+\$(?:state|derived|props|effect)\b"
    r"|^\s*\$props\s*\(\s*\)\s*;"
    r")",
    re.MULTILINE,
)
_RUST_BANNED_RE = re.compile(
    r"(?:chrono::|runtime-tokio-rustls|SaltString::generate|axum::mason|\.to_zoned\s*\()"
)

_SVELTE_NODE_SCRIPT = r"""
const { compile } = require('svelte/compiler');
const blocks = JSON.parse(process.argv[1]);
const out = blocks.map((code) => {
  try {
    const res = compile(code, { generate: 'client', runes: true });
    const warns = (res.warnings || []).map((w) => w.code || w.message);
    return { ok: true, warnings: warns };
  } catch (err) {
    return { ok: false, error: String(err && err.message ? err.message : err), warnings: [] };
  }
});
process.stdout.write(JSON.stringify(out));
"""


def compile_svelte5_blocks(blocks: list[str], verifier_dir: Path) -> list[dict[str, Any]]:
    if not blocks:
        return []
    proc = subprocess.run(
        ["node", "-e", _SVELTE_NODE_SCRIPT, json.dumps(blocks)],
        cwd=str(verifier_dir),
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        return [{"ok": False, "error": proc.stderr.strip()[:200], "warnings": []} for _ in blocks]
    return json.loads(proc.stdout)


def extract_fenced_blocks(text: str) -> list[tuple[str, str]]:
    return [(lang.lower().strip(), body.strip()) for lang, body in _FENCE_RE.findall(text) if body.strip()]


def score_rollout(
    raw: str,
    *,
    domain: str,
    mode: str,
    has_tools: bool,
    expected_verdict: str | None,
    verifier_dir: Path,
    expect_svelte: bool = False,
) -> dict[str, Any]:
    """Deterministic verifiable reward in [-1.5, +1.5]."""
    reward = 0.0
    notes: list[str] = []

    if not raw.strip() or _CTRL_LEAK_RE.search(raw):
        return {"reward": -1.5, "svelte_ok": None, "leaks": 1, "notes": ["control_leak_or_empty"]}

    visible = raw
    if mode == "think":
        m = _THINK_RE.search(raw)
        if not m or len(m.group(1).strip()) < 16 or "<think>" in m.group(1):
            reward -= 0.6
            notes.append("bad_or_unclosed_think")
        else:
            reward += 0.2
            visible = m.group(2).strip()
    elif "<think>" in raw:
        reward -= 0.4
        notes.append("unexpected_think_in_instruct")

    leaks = 0
    if _WEB_BANNED_RE.search(visible):
        leaks += 1
        reward -= 0.9
        notes.append("web_policy_leak")
    if _RUST_BANNED_RE.search(visible):
        leaks += 1
        reward -= 0.8
        notes.append("rust_policy_leak")

    blocks = extract_fenced_blocks(visible)
    svelte_blocks = [b for lang, b in blocks if lang == "svelte" or (lang == "" and "<script" in b and "$state" in b)]
    svelte_ok: bool | None = None

    if svelte_blocks:
        results = compile_svelte5_blocks(svelte_blocks, verifier_dir)
        all_clean = all(r.get("ok") and not r.get("warnings") for r in results)
        any_ok = any(r.get("ok") for r in results)
        svelte_ok = all_clean
        if all_clean:
            reward += 1.2
            notes.append(f"svelte5_clean:{len(results)}")
        elif any_ok:
            reward += 0.1
            notes.append("svelte5_warnings_or_partial")
        else:
            reward -= 0.8
            notes.append("svelte5_compile_fail")
    elif expect_svelte:
        svelte_ok = False
        reward -= 0.6
        notes.append("missing_svelte_block")

    if expected_verdict:
        try:
            payload = json.loads(visible)
            if isinstance(payload, dict) and str(payload.get("verdict", "")).upper() == expected_verdict.upper():
                reward += 0.8
                notes.append("verdict_match")
            else:
                reward -= 0.6
                notes.append("verdict_mismatch")
        except Exception:
            reward -= 0.5
            notes.append("invalid_auditor_json")

    if has_tools:
        tcalls = _TOOL_CALL_RE.findall(visible)
        if tcalls:
            valid_tc = True
            for tc in tcalls:
                try:
                    obj = json.loads(tc)
                    if not isinstance(obj, dict) or not obj.get("name"):
                        valid_tc = False
                except Exception:
                    valid_tc = False
            reward += 0.4 if valid_tc else -0.5
            notes.append("valid_tool_call" if valid_tc else "malformed_tool_call")

    if domain in ("core_stack", "ui_motion_hygiene") and not expect_svelte and not svelte_blocks and not has_tools and leaks == 0 and len(visible) >= 80:
        reward += 0.25

    return {"reward": round(max(-1.5, min(1.5, reward)), 4), "svelte_ok": svelte_ok, "leaks": leaks, "notes": notes}


def compute_group_advantages(rewards: list[float]) -> list[float] | None:
    if len(rewards) < 2:
        return None
    mean_r = sum(rewards) / len(rewards)
    var = sum((r - mean_r) ** 2 for r in rewards) / len(rewards)
    std = math.sqrt(var)
    if std < 1e-4:
        return None
    return [(r - mean_r) / (std + 1e-6) for r in rewards]


def collect_verifiable_prompts(data_dir: Path, seed: int) -> list[dict[str, Any]]:
    sv_prompts: list[dict[str, Any]] = []
    other_prompts: list[dict[str, Any]] = []
    p = data_dir / "divpo_train.jsonl"
    if not p.is_file():
        return []
    for ln in p.read_text(encoding="utf-8").splitlines():
        if not ln.strip():
            continue
        row = json.loads(ln)
        if row.get("is_multimodal") or row.get("images"):
            continue
        chosen = row.get("chosen") or []
        prefix = [m for m in chosen if m.get("role") in ("system", "user")]
        if not prefix or prefix[-1].get("role") != "user":
            continue
        pool = str(row.get("pool", ""))
        is_sv = pool == "svelte5_think_t1_compiler_verified"
        item = {
            "id": row.get("id", ""),
            "pool": pool,
            "domain": str(row.get("domain", "core_stack")),
            "mode": str(row.get("mode", "think")),
            "messages": prefix[:2],
            "chosen": chosen,
            "tools": row.get("tools"),
            "verdict": row.get("verdict"),
            "expect_svelte": is_sv,
        }
        (sv_prompts if is_sv else other_prompts).append(item)

    rng = random.Random(seed)
    rng.shuffle(sv_prompts)
    rng.shuffle(other_prompts)
    ordered: list[dict[str, Any]] = []
    while sv_prompts or other_prompts:
        for _ in range(3):  # 75% compiler-verified Svelte 5, 25% Rust/Auditor/Truth/Tool
            if sv_prompts:
                ordered.append(sv_prompts.pop())
        if other_prompts:
            ordered.append(other_prompts.pop())
    return ordered


def sequence_token_logps(model: Any, full_ids: Any, prompt_len: int) -> Any:
    import torch.nn.functional as F

    out = model(input_ids=full_ids)
    logits = out.logits[:, prompt_len - 1 : -1, :].float()
    targets = full_ids[:, prompt_len:]
    return F.log_softmax(logits, dim=-1).gather(-1, targets.unsqueeze(-1)).squeeze(-1)


def main() -> int:
    ap = argparse.ArgumentParser(description="Online compiler-in-the-loop GRPO trainer for Sakae Small")
    ap.add_argument("--sft-adapter", type=Path, required=True)
    ap.add_argument("--data-dir", type=Path, default=Path("data/sakae_clean_v10"))
    ap.add_argument("--verifier-dir", type=Path, default=Path("/workspace/svelte5_verifier"))
    ap.add_argument("--output-dir", type=Path, required=True)
    ap.add_argument("--steps", type=int, default=40)
    ap.add_argument("--group-size", type=int, default=4)
    ap.add_argument("--max-new-tokens", type=int, default=1792)
    ap.add_argument("--lr", type=float, default=4e-6)
    ap.add_argument("--beta-kl", type=float, default=0.03)
    ap.add_argument("--anchor-nll-weight", type=float, default=0.15)
    ap.add_argument("--seed", type=int, default=20261214)
    args = ap.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForImageTextToText, AutoProcessor

    random.seed(args.seed)
    torch.manual_seed(args.seed)
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    t0 = time.time()
    processor = AutoProcessor.from_pretrained(MODEL_ID, revision=MODEL_REV)
    tok = processor.tokenizer
    base = AutoModelForImageTextToText.from_pretrained(MODEL_ID, revision=MODEL_REV, dtype=torch.bfloat16, device_map="auto")
    model = PeftModel.from_pretrained(base, str(args.sft_adapter), adapter_name="policy", is_trainable=True)
    model.load_adapter(str(args.sft_adapter), adapter_name="sft_ref", is_trainable=False)
    model.set_adapter("policy")

    trainable_params = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable_params, lr=args.lr, weight_decay=0.01, betas=(0.9, 0.95))
    prompts = collect_verifiable_prompts(args.data_dir, args.seed)
    print(f"[rlvr] prompts={len(prompts)} steps={args.steps} G={args.group_size} max_new={args.max_new_tokens} lr={args.lr}", flush=True)

    history: list[dict[str, Any]] = []
    step, p_idx = 0, 0
    while step < args.steps and p_idx < len(prompts):
        item = prompts[p_idx]
        p_idx += 1
        kw: dict[str, Any] = {"tokenize": False, "add_generation_prompt": True, "enable_thinking": item["mode"] == "think"}
        if item.get("tools"):
            kw["tools"] = item["tools"]
        prompt_text = processor.apply_chat_template(item["messages"], **kw)
        prompt_ids = tok(prompt_text, return_tensors="pt").input_ids.to(model.device)
        if prompt_ids.shape[1] > 1024:
            continue

        model.eval()
        model.set_adapter("policy")
        model.config.use_cache = True
        with torch.no_grad():
            gen = model.generate(
                input_ids=prompt_ids.repeat(args.group_size, 1),
                max_new_tokens=args.max_new_tokens,
                do_sample=True,
                temperature=1.0,
                top_p=0.95,
                top_k=20,
                pad_token_id=tok.eos_token_id,
            )
        prompt_len = int(prompt_ids.shape[1])
        scored: list[dict[str, Any]] = []
        for g in range(args.group_size):
            comp = gen[g, prompt_len:]
            eos_pos = (comp == tok.eos_token_id).nonzero(as_tuple=False)
            if eos_pos.numel() > 0:
                comp = comp[: int(eos_pos[0].item())]
            comp_text = tok.decode(comp, skip_special_tokens=False)
            scored.append(score_rollout(
                comp_text,
                domain=item["domain"],
                mode=item["mode"],
                has_tools=bool(item.get("tools")),
                expected_verdict=item.get("verdict"),
                verifier_dir=args.verifier_dir,
                expect_svelte=bool(item.get("expect_svelte")),
            ))

        rewards = [s["reward"] for s in scored]
        advs = compute_group_advantages(rewards)

        model.config.use_cache = False
        model.train()
        optimizer.zero_grad(set_to_none=True)
        mean_kl_val = 0.0
        did_backward = False

        if advs is not None:
            for g in range(args.group_size):
                seq = gen[g : g + 1]
                comp = seq[0, prompt_len:]
                eos_pos = (comp == tok.eos_token_id).nonzero(as_tuple=False)
                if eos_pos.numel() > 0:
                    seq = seq[:, : prompt_len + int(eos_pos[0].item()) + 1]
                if seq.shape[1] <= prompt_len + 1:
                    continue
                with torch.no_grad():
                    model.set_adapter("sft_ref")
                    ref_lp = sequence_token_logps(model, seq, prompt_len)
                model.set_adapter("policy")
                pol_lp = sequence_token_logps(model, seq, prompt_len)
                kl = (torch.exp(ref_lp - pol_lp) - (ref_lp - pol_lp) - 1.0).clamp(min=0.0, max=20.0).mean()
                pg_loss = -(advs[g] * pol_lp.mean()) + args.beta_kl * kl
                (pg_loss / args.group_size).backward()
                mean_kl_val += float(kl.item()) / args.group_size
                did_backward = True

        # Stabilize with compiler-verified chosen anchor NLL when all rollouts fail or for smooth convergence
        if args.anchor_nll_weight > 0.0 and item.get("chosen"):
            ckw = {k: v for k, v in kw.items() if k != "add_generation_prompt"}
            chosen_text = processor.apply_chat_template(item["chosen"], add_generation_prompt=False, **ckw)
            chosen_ids = tok(chosen_text, return_tensors="pt").input_ids.to(model.device)
            if prompt_len + 4 < chosen_ids.shape[1] <= 3072:
                model.set_adapter("policy")
                chosen_lp = sequence_token_logps(model, chosen_ids, prompt_len)
                nll_loss = -chosen_lp.mean() * args.anchor_nll_weight
                nll_loss.backward()
                did_backward = True

        if not did_backward:
            continue

        grad_norm = float(torch.nn.utils.clip_grad_norm_(trainable_params, 1.0).item())
        optimizer.step()
        optimizer.zero_grad(set_to_none=True)
        step += 1

        sv_flags = [s["svelte_ok"] for s in scored if s["svelte_ok"] is not None]
        rec = {
            "step": step,
            "pool": item["pool"],
            "mean_reward": round(sum(rewards) / len(rewards), 4),
            "max_reward": max(rewards),
            "svelte_pass_rate": round(sum(1 for x in sv_flags if x) / len(sv_flags), 3) if sv_flags else None,
            "leaks": sum(s["leaks"] for s in scored),
            "kl": round(mean_kl_val, 5),
            "grad_norm": round(grad_norm, 4),
        }
        history.append(rec)
        if step == 1 or step % 4 == 0 or step == args.steps:
            print(f"[rlvr] step={step}/{args.steps} pool={item['pool'][:18]} r_mean={rec['mean_reward']:.3f} sv={rec['svelte_pass_rate']} leaks={rec['leaks']} kl={rec['kl']:.4f} elapsed={time.time()-t0:.0f}s", flush=True)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    model.set_adapter("policy")
    model.save_pretrained(str(args.output_dir), selected_adapters=["policy"])
    sub = args.output_dir / "policy"
    if sub.is_dir():
        for fp in sub.iterdir():
            fp.replace(args.output_dir / fp.name)
        sub.rmdir()

    receipt = {
        "schema": "sakae-small-rlvr-grpo-receipt-v2",
        "base_model": MODEL_ID,
        "base_revision": MODEL_REV,
        "sft_adapter": str(args.sft_adapter),
        "steps_completed": step,
        "group_size": args.group_size,
        "max_new_tokens": args.max_new_tokens,
        "beta_kl": args.beta_kl,
        "anchor_nll_weight": args.anchor_nll_weight,
        "elapsed_sec": round(time.time() - t0, 1),
        "mean_reward_first10": round(sum(h["mean_reward"] for h in history[:10]) / max(1, len(history[:10])), 4),
        "mean_reward_last10": round(sum(h["mean_reward"] for h in history[-10:]) / max(1, len(history[-10])), 4),
        "history": history,
    }
    (args.output_dir / "RLVR_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(f"[rlvr] DONE steps={step} saved={args.output_dir}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
