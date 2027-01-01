"""Matched greedy local inference. Raw completions stay local and are never used as training inputs."""
from pathlib import Path
import json,hashlib,time,sys,collections

ROOT=Path(__file__).resolve().parents[1]
MODELS={8:'sakae-mini-q8',6:'sakae-mini'}
def frozen():
    tests=[]
    for name,lock in [('sakae_bench_200_v1','SAKAE_BENCH_200_LOCK'),('sakae_stack_100_v4','SAKAE_STACK_100_V4_LOCK')]:
        base=ROOT/'evals/benchmarks'
        payload=(base/(name+'.jsonl')).read_bytes()
        if hashlib.sha256(payload).hexdigest()!=json.loads((base/(lock+'.json')).read_text())['sha256']:
            raise ValueError(name)
        tests.extend(map(json.loads,payload.splitlines()))
    assert len({r['id'] for r in tests})==300
    return tests

def generate(out):
    from mlx_lm import load,batch_generate
    import mlx.core as mx
    from mlx_lm.sample_utils import make_sampler
    from itertools import zip_longest
    tests=frozen()
    bits=int(sys.argv[2])
    mx.set_memory_limit(18*1024**3)
    mx.set_cache_limit(256*1024**2)
    models={bits:load(str(Path.home()/'models'/MODELS[bits]))}
    encoded={}
    for t in tests:
        msgs=t.get('messages') or [{'role':'user','content':t['prompt']}]
        for m in msgs:
            for c in m.get('tool_calls',[]):
                fn=c.get('function',{})
                if isinstance(fn.get('arguments'),str):
                    fn['arguments']=json.loads(fn['arguments'])
        options=dict(tokenize=False,enable_thinking=t.get('enable_thinking',True),add_generation_prompt=True)
        if t.get('tools'):options['tools']=t['tools']
        prompts=[tok.encode(tok.apply_chat_template(msgs,**options),add_special_tokens=False) for model,tok in models.values()]
        encoded[t['id']]=prompts[0]
    by_track=collections.defaultdict(list)
    for t in tests:
        by_track[t['track']].append(t)
    # Interleave tracks in each wave. Keep long prompt prefill separate.
    batches=[]
    for wave in zip_longest(*[items for track,items in by_track.items() if track!='ide_agentic_20k']):
        batches.extend(t for t in wave if t)
    order=[batches[i:i+5] for i in range(0,len(batches),5)]
    long=by_track['ide_agentic_20k']
    order.extend(long[i:i+1] for i in range(len(long)))
    done={(r['bits'],r['id']) for r in map(json.loads,out.read_text().splitlines())} if out.exists() else set()
    for i,items in enumerate(order):
        if i<int(sys.argv[3]):
            todo=[t for t in items if (bits,t['id']) not in done]
            if not todo:continue
            prompts=[encoded[t['id']] for t in todo]
            model,tok=models[bits]
            limit=1024
            mx.random.seed(42)
            start=time.monotonic()
            result=batch_generate(model,tok,prompts,max_tokens=limit,return_token_ids=True,
                        sampler=make_sampler(temp=0.0),prefill_step_size=256,prefill_batch_size=1,completion_batch_size=len(todo))
            elapsed=time.monotonic()-start
            with out.open('a') as f:
                for t,p,tokens,text in zip(todo,prompts,result.token_ids,result.texts,strict=True):
                    row=dict(id=t['id'],track=t['track'],bits=bits,batch=i,prompt_hash=hashlib.sha256(json.dumps(p).encode()).hexdigest(),
                        prompt_tokens=len(p),tokens=len(tokens),cap=limit,elapsed_batch_s=round(elapsed,3),text=text)
                    f.write(json.dumps(row,ensure_ascii=False)+'\n')
            print(i,bits,len(todo),round(elapsed,1),sum(map(len,result.token_ids)),round(mx.get_peak_memory()/2**30,2),flush=True)
            mx.clear_cache()

if __name__=='__main__':
    generate(Path(sys.argv[1]))
