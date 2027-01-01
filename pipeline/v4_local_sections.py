"""Evaluate a typed editing workflow separately from the required full-file Rust smoke."""
import argparse
import json
import math
from pathlib import Path
from v4_local_smoke import ROOT, check_model, worker, host, bug_task, UPLOAD, sha
import v4_rust_sections as editor


def run(args):
    import mlx.core as mx
    from mlx_lm import load
    from mlx_lm.generate import batch_generate
    from mlx_lm.sample_utils import make_sampler
    pin = check_model(args.model)
    task, = [t for t in json.loads(worker.contracts()).values() if t['id']==UPLOAD]
    args.output.mkdir(exist_ok=False)
    def grade(source,text):
        return worker.evaluate(args.image,worker.payload(source,text))
    worker.controls(grade)
    model,tok=load(str(args.model))
    mx.random.seed(args.seed)
    results=dict(kind="typed sections, MLX base inference",seed=args.seed,model=pin['snapshot'],
        image=args.image,device=mx.device_info()['device_name'],acceptance={},task=UPLOAD,
        files={name:sha(ROOT/'pipeline'/name) for name in ['v4_local_sections.py','v4_rust_sections.py','v4_rust_guidance.py']},
        full_file_smoke=False,training=False)
    for kind,source,temp in [('build',task,.55),('bug_fix',bug_task(task),.4)]:
        specs=editor.sections(source)
        parts=[{} for _ in range(8)]
        grades=[{} for _ in range(8)]
        targets=[{s.name for s in specs} for _ in range(8)]
        summaries=[]
        for attempt in range(2):
            active=[i for i in range(8) if targets[i]]
            if not active:break
            for sec in specs:
                selected=[i for i in active if sec.name in targets[i]]
                if not selected:continue
                prompts=[sec.prompt(tok,grades[i].get('diagnostics'),parts[i].get(sec.name)) for i in selected]
                generated=batch_generate(model,tok,prompts,max_tokens=512,
                    sampler=make_sampler(temp=.35 if attempt else temp,top_p=.95,top_k=20),
                    return_token_ids=True,return_logprobs=True)
                for i,ids,scores,prompt in zip(selected,generated.token_ids,generated.logprobs,prompts,strict=True):
                    if not ids or not scores or not all(map(math.isfinite,scores)):
                        raise RuntimeError("Bad completion")
                    raw=tok.decode(ids,skip_special_tokens=False)
                    parts[i][sec.name]=editor.extract(sec,raw)
                    with (args.output/"sections.jsonl").open("a") as f:
                        f.write(json.dumps(dict(kind=kind,index=i,attempt=attempt,section=sec.name,
                            prompt=worker.digest(prompt),raw=raw))+"\n")
                print(kind,attempt,sec.name,len(selected),flush=True)
            for i in active:
                text=editor.assemble(source,parts[i])
                verdict=grade(source,"```rust\n"+text+"\n```")
                print(kind,attempt,i,verdict['reason'],verdict['diagnostics'][:1],flush=True)
                with (args.output/"generations.jsonl").open("a") as f:
                    f.write(json.dumps(dict(kind=kind,index=i,attempt=attempt,parts=parts[i],text=text,grade=verdict))+"\n")
                targets[i]=set() if verdict["passed"] else editor.affected(parts[i],text,verdict)
                grades[i]=verdict
            summaries.append(dict(original_indexes=active,passed=[grades[i]['passed'] for i in active]))
        results["acceptance"][kind]=host.acceptance(summaries[0],summaries[1] if len(summaries)>1 else None)
    results["behavior_passed"]=host.behavior_passed(results["acceptance"])
    results["logs"]={p.name:sha(p) for p in args.output.glob('*.jsonl')}
    (args.output/"report.json").write_text(json.dumps(results,indent=2,sort_keys=True)+"\n")
    print(results["acceptance"])
    return 0 if results["behavior_passed"] else 1


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('model',type=Path)
    cli.add_argument('image')
    cli.add_argument('output',type=Path)
    cli.add_argument('--seed',type=int,default=20261231)
    raise SystemExit(run(cli.parse_args()))
