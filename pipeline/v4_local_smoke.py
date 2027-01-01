"""Local, inference-only counterpart to the two Rust behavior checks. No CUDA certification."""
import argparse
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import v4_host_smoke as host
import v4_smoke_relay as worker
from v4_rust_fixture import bug_task
from v4_rust_repair import UPLOAD
import rlvr_grpo_v3 as rl


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check_model(folder):
    pin = json.loads((ROOT / "reports/v4_gpu_cache.json").read_bytes())[0]
    if pin["repo"] != host.sft.MODEL_ID or pin["snapshot"] != host.sft.MODEL_REV:
        raise ValueError("Unexpected model pin")
    if {p.name for p in folder.glob("model*.safetensors")} != {
        key for key in pin["files"] if key.endswith(".safetensors")
    }:
        raise ValueError("Unexpected weight set")
    for name, (size, digest) in pin["files"].items():
        path = folder / name
        if path.stat().st_size != size or sha(path) != digest:
            raise ValueError("Bad model asset " + name)
    return pin


def prompts(tok, task, failures):
    if failures is None:
        return list(range(8)), [rl.rollout_prompt(tok, task, 2048)] * 8
    indexes, batch = [], []
    for i, row in enumerate(failures):
        if not row["grade"]["passed"]:
            revision = host.revision_task(task, row["text"], row["grade"])
            indexes.append(i)
            batch.append(rl.rollout_prompt(tok, revision, 2048))
    return indexes, batch


def run(args):
    import mlx.core as mx
    from mlx_lm import load
    from mlx_lm.generate import batch_generate
    from mlx_lm.sample_utils import make_sampler

    pin = check_model(args.model)
    bank = ROOT / "data/sakae_mini_v4_ready/rlvr_v4_prompts.jsonl"
    task, = [t for t in map(json.loads, bank.read_bytes().splitlines()) if t["id"] == UPLOAD]
    args.output.mkdir(exist_ok=False)
    def grade(source, text):
        return worker.evaluate(args.image, worker.payload(source, text))
    worker.controls(grade)
    model, tok = load(str(args.model))
    mx.random.seed(args.seed)
    meta = dict(snapshot=pin["snapshot"], model=pin["repo"], seed=args.seed, image=args.image,
                device=mx.device_info()["device_name"], bank=sha(bank), training=False,
                kind="MLX BF16 base inference only", cuda_tested=False, task=UPLOAD,
                versions={k:importlib.metadata.version(k) for k in ("mlx","mlx-lm","transformers")},
                sources={k:sha(ROOT/k) for k in ("pipeline/v4_local_smoke.py","pipeline/v4_rust_guidance.py",
                    "pipeline/v4_host_smoke.py","pipeline/v4_rust_repair.py","rlvr_grpo_v3.py","pipeline/v4_rust_fixture.py")},
                acceptance={}, attempts=[])
    print("Base loaded", meta["device"], flush=True)
    for kind, source, temp in [("build", task, .55), ("bug_fix", bug_task(task), .4)]:
        groups = []
        first = None
        for attempt in range(2):
            indexes, batch = prompts(tok, source, first)
            if not batch:
                break
            temperature = .35 if attempt else temp
            generated = batch_generate(model, tok, batch, max_tokens=2560 if attempt else 2048,
                sampler=make_sampler(temp=temperature,top_p=.95,top_k=20),
                return_token_ids=True, return_logprobs=True)
            group = []
            print(kind, attempt, generated.stats, flush=True)
            for i, prompt, ids, scores in zip(indexes, batch, generated.token_ids, generated.logprobs, strict=True):
                if not ids or not scores or not all(math.isfinite(s) for s in scores):
                    raise RuntimeError("Empty output or invalid log probabilities")
                text = tok.decode(ids, skip_special_tokens=False)
                verdict = grade(source, text)
                row = dict(index=i, kind=kind, attempt=attempt, grade=verdict, text=text,
                           prompt_sha256=worker.digest(prompt), tokens=len(ids), sha256=worker.digest(ids))
                group.append(row)
                with (args.output / "generations.jsonl").open("a") as f:
                    f.write(json.dumps(row,ensure_ascii=False)+"\n")
                print(kind, attempt, i, verdict["reason"], verdict["diagnostics"][:2], flush=True)
            summary = dict(kind=kind, attempt=attempt, temperature=temperature, original_indexes=indexes,
                           passed=[x["grade"]["passed"] for x in group],
                           response_hashes=[x["sha256"] for x in group])
            groups.append(summary)
            meta["attempts"].append(summary)
            first = group
        meta["acceptance"][kind] = host.acceptance(groups[0], groups[1] if len(groups)>1 else None)
    meta["behavior_passed"] = host.behavior_passed(meta["acceptance"])
    meta["generations_sha256"] = sha(args.output / "generations.jsonl")
    (args.output / "report.json").write_text(json.dumps(meta, indent=2, sort_keys=True)+"\n")
    print(meta["acceptance"], flush=True)
    return 0 if meta["behavior_passed"] else 1


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("model",type=Path)
    cli.add_argument("image")
    cli.add_argument("output",type=Path)
    cli.add_argument("--seed",type=int,default=20261231)
    sys.exit(run(cli.parse_args()))
