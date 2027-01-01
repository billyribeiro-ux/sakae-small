#!/usr/bin/env python3
"""Six-track clipped policy optimization with a frozen reference and post-update drift checks."""
from collections import Counter
from v4_policy import setup_policy, completion_logps, select
import math

import argparse
import json
import pathlib
import sys
import time
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "evals"))
import rlvr_grpo_v2 as v2  # noqa: E402
import sakae_stack_100_grader as g4  # noqa: E402
sys.path.insert(0, str(REPO_ROOT / "pipeline"))
import v4_ship_reward
import v4_numerics
import v4_rust_repair as rust
import v4_smoke_relay as relay


def rollout_thinking(task, limit):
    # The short Rust budget exhausted seven of eight samples on the A100.
    if task["track"] == "rust_2024" and limit <= 2048:
        return False
    return bool(task.get("enable_thinking", True))


def rollout_prompt(tok, task, limit):
    from v4_rust_guidance import guide
    messages = guide(task,rust.messages(task))
    options = dict(tokenize=False, add_generation_prompt=True, enable_thinking=rollout_thinking(task, limit))
    if task.get("tools"):
        options["tools"] = task["tools"]
    text = tok.apply_chat_template(messages, **options)
    return tok.encode(text, add_special_tokens=False)


def grade_rollout(text, task):
    if task['track'] in ('rust_2024','wasm32'):
        if relay.enabled():
            return relay.request(task,text)
        import os
        if os.environ.get('SAKAE_RUST_SANDBOX')!='1' or sys.platform!='linux':
            if not g4.b200.extract_code_block(text,('rust','rs')):
                return dict(passed=False,reward=-1.,reason='missing_rust_block',details={})
            raise RuntimeError('An isolated compiler is required for generated code')
    if task['track']=='ship_auditor':
        return v4_ship_reward.grade(text,task,g4.grade_v4_task)
    base=g4.grade_v4_task(text,task,dense=True)
    if task['track']=='wasm32':
        return v4_numerics.grade(text,task,base)
    return base

MODEL_ID = v2.MODEL_ID
MODEL_REV = v2.MODEL_REV
DEFAULT_FROZEN_BENCHES = (
    REPO_ROOT / "evals" / "benchmarks" / "sakae_bench_200_v1.jsonl",
    REPO_ROOT / "evals" / "benchmarks" / "ship_auditor_bench_v2_2026.jsonl",
    REPO_ROOT / "evals" / "benchmarks" / "sakae_stack_100_v4.jsonl",
)


def verify_all_benches_disjoint(rl_tasks: list[dict[str, Any]], bench_paths: tuple[pathlib.Path, ...] = DEFAULT_FROZEN_BENCHES) -> list[str]:
    leaks: list[str] = []
    for bp in bench_paths:
        leaks.extend(v2.verify_prompt_bank_disjoint(rl_tasks, bp))
    return sorted(set(leaks))


TRACKS={"rust_2024","svelte5","sk35_ts","wasm32","agentic_grounding","ship_auditor"}


def balanced(tasks):
    return (Counter(t["track"] for t in tasks)==Counter({t:32 for t in TRACKS})
            and len({t["id"] for t in tasks})==192)


def stop_reason(steps,target,updates,ema,limit):
    if not math.isfinite(ema) or ema > limit:
        return "kl_limit"
    if steps<target:
        return "insufficient_updates"
    if any(not updates.get(track) for track in TRACKS):
        return "missing_track_updates"
    return "complete"


def eligible_group(task,results):
    if task["track"] in {"rust_2024","wasm32"} and not any(r["passed"] for r in results):
        return False
    return v2.compute_group_advantages([float(r["reward"]) for r in results]) is not None


def score_answer(task, raw):
    """Use the task-first callback convention of the isolated relay."""
    return grade_rollout(raw,task)


