"""Offline inference. Model input consists only of the brief and applicable tool definitions."""
import importlib.metadata as pkg
import json
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/'firstpass'))
from infer import digest,sha
from report import require

SEED=20270101
SAMPLER=dict(temp=.6,top_p=.95,top_k=20)
CALIBRATION=('parcel','lenses','output','lift','codec','mirror','layers','asset')

def encode(tok,t,thinking=True):
    require(set(t) in ({'id','track','prompt'},{'id','track','prompt','tools'}),'metadata in brief')
    opts=dict(tokenize=False,add_generation_prompt=True,enable_thinking=thinking)
    if 'tools' in t:opts['tools']=t['tools']
    raw=tok.apply_chat_template([dict(role='user',content=t['prompt'])],**opts)
    require(raw.endswith('<think>\n' if thinking else '</think>\n\n'),'generation marker')
    return tok.encode(raw,add_special_tokens=False)


def final_text(decoded):
    # Only the final answer is public. An unfinished generation has no answer.
    _,end,text=decoded.partition('</think>')
    return text if end else ''


BUDGET=3072

class Limit:
    """End reasoning once, using the model's native boundary. No hints or edits."""
    def __init__(self, marker):
        self.marker=marker
        self.steps=0
        self.limited=False

    def __call__(self,tokens,logits):
        import mlx.core as mx
        self.steps+=1
        if self.steps==BUDGET+1 and not bool(mx.any(tokens==self.marker).item()):
            self.limited=True
            only=mx.full(logits.shape,-float('inf'))
            only[...,self.marker]=0.
            return only
        return logits


def bounded(model,tok,inputs,cap):
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    from types import SimpleNamespace
    marker,=tok.encode('</think>',add_special_tokens=False)
    limits=[Limit(marker) for _ in inputs]
    gen=BatchGenerator(model,stop_tokens=[[t] for t in tok.eos_token_ids],
            sampler=make_sampler(**SAMPLER),prefill_step_size=512,prefill_batch_size=1,
            completion_batch_size=len(inputs))
    try:
        ids=gen.insert(inputs,[cap]*len(inputs),logits_processors=[[limit] for limit in limits])
        results={uid:[] for uid in ids}
        while batch:=gen.next_generated():
            for row in batch:
                if row.finish_reason!='stop':
                    results[row.uid].append(row.token)
    finally:
        gen.close()
    seq=[results[i] for i in ids]
    for limit,ts in zip(limits,seq,strict=True):
        require(not limit.limited or ts.index(marker)==BUDGET,'wrong budget boundary')
    return SimpleNamespace(texts=[tok.decode(ts) for ts in seq],token_ids=seq)


def run(base,pilot,direct=False,limited=False):
    import mlx.core as mx
    from mlx_lm import load,batch_generate
    from mlx_lm.sample_utils import make_sampler
    from v4_local_smoke import check_model
    if pilot:
        source=(HERE.parent/'blind/briefs.jsonl').read_bytes()
        tasks=[r for r in map(json.loads,source.splitlines()) if r['id'] in CALIBRATION]
        require(len(tasks)==8,'missing pilot cases')
        out=base/('direct' if direct else 'limited' if limited else 'calibration')
        batches=[tasks]
        cap=8192
    else:
        from lock import verify,selection
        tasks,batches,cap=verify(base)
        choice=selection(base)['choice']
        direct=choice=='direct'
        limited=choice=='limited'
        out=base/'unseen'
    out.mkdir(exist_ok=True)
    require(not (out/'run.json').exists() and not (out/'answers.jsonl').exists(),'panel already attempted')
    versions=dict(row.split('==') for row in (ROOT/'toolchains/v4/macos-py313.lock').read_text().splitlines())
    require(all(pkg.version(name)==version for name,version in versions.items()),'dependency drift')
    pin=check_model(base/'model')
    mx.set_memory_limit(49*1024**3)
    mx.set_cache_limit(1024**3)
    model,tok=load(str(base/'model'))
    meta=dict(repo=pin['repo'],revision=pin['snapshot'],attempts=1,thinking=not direct,reasoning_cap=BUDGET if limited else None,seed=SEED,sampler=SAMPLER,
        tasks=digest(tasks),pilot=pilot,device=mx.device_info()['device_name'],cap=cap,
        batches=[[r['id'] for r in batch] for batch in batches],versions=versions,runner=sha(Path(__file__).read_bytes()))
    with (out/'run.json').open('x') as f:print(json.dumps(meta,indent=2),file=f)
    for i,batch in enumerate(batches):
        inputs=[encode(tok,t,not direct) for t in batch]
        print('started',i,len(batch),flush=True)
        start=time.monotonic()
        mx.random.seed(SEED+i)
        res=bounded(model,tok,inputs,cap) if limited else batch_generate(model,tok,inputs,max_tokens=cap,return_token_ids=True,
            sampler=make_sampler(**SAMPLER),prefill_step_size=512,prefill_batch_size=1,completion_batch_size=len(batch))
        with (out/'answers.jsonl').open('a') as f:
            for task,ids,tokens,decoded in zip(batch,inputs,res.token_ids,res.texts,strict=True):
                text=decoded if direct else final_text(decoded)
                row=dict(id=task['id'],task=digest(task),batch=i,prompt=digest(ids),input_tokens=len(ids),
                         tokens=len(tokens),sequence=digest(tokens),text=text,response=sha(text.encode()))
                print(json.dumps(row,ensure_ascii=False),file=f)
                print(task['id'],len(tokens),len(text),flush=True)
        print('elapsed',round(time.monotonic()-start,2),flush=True)
        mx.clear_cache()

if __name__=='__main__':
    run(Path(sys.argv[1]),'--calibrate' in sys.argv,'--direct' in sys.argv,'--limited' in sys.argv)
