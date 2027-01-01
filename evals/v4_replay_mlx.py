"""Offline greedy decoding. Keep benchmark scaffolding and training data separate."""
import collections,hashlib,sys,time,json,argparse
from pathlib import Path
from compare_sakae_exports import ROOT,MODELS,frozen

def sha(data):
    return hashlib.sha256(data).hexdigest()

def chat(row):
    return row.get('messages') or [{'role':'user','content':row['prompt']}]

def decode(model,tok,items,out,limit,think,group):
    import mlx.core as mx
    from mlx_lm import batch_generate
    from mlx_lm.sample_utils import make_sampler
    done=set()
    if out.exists():
        for row in map(json.loads,out.read_text().splitlines()):
            assert row['cap']==limit and row['think']==think and row['id'] not in done
            done.add(row['id'])
    items=[s for s in items if s['id'] not in done]
    for i in range(0,len(items),group):
        batch=items[i:i+group]
        prompts=[tok.encode(tok.apply_chat_template(chat(t),tokenize=False,enable_thinking=think,
                    add_generation_prompt=True),add_special_tokens=False) for t in batch]
        mx.random.seed(42)
        start=time.monotonic()
        res=batch_generate(model,tok,prompts,max_tokens=limit,return_token_ids=True,
            sampler=make_sampler(temp=0.),prefill_step_size=512,prefill_batch_size=1,completion_batch_size=len(batch))
        elapsed=round(time.monotonic()-start,3)
        with out.open('a') as f:
            for t,p,ids,txt in zip(batch,prompts,res.token_ids,res.texts,strict=True):
                f.write(json.dumps(dict(id=t['id'],track=t['track'],subtrack=t.get('subtrack'),prompt_hash=sha(json.dumps(p).encode()),
                    prompt_tokens=len(p),tokens=len(ids),cap=limit,batch=i,elapsed=elapsed,text=txt,think=think))+'\n')
        print(i,batch[0]['id'],elapsed,list(map(len,res.token_ids)),round(mx.get_peak_memory()/2**30,2),flush=True)
        mx.clear_cache()

def start(bits,adapter=None):
    import mlx.core as mx
    from mlx_lm import load
    mx.set_memory_limit(25*1024**3)
    mx.set_cache_limit(384*1024**2)
    return load(str(Path.home()/'models'/MODELS[bits]),adapter_path=str(adapter) if adapter else None)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('dest',type=Path)
    p.add_argument('--bits',type=int,choices=[6,8],default=6)
    p.add_argument('--limit',type=int,default=3072)
    p.add_argument('--group',type=int,default=10)
    p.add_argument('--direct',action='store_true')
    p.add_argument('--context',action='store_true')
    p.add_argument('--example',action='store_true')
    p.add_argument('--adapter',type=Path)
    p.add_argument('--track',choices=['motion_gsap_lenis','drizzle_sk37','webgpu_shaders_wasm','sk35_ts','svelte5','rust_2024'],default='motion_gsap_lenis')
    a=p.parse_args()
    items=[t for t in frozen() if t['track']==a.track]
    assert items and all(t['enable_thinking'] and not t.get('tools') for t in items)
    if a.context:
        sys.path.insert(0,str(ROOT/'runtime'))
        from stack_context import contextualize
        items=[dict(t,messages=contextualize(t['track'],chat(t))) for t in items]
    if a.example:
        sys.path.insert(0,str(ROOT/'runtime'))
        from stack_examples import augment
        if a.dest.exists():raise FileExistsError(a.dest)
        for task in items:
            key,task['messages']=augment(task['track'],chat(task))
            print(task['id'],key,flush=True)
    decode(*start(a.bits,a.adapter),items,a.dest,a.limit,not a.direct,a.group)
