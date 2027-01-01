"""Single-pass inference with Qwen3.5 precise coding defaults, without any system prompts or examples."""
from shared import *
from experiment import model_details
from v4_reasoning import prompt,answer
import time

PARAMS=dict(temp=.6,top_p=.95,top_k=20,min_p=0.)
CAP=24576
SEED=20270103


def inputs(tok,t):
    require(set(t)=={'prompt','track','id'}|({'tools'} if t['track']=='agent' else set()),'extra fields')
    request={k:t[k] for k in ('prompt','tools') if k in t}
    return prompt(tok,request)


def settings(name):
    tasks=panel(name)
    return dict(profile='precise_coding',revision=read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],
        panel=name,public=digest(tasks),count=len(tasks),seed=SEED,params=PARAMS,presence_penalty=0.0,
        cap=CAP,attempts=1,system=False,examples=False,feedback=False,thinking=True,
        source=filehash(HERE/'generate.py'),template=filehash(PREV/'v4_reasoning.py'),
        lock=filehash(HERE/'lock.json') if name=='fresh' else None)


def run(base,name):
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    import mlx.core as mx
    if name=='fresh':
        from seal5 import verify
        verify(base)
    tasks=panel(name)
    out=base/name
    out.mkdir()
    model,tok,pin=model_details(base/'model')
    mx.set_memory_limit(62*1024**3)
    config=settings(name)
    require(config['revision']==pin['snapshot'] and len(tasks)==(38 if name=='fresh' else 26),'run')
    put(out/'run.json',dict(config=config,device=mx.device_info()['device_name']))
    ids=[inputs(tok,t) for t in tasks]
    mx.random.seed(SEED)
    batch=BatchGenerator(model,sampler=make_sampler(**PARAMS),stop_tokens=[[x] for x in tok.eos_token_ids],
        prefill_step_size=512,prefill_batch_size=1,completion_batch_size=len(tasks))
    print('start',name,len(tasks),flush=True)
    start=time.monotonic()
    try:
        uids=batch.insert([x.copy() for x in ids],[CAP]*len(ids))
        pending={uid:[] for uid in uids}
        while chunk:=batch.next_generated():
            for event in chunk:
                buf=pending[event.uid]
                if event.finish_reason!='stop':buf.append(event.token)
                if event.finish_reason is None:continue
                j=uids.index(event.uid)
                t=tasks[j]
                k=t['id']
                text=answer(tok.decode(buf))
                record=dict(id=k,task=digest(t),prompt=digest(ids[j]),input_tokens=len(ids[j]),tokens=len(buf),
                            sequence=digest(buf),response=sha(text.encode()),text=text,finish=event.finish_reason)
                put(out/(k+'.part'),record)
                (out/(k+'.part')).rename(out/(k+'.answer.json'))
                print(k,len(buf),event.finish_reason,bool(text.strip()),flush=True)
                del pending[event.uid]
        require(not pending,'missing completions')
    finally:
        batch.close()
        mx.clear_cache()
    elapsed=time.monotonic()-start
    put(out/'done.json',dict(count=len(tasks),elapsed=elapsed))
    print('elapsed',elapsed)


if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2])

