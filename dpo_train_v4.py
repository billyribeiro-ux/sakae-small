#!/usr/bin/env python3
"""Offline DPO with a frozen SFT reference and a chosen-answer NLL term.

The dry run checks the pair structure. The token audit verifies both sides
against the processor before the training package is sealed."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import pathlib
import random
import time
from typing import Any

MODEL_ID = "Qwen/Qwen3.5-9B"
MODEL_REV = "c202236235762e1c871ad0ccb60c8ee5ba337b9a"


def dpo_nll_loss_scalar(
    pol_chosen_logp: float,
    pol_rejected_logp: float,
    ref_chosen_logp: float,
    ref_rejected_logp: float,
    chosen_tokens: int,
    *,
    beta: float = 0.1,
    anchor_nll_weight: float = 0.10,
) -> tuple[float, dict[str, float]]:
    """Pure CPU-testable DPO + chosen-NLL anchor loss scalar."""
    pol_margin = pol_chosen_logp - pol_rejected_logp
    ref_margin = ref_chosen_logp - ref_rejected_logp
    logits = beta * (pol_margin - ref_margin)
    # Stable -log(sigmoid(logits)) = log(1 + exp(-logits))
    if logits >= 0:
        dpo_loss = math.log1p(math.exp(-logits))
    else:
        dpo_loss = -logits + math.log1p(math.exp(logits))
    nll_chosen = -pol_chosen_logp / float(max(1, chosen_tokens))
    total = dpo_loss + anchor_nll_weight * nll_chosen
    return total, {
        "dpo_loss": round(dpo_loss, 6),
        "nll_chosen": round(nll_chosen, 6),
        "total_loss": round(total, 6),
        "margin": round(pol_margin - ref_margin, 6),
        "reward_acc": 1.0 if (pol_margin > ref_margin) else 0.0,
    }


def validate_answer(row, answer):
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Empty DPO answer")
    if row["category"] == "ship_auditor_contrastive":
        if not isinstance(json.loads(answer),dict):
            raise ValueError(f"Missing auditor JSON in {row['id']}")
    elif not (answer.startswith("<think>") and answer.count("<think>")==answer.count("</think>")==1
              and answer.split("</think>")[1].strip()):
        raise ValueError(f"Invalid reasoning boundary in {row['id']}")


def validate_dpo_dataset(dpo_jsonl: pathlib.Path) -> dict[str, Any]:
    if not dpo_jsonl.is_file():
        raise FileNotFoundError(f"DPO JSONL not found: {dpo_jsonl}")
    rows = [json.loads(l) for l in dpo_jsonl.read_text(encoding="utf-8").splitlines() if l.strip()]
    bad = 0
    cats: dict[str, int] = {}
    for r in rows:
        if not r.get("prompt_messages") or not r.get("chosen") or not r.get("rejected") or r["chosen"] == r["rejected"]:
            bad += 1
        else:
            try:
                for side in ("chosen","rejected"):
                    validate_answer(r,r[side])
            except (ValueError,KeyError):
                bad += 1
        c = str(r.get("category") or "other")
        cats[c] = cats.get(c, 0) + 1
    return {
        "schema": "sakae-v4-dpo-dry-run",
        "dry_run_ok": (len(rows) >= 16 and bad == 0),
        "num_pairs": len(rows),
        "bad_pairs": bad,
        "categories": cats,
        "sha256": hashlib.sha256(dpo_jsonl.read_bytes()).hexdigest(),
    }


def encode_pair(tok, row, max_len):
    """Use the exact assistant prefix used at inference, including the reasoning boundary."""
    auditor = row["category"] == "ship_auditor_contrastive"
    messages = row["prompt_messages"]
    kw = dict(tokenize=False, enable_thinking=not auditor)
    if row.get("tools"):
        kw["tools"] = row["tools"]
    encode = lambda text: tok.encode(text, add_special_tokens=False)
    prefix = tok.apply_chat_template(messages,add_generation_prompt=True,**kw)
    prompt = encode(prefix)
    answers = []
    for key in ("chosen","rejected"):
        answer = row[key]
        validate_answer(row,answer)
        full = tok.apply_chat_template(messages+[{"role":"assistant","content":answer}],
                                       add_generation_prompt=False,**kw)
        ids = encode(full.removesuffix("\n"))
        target = ids[len(prompt):]
        if (not prompt or ids[:len(prompt)]!=prompt or not target or target[-1]!=tok.eos_token_id
                or target.count(tok.eos_token_id)!=1 or len(ids)>max_len):
            raise ValueError(f"Invalid prefix, EOS or context length in {row['id']}:{key}")
        decoded = tok.decode(target[:-1],skip_special_tokens=False)
        if "<think>" in decoded or decoded.count("</think>")!=int(not auditor):
            raise ValueError(f"Unbalanced reasoning in {row['id']}:{key}")
        if decoded.split("</think>")[-1].strip()!=answer.split("</think>")[-1].strip():
            raise ValueError(f"Visible answer changed in {row['id']}:{key}")
        answers.append(target)
    if answers[0]==answers[1]:
        raise ValueError(f"Identical token targets in {row['id']}")
    return prompt,*answers


def backward_pair(model, encoded, beta, anchor_weight, scale):
    """Exact DPO derivative by recomputation. Keep one policy graph at a time."""
    import torch
    from v4_policy import completion_logps, select
    p,c,r = encoded
    model.eval()
    with torch.no_grad():
        select(model,"reference")
        ref = completion_logps(model,p,c).sum() - completion_logps(model,p,r).sum()
        select(model,"default")
        chosen = completion_logps(model,p,c).sum()
        margin = chosen - completion_logps(model,p,r).sum() - ref
        loss = torch.nn.functional.softplus(-beta*margin) - anchor_weight*chosen/len(c)
        if not torch.isfinite(loss):
            raise FloatingPointError("Nonfinite DPO loss")
        slope = -beta*torch.sigmoid(-beta*margin)
    model.train()
    for answer,coeff in ((c,slope-anchor_weight/len(c)),(r,-slope)):
        (completion_logps(model,p,answer).sum()*coeff*scale).backward()
    return loss.item(),float(margin.item()>0)


def batch_scales(rows, factors, size):
    """Renormalize within each optimizer update, including a partial last group."""
    for offset in range(0,len(rows),size):
        group=rows[offset:offset+size]
        weights=[factors.get(row.get("id"),1.0) for row in group]
        total=sum(weights)
        for row,w in zip(group,weights,strict=True):
            yield row,w/total


def run_dry_run(args: argparse.Namespace) -> int:
    rep = validate_dpo_dataset(args.dpo_jsonl)
    from v4_policy import diversity_profile,exposure_weights,separate_batches
    profile=diversity_profile(args.dpo_jsonl.parent)
    rows=[json.loads(s) for s in args.dpo_jsonl.read_text().splitlines() if s.strip()]
    rep["density_adjusted_pairs"]=len(exposure_weights(profile,"dpo",rows))
    shuffled=rows.copy()
    random.Random(args.seed).shuffle(shuffled)
    _,rep['batch_conflicts']=separate_batches(shuffled,profile,'dpo',args.grad_accum)
    if args.tokenizer:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(args.tokenizer,local_files_only=True)
        lengths = [len(p)+max(len(c),len(r)) for p,c,r in
                   (encode_pair(tok,json.loads(line),args.max_seq_len) for line in args.dpo_jsonl.read_text().splitlines())]
        rep.update(tokenized_pairs=len(lengths),max_length=max(lengths))
    rep["config"] = {
        "beta": args.beta,
        "anchor_nll_weight": args.anchor_nll_weight,
        "lr": args.lr,
        "grad_accum": args.grad_accum,
        "epochs": args.epochs,
        "max_seq_len": args.max_seq_len,
    }
    print(json.dumps(rep, indent=2))
    if not rep["dry_run_ok"]:
        raise RuntimeError(f"DPO --dry-run FAILED: {rep}")
    return 0


def run_training(args: argparse.Namespace) -> int:
    import torch
    from v4_policy import setup_policy, probe, diversity_profile, exposure_weights, separate_batches
    from transformers import AutoModelForImageTextToText, AutoProcessor

    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        raise FileExistsError(args.output_dir)
    if not (args.beta>0 and args.lr>0 and args.grad_accum>0 and args.epochs>0 and float(args.epochs).is_integer()):
        raise ValueError("Expected positive rates and whole DPO epochs")
    meta = validate_dpo_dataset(args.dpo_jsonl)
    if not meta["dry_run_ok"]:
        raise RuntimeError(f"Invalid DPO dataset: {meta}")
    rows = [json.loads(l) for l in args.dpo_jsonl.read_text(encoding="utf-8").splitlines() if l.strip()]
    profile=diversity_profile(args.dpo_jsonl.parent)
    factors=exposure_weights(profile,"dpo",rows)
    rng = random.Random(args.seed)

    processor = AutoProcessor.from_pretrained(MODEL_ID, revision=MODEL_REV,size={"shortest_edge":65536,"longest_edge":524288})
    tok = processor.tokenizer

    base = AutoModelForImageTextToText.from_pretrained(MODEL_ID, revision=MODEL_REV, dtype=torch.bfloat16, device_map="auto")
    model,trainable_params=setup_policy(base,args.sft_adapter,args.seed)
    initial=probe(model,processor,args.dpo_jsonl.parent)
    intermediate=[]
    optimizer = torch.optim.AdamW(trainable_params, lr=args.lr, weight_decay=0.01, betas=(0.9, 0.95))
    args.output_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    step = 0
    accum = 0
    skipped = 0
    running_loss = 0.0
    running_acc = 0.0
    optimizer.zero_grad(set_to_none=True)

    for ep in range(max(1, int(math.ceil(args.epochs)))):
        rng.shuffle(rows)
        rows,layout=separate_batches(rows,profile,"dpo",args.grad_accum)
        for position,(row,scale) in enumerate(batch_scales(rows,factors,args.grad_accum),1):
            encoded=encode_pair(tok,row,args.max_seq_len)
            value,correct=backward_pair(model,encoded,args.beta,args.anchor_nll_weight,scale)
            accum += 1
            running_loss += value*scale
            running_acc += correct*scale
            if accum >= args.grad_accum or position==len(rows):
                gn = float(torch.nn.utils.clip_grad_norm_(trainable_params, 1.0,error_if_nonfinite=True).item())
                optimizer.step()
                optimizer.zero_grad(set_to_none=True)
                step += 1
                if step % 8 == 0:
                    panel=probe(model,processor,args.dpo_jsonl.parent)
                    intermediate.append({"step":step,**panel})
                    print(f"[dpo_v4] step={step} validation_nll={panel['mean_nll']:.5f}",flush=True)
                avg_l = running_loss
                avg_acc = running_acc
                print(f"[dpo_v4] ep={ep+1} step={step} loss={avg_l:.4f} acc={avg_acc:.3f} gn={gn:.3f} elapsed={time.time()-t0:.0f}s", flush=True)
                accum = 0
                running_loss = 0.0
                running_acc = 0.0

    if not step:
        raise RuntimeError("Zero updates")
    final=probe(model,processor,args.dpo_jsonl.parent)
    model.set_adapter("default")
    model.save_pretrained(str(args.output_dir), selected_adapters=["default"])
    receipt = {
        "schema": "sakae-v4-dpo-receipt-v1",
        "sft_adapter": str(args.sft_adapter),
        "dpo_jsonl": str(args.dpo_jsonl),
        "dpo_sha256": meta["sha256"],
        "steps_completed": step, "batch_conflicts":layout,
        "density_adjusted_pairs": len(factors),
        "sft_probe":initial,"dpo_probe":final,"intermediate_probes":intermediate,
        "skipped_overlong": skipped,
        "elapsed_sec": round(time.time() - t0, 1),
    }
    (args.output_dir / "DPO_V4_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Sakae Mini V4 Stage 2 DPO + NLL Anchor Trainer")
    ap.add_argument("--sft-adapter", type=pathlib.Path, required=True)
    ap.add_argument("--dpo-jsonl", type=pathlib.Path, required=True)
    ap.add_argument("--output-dir", type=pathlib.Path, required=True)
    ap.add_argument("--beta", type=float, default=0.1)
    ap.add_argument("--anchor-nll-weight", type=float, default=0.10)
    ap.add_argument("--lr", type=float, default=1.5e-5)
    ap.add_argument("--grad-accum", type=int, default=16)
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--max-seq-len", type=int, default=20480)
    ap.add_argument("--seed", type=int, default=20261229)
    ap.add_argument("--tokenizer",type=pathlib.Path,help="Local tokenizer for full dry run")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.epochs < 1 or not args.epochs.is_integer() or args.grad_accum<1:
        ap.error("Expected positive integer epochs and grad accumulation")
    return run_dry_run(args) if args.dry_run else run_training(args)


if __name__ == "__main__":
    raise SystemExit(main())