def sample_group(model,tok,task,size,limit,temp,grade=score_answer):
    """Keep all trajectories conditioned on exactly the same input."""
    import torch
    prompt=rollout_prompt(tok,task,limit)
    seq=torch.tensor([prompt],device=model.device).repeat(size,1)
    select(model,'default')
    model.eval()
    answers,results=[],[]
    with torch.no_grad():
        output=model.generate(input_ids=seq,attention_mask=torch.ones_like(seq),do_sample=True,
            use_cache=True,temperature=temp,top_k=20,top_p=.95,max_new_tokens=limit,pad_token_id=tok.eos_token_id)
    if output.shape[0]!=size or output.shape[1]<=len(prompt):
        raise RuntimeError("Missing completions")
    for row in output[:,len(prompt):].tolist():
        ids=row[:row.index(tok.eos_token_id)+1] if tok.eos_token_id in row else row
        raw=tok.decode(ids[:-1] if ids[-1]==tok.eos_token_id else ids,skip_special_tokens=False)
        result=grade(task,raw)
        if not math.isfinite(float(result['reward'])):
            raise FloatingPointError('Nonfinite grade')
        answers.append(ids)
        results.append(result)
    return prompt,answers,results


def first_repair(task,tok,answers,results):
    for i,(ids,result) in enumerate(zip(answers,results,strict=True)):
        if result["passed"]:
            continue
        raw=tok.decode(ids[:-1] if ids[-1]==tok.eos_token_id else ids,skip_special_tokens=False)
        draft=rust.repair_task(task,raw,result)
        if draft is not None:
            return i,draft
    return None,None


def policy_loss(new,old,ref,adv,args):
    import torch
    ratio=(new-old).clamp(-20,20).exp()
    clipped=ratio.clamp(1-args.eps_low,1+args.eps_high)
    delta=(ref-new).clamp(-20,20)
    return -torch.minimum(ratio*adv,clipped*adv)+args.kl_beta*(delta.expm1()-delta)


def training_tasks(args):
    import hashlib
    raw=args.prompts_jsonl.read_bytes()
    folder=getattr(args,'data_dir',None)
    if folder:
        source=pathlib.Path(folder)/'V4_APEX_CORPUS_RECEIPT.json'
        if source.exists():
            receipt=json.loads(source.read_text())
            if receipt.get('rlvr_sha256')!=hashlib.sha256(raw).hexdigest():
                raise ValueError('Prompt bank differs from corpus receipt')
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def run_dry_run(args: argparse.Namespace) -> int:
    if not args.init_adapter:
        raise ValueError("--init-adapter is required")
    tasks = training_tasks(args)
    leaks = verify_all_benches_disjoint(tasks)
    sched = v2.stratified_mixed_domain_schedule(tasks, seed=args.seed)
    tracks = sorted({str(t.get("track")) for t in tasks})
    first_6_tracks = [str(t.get("track")) for t in sched[: min(6, len(sched))]]

    # Sanity-check dense reward ladder on synthetic rust + xml + auditor samples (pure CPU, no GPU)
    xml_bad_r = g4.grade_v4_task("<tool_call><write_file><parameter=file_path>a</parameter></write_file></tool_call>", {"track": "agentic_grounding", "expect": {}}, dense=True)["reward"]
    aud_fp_r = g4.grade_v4_task('{"verdict":"FAIL","escalation_reason":null,"findings":[{"severity":"blocker","file":"a.rs","line":1,"title":"x","evidence":"y","impact":"z"}],"patches":[{"file":"a.rs","search":"x","replace":"y"}],"regression_test_patch":"// t"}', {"track": "ship_auditor", "expected_verdict": "PASS"}, dense=True)["reward"]

    numeric=[v4_numerics.contract(t) for t in tasks if t["track"]=="wasm32"]
    audited=[v4_ship_reward.case_for(t) for t in tasks if t['track']=='ship_auditor']
    ok = (
        len(audited)==len(numeric)==32 and balanced(tasks)
        and len(leaks) == 0
        and len(set(first_6_tracks)) == 6
        and xml_bad_r == -2.0
        and aud_fp_r <= -1.5
        and args.eps_high > args.eps_low
        and args.kl_beta > 0.0
    )
    import hashlib
    report = {
        "schema": "sakae-rlvr-dapo-v3-dry-run",
        "bank_sha256": hashlib.sha256(args.prompts_jsonl.read_bytes()).hexdigest(),
        "dry_run_ok": ok,
        "num_prompts": len(tasks),
        "browser_grounded_audits":len(audited),
        "numeric_witnesses":len(numeric),
        "tracks": tracks,
        "first_6_scheduled_tracks": first_6_tracks,
        "frozen_bench_leaks": leaks,
        "xml_malformed_penalty": xml_bad_r,
        "clean_pr_fp_penalty": aud_fp_r,
        "config": {
            "group_size": args.group_size,
            "max_steps": args.max_steps,
            "save_every": args.save_every,
            "eps_low": args.eps_low,
            "eps_high": args.eps_high,
            "kl_beta": args.kl_beta,
            "max_kl_ema": args.max_kl_ema,
            "lr": args.lr,
        },
    }
    print(json.dumps(report, indent=2))
    if not ok:
        raise RuntimeError(f"RLVR v3 --dry-run FAILED: {report}")
    return 0


