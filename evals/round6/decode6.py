"""Single-pass inference with Qwen3.5 coding sampler and a mild repetition penalty, without any system prompts or examples."""
from base6 import *

from v4_reasoning import prompt
import time

PARAMS=dict(temp=.6,top_p=.95,top_k=20,min_p=0.)
CAP=24576
SEED=20270104
REPEAT=dict(repetition_penalty=1.04,repetition_context_size=256)


def inputs(tok,t):
    require(set(t)=={'prompt','track','id'}|({'tools'} if t['track']=='agent' else set()),'extra fields')
    request={k:t[k] for k in ('prompt','tools') if k in t}
    return prompt(tok,request)


def settings(name):
    tasks=panel(name)
    return dict(profile='cuda_bf16',sampler=filehash(HERE/'gpu6.py'),revision=read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],
        panel=name,public=digest(tasks),count=len(tasks),seed=SEED,params=PARAMS,presence_penalty=0.0,repeat=REPEAT,
        cap=CAP,attempts=1,system=False,examples=False,feedback=False,thinking=True,
        source=filehash(HERE/'decode6.py'),template=filehash(PREV.parent/'round4/v4_reasoning.py'),
        lock=filehash(HERE/'lock.json') if name=='fresh' else None)


def packets(base):
    from mlx_lm.tokenizer_utils import load
    from stream6 import pins
    pins(base/'model')
    tok=load(base/'model')
    results=[]
    for name in ('fresh','retry'):
        cfg=settings(name)
        ids=[inputs(tok,t) for t in panel(name)]
        require(len(ids)==(38 if name=='fresh' else 23),'input count')
        require(len(set(map(digest,ids)))==len(ids),'duplicate request')
        results.append(dict(inputs=ids,settings=cfg,digest=digest(ids)))
    return results


if __name__=='__main__':
    base=Path(sys.argv[1])
    p=packets(base)
    save(base/'requests.json',p)
    save(REPORT/'prompts.json',{item['settings']['panel']:dict(packet=digest(item),
        hashes=[digest(q) for q in item['inputs']]) for item in p})
    print('Verified public token batches',[(len(item['inputs']),max(map(len,item['inputs']))) for item in p])
