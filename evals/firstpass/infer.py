"""One direct completion per brief. No compiler feedback, examples, rollouts or tools executed."""
import argparse
import hashlib
import importlib.metadata as packages
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT/'evals'), str(ROOT/'pipeline'), str(ROOT)]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(obj):
    return sha(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode())


def inputs(suite):
    if suite == 'fresh':
        raw = (HERE/'briefs.jsonl').read_bytes()
        lock = json.loads((HERE/'lock.json').read_bytes())
        if sha(raw) != lock['briefs'] or lock['runner'] != sha(Path(__file__).read_bytes()):
            raise ValueError('changed brief or runner')
        return list(map(json.loads,raw.splitlines()))
    if suite == 'frozen':
        from compare_sakae_exports import frozen
        return frozen()
    if suite == 'long':
        from run_20k_qwen_stress_replay import TESTS, TOOLS
        return [dict(id=k,track='stress',messages=m,tools=TOOLS) for k,m in TESTS]
    if suite == 'open':
        return [t for key in ('visual','transfer') for t in map(json.loads,
                (ROOT/'evals/benchmarks'/f'v4_{key}_holdouts.jsonl').read_bytes().splitlines())]
    raise ValueError(suite)


def prompt(tok, task):
    messages=task.get('messages') or [{'role':'user','content':task['prompt']}]
    messages=json.loads(json.dumps(messages))
    for m in messages:
        for c in m.get('tool_calls',[]):
            fn=c.get('function',{})
            if isinstance(fn.get('arguments'),str):
                fn['arguments']=json.loads(fn['arguments'])
    options=dict(tokenize=False,enable_thinking=False,add_generation_prompt=True)
    if task.get('tools'):
        options['tools']=task['tools']
    return tok.encode(tok.apply_chat_template(messages,**options),add_special_tokens=False)


def run(model_dir, dest, suites):
    import mlx.core as mx
    from mlx_lm import load, batch_generate
    from mlx_lm.sample_utils import make_sampler
    from v4_local_smoke import check_model
    pins=dict(line.split('==') for line in (ROOT/'toolchains/v4/macos-py313.lock').read_text().splitlines())
    if not all(packages.version(k)==v for k,v in pins.items()):
        raise ValueError('Environment is not locked')
    pin=check_model(model_dir)
    mx.set_memory_limit(49*1024**3)
    mx.set_cache_limit(1024**3)
    model,tok=load(str(model_dir))
    for suite in suites:
        rows=inputs(suite)
        if len({t['id'] for t in rows})!=len(rows):
            raise ValueError('nonunique ID')
        groups={}
        encoded={}
        for item in rows:
            k=item['id']
            encoded[k]=prompt(tok,item)
            groups.setdefault((len(encoded[k])>4800,item.get('track','visual')),[]).append(k)
        tasks={t['id']:t for t in rows}
        batches=[]
        for (long,track),ids in groups.items():
            width=3 if long else (8 if suite in ('fresh','open') else 18)
            batches.extend(ids[i:i+width] for i in range(0,len(ids),width))
        meta=dict(suite=suite,model=pin['repo'],revision=pin['snapshot'],device=mx.device_info()['device_name'],
                  runner=sha(Path(__file__).read_bytes()),tasks=digest(rows),thinking=False,
                  temperature=0,attempts=1,batches=batches,pins=pins,cap=6144 if suite in ('fresh','open') else 4096)
        dest.mkdir(exist_ok=True)
        config=dest/(suite+'.json')
        output=dest/(suite+'.jsonl')
        if config.exists() and json.loads(config.read_bytes())!=meta:
            raise ValueError('stale run directory')
        config.write_text(json.dumps(meta,indent=2)+'\n')
        done=set()
        if output.exists():
            for r in map(json.loads,output.read_bytes().splitlines()):
                if r['id'] in done or r['prompt']!=digest(encoded[r['id']]) or r['response']!=sha(r['text'].encode()):
                    raise ValueError('stale response')
                done.add(r['id'])
        print(suite,len(tasks),len(batches),'batches',flush=True)
        for i,ids in enumerate(batches):
            if set(ids)<=done:
                continue
            if set(ids)&done:
                raise ValueError('incomplete batch')
            t0=time.monotonic()
            mx.random.seed(20261231)
            res=batch_generate(model,tok,[encoded[k] for k in ids],max_tokens=meta['cap'],
                sampler=make_sampler(temp=0.),return_token_ids=True,prefill_step_size=512,
                prefill_batch_size=1,completion_batch_size=len(ids))
            with output.open('a') as out:
                for k,seq,txt in zip(ids,res.token_ids,res.texts,strict=True):
                    if not seq:
                        raise ValueError('no tokens')
                    row=dict(id=k,batch=i,task=digest(tasks[k]),prompt=digest(encoded[k]),input_tokens=len(encoded[k]),
                             tokens=len(seq),cap=meta['cap'],text=txt,response=sha(txt.encode()),token_hash=digest(seq))
                    print(json.dumps(row,ensure_ascii=False),file=out)
                    done.add(k)
            print(i,ids[0],len(done),max(map(len,res.token_ids)),round(time.monotonic()-t0,1),
                  round(mx.get_peak_memory()/2**30,1),flush=True)
            mx.clear_cache()
        if done!=set(tasks):
            raise RuntimeError('missing submissions')


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('model',type=Path)
    cli.add_argument('out',type=Path)
    cli.add_argument('suites',nargs='+',choices=['fresh','frozen','long','open'])
    args=cli.parse_args()
    run(args.model,args.out,args.suites)