def run_training(args: argparse.Namespace) -> int:
    import torch
    import os
    from v4_policy import probe
    if os.environ.get("SAKAE_SMOKE_RELAY")=="1":
        raise RuntimeError("Smoke-only relay cannot train")
    if os.environ.get("SAKAE_RUST_SANDBOX")!="1" and os.environ.get("SAKAE_COMPILER")!="docker-relay":
        raise RuntimeError("Generated Rust tests require the isolated Linux verifier")
    if not (args.group_size>=2 and args.max_steps>=len(TRACKS)*2 and args.save_every>0
            and args.lr>0 and args.max_kl_ema>0 and 0<args.eps_low<args.eps_high<1):
        raise ValueError("Invalid RL schedule")
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        raise FileExistsError(args.output_dir)
    from transformers import AutoModelForImageTextToText, AutoProcessor

    tasks = training_tasks(args)
    leaks = verify_all_benches_disjoint(tasks)
    if not balanced(tasks):
        raise ValueError("Invalid bank")
    if leaks:
        raise RuntimeError(f"Fail-closed: {len(leaks)} RL prompts overlap frozen benchmarks ({leaks[:5]})")

    sched = v2.stratified_mixed_domain_schedule(tasks, seed=args.seed)
    processor = AutoProcessor.from_pretrained(MODEL_ID, revision=MODEL_REV,size={"shortest_edge":65536,"longest_edge":524288})
    tok = processor.tokenizer

    base = AutoModelForImageTextToText.from_pretrained(MODEL_ID, revision=MODEL_REV, dtype=torch.bfloat16, device_map="auto")
    model,trainable_params=setup_policy(base,args.init_adapter,args.seed)
    attempts,updates=Counter(),Counter()
    optimizer = torch.optim.AdamW(trainable_params, lr=args.lr, weight_decay=0.01, betas=(0.9, 0.95))
    args.output_dir.mkdir(parents=True, exist_ok=True)

    kl_ema = 0.0
    step = 0
    history: list[dict[str, Any]] = []
    t0 = time.time()

    for _pass in range(4):
        if step >= args.max_steps or not math.isfinite(kl_ema) or kl_ema>args.max_kl_ema:
            break
        for task in sched:
            if step >= args.max_steps or not math.isfinite(kl_ema) or kl_ema>args.max_kl_ema:
                break
            attempts[task["track"]]+=1
            rust_task=task["track"]=="rust_2024"
            temperature=min(args.rollout_temp,.55) if rust_task else args.rollout_temp
            prompt_ids,comp_seqs,results=sample_group(model,tok,task,args.group_size,args.max_new_tokens,temperature)
            repair_index=None
            if rust_task and not any(r['passed'] for r in results):
                repair_index,repair=first_repair(task,tok,comp_seqs,results)
                if repair is not None:
                    prompt_ids,comp_seqs,results=sample_group(model,tok,repair,args.group_size,args.max_new_tokens,min(.4,temperature))
            rewards=[float(r["reward"]) for r in results]
            if not eligible_group(task,results):
                print(f"[rlvr_v3] no eligible update task={task['id']} passes={sum(r['passed'] for r in results)}", flush=True)
                continue
            advs=v2.compute_group_advantages(rewards)

            total_toks = sum(len(c) for c in comp_seqs)
            if total_toks == 0:
                continue

            with torch.no_grad():
                old=[completion_logps(model,prompt_ids,c) for c in comp_seqs]
                select(model,"reference")
                ref=[completion_logps(model,prompt_ids,c) for c in comp_seqs]
                select(model,"default")
            # The second pass sees a changed policy but uses the original rollout probabilities.
            for epoch in range(min(2,args.max_steps-step)):
                model.train()
                optimizer.zero_grad(set_to_none=True)
                for c,prior,frozen,adv in zip(comp_seqs,old,ref,advs,strict=True):
                    new=completion_logps(model,prompt_ids,c)
                    loss=policy_loss(new,prior,frozen,adv,args).sum()/total_toks
                    if not torch.isfinite(loss):
                        raise FloatingPointError("Nonfinite objective")
                    loss.backward()
                norm=float(torch.nn.utils.clip_grad_norm_(trainable_params,1.,error_if_nonfinite=True))
                optimizer.step()
                step+=1
                updates[task["track"]]+=1
                model.eval()
                with torch.no_grad():
                    kl=0.
                    for c,frozen in zip(comp_seqs,ref,strict=True):
                        diff=frozen-completion_logps(model,prompt_ids,c)
                        kl+=float((diff.expm1()-diff).sum())/total_toks
                kl_ema=kl if step==1 else .9*kl_ema+.1*kl
                rec=dict(step=step,task=task["id"],track=task["track"],mean_reward=sum(rewards)/len(rewards),
                         rollout_epoch=epoch,repair_index=repair_index,passes=sum(r["passed"] for r in results),grad_norm=norm,kl=kl,kl_ema=kl_ema)
                history.append(rec)
                print(json.dumps(rec),flush=True)
                if not math.isfinite(kl_ema) or kl_ema>args.max_kl_ema:
                    break
                if step%args.save_every==0:
                    rec["probe"]=probe(model,processor,args.data_dir)
                    ckpt=args.output_dir/f"checkpoint_step_{step}"
                    model.save_pretrained(str(ckpt),selected_adapters=["default"])
                    (ckpt/"probe.json").write_text(json.dumps(rec,indent=2)+"\n")

    reason=stop_reason(step,args.max_steps,updates,kl_ema,args.max_kl_ema)
    if reason=="complete":
        model.save_pretrained(str(args.output_dir),selected_adapters=["default"])
    receipt = {
        "status":reason,
        "attempts":dict(attempts),
        "updates":dict(updates),
        "schema": "sakae-rlvr-dapo-v3-receipt-v1",
        "init_adapter": str(args.init_adapter),
        "steps_completed": step,
        "final_kl_ema": round(kl_ema, 4),
        "elapsed_sec": round(time.time() - t0, 1),
        "history": history,
    }
    (args.output_dir / "RLVR_V3_RECEIPT.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    if reason!="complete":
        raise RuntimeError(reason)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Dense 6-Track Live-Compiler DAPO / GRPO v3 Trainer")
    ap.add_argument("--data-dir",type=pathlib.Path,default=REPO_ROOT/"data/sakae_mini_v4_apex")
    ap.add_argument("--init-adapter", type=pathlib.Path, required=True)
    ap.add_argument("--prompts-jsonl", type=pathlib.Path, required=True)
    ap.add_argument("--output-dir", type=pathlib.Path, required=True)
    ap.add_argument("--group-size", type=int, default=8)
    ap.add_argument("--max-steps", type=int, default=64)
    ap.add_argument("--save-every", type=int, default=8)
    ap.add_argument("--lr", type=float, default=2.5e-6)
    ap.add_argument("--rollout-temp", type=float, default=1.0)
    ap.add_argument("--max-new-tokens", type=int, default=2048)
    ap.add_argument("--eps-low", type=float, default=0.20)
    ap.add_argument("--eps-high", type=float, default=0.28)
    ap.add_argument("--kl-beta", type=float, default=0.04)
    ap.add_argument("--max-kl-ema", type=float, default=0.012)
    ap.add_argument("--seed", type=int, default=20261229)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    return run_dry_run(args) if args.dry_run else run_training(args)


if __name__ == "__main__":
    raise SystemExit(main())
