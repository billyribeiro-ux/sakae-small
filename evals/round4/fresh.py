"""Sealed holdout. Emit each record once with the unaltered final response."""
from experiment import *
import v4_reasoning as native
sys.path.insert(0,str(PREVIOUS))
import decode as prior


def plan(tasks,mode):
    # Keep one continuous batch for reasoning profiles to limit repeated weight reads.
    return [tasks] if mode in ('prior','native') else schedule(tasks)


def encode(tok,t,mode):
    require(set(t)=={'id','track','prompt'}|({'tools'} if t['track']=='agent' else set()),'unexpected input')
    if mode=='prior':return prior.encode(tok,t,True)
    if mode=='native':return native.prompt(tok,t)
    return engine.prompt(tok,t)


def settings(mode):
    if mode=='prior':return dict(sampling=prior.SAMPLER,thinking=True,reasoning_cap=prior.BUDGET,limit=12288)
    if mode=='native':return dict(sampling=asdict(native.SETTINGS),thinking=True,reasoning_cap=None,limit=native.LIMIT)
    return dict(sampling=asdict(engine.PRESETS[mode]),thinking=False,reasoning_cap=None,limit=LIMIT)


def limited(model,tok,inputs,seed):
    """Mirror Round 3's capped native marker while streaming completed sequences."""
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    import mlx.core as mx
    marker,=tok.encode('</think>',add_special_tokens=False)
    limits=[prior.Limit(marker) for _ in inputs]
    mx.random.seed(seed)
    batch=BatchGenerator(model,stop_tokens=[[x] for x in tok.eos_token_ids],
                         sampler=make_sampler(**prior.SAMPLER),prefill_batch_size=1,
                         prefill_step_size=512,completion_batch_size=len(inputs))
    try:
        uids=batch.insert([x.copy() for x in inputs],[12288]*len(inputs),
                          logits_processors=[[limit] for limit in limits])
        results={u:[] for u in uids}
        while chunk:=batch.next_generated():
            for event in chunk:
                ids=results[event.uid]
                if event.finish_reason!='stop':ids.append(event.token)
                if event.finish_reason is not None:
                    j=uids.index(event.uid)
                    require(not limits[j].limited or ids.index(marker)==prior.BUDGET,'reasoning boundary')
                    yield j,results.pop(event.uid),event.finish_reason
        require(not results,'incomplete generation')
    finally:batch.close()


def run(base):
    from protocol import verify,LOCK
    import mlx.core as mx
    mode=verify(base)['choice']
    folder=base/'fresh'
    folder.mkdir()
    tasks=rows(HERE/'briefs.jsonl')
    model,tok,pin=model_details(base/'model')
    schedule=plan(tasks,mode)
    params=settings(mode)
    put(folder/'run.json',dict(model=pin['repo'],revision=pin['snapshot'],device=mx.device_info()['device_name'],
        profile=mode,seed=SEED,lock=sha(LOCK.read_bytes()),tasks=digest(tasks),attempts=1,
        system_context=False,feedback=False,batches=[[t['id'] for t in b] for b in schedule],**params))
    for i,batch in enumerate(schedule):
        inputs=[encode(tok,t,mode) for t in batch]
        if mode=='prior':results=limited(model,tok,inputs,SEED+i)
        elif mode=='native':results=native.generate(model,tok,inputs,SEED+i)
        else:results=engine.generate(model,tok,inputs,[mode]*len(batch),LIMIT,SEED+i)
        print('starting',mode,i,len(inputs),flush=True)
        start=time.monotonic()
        for j,ids,reason in results:
            t=batch[j]
            text=tok.decode(ids)
            if params['thinking']:text=native.answer(text)
            k=t['id']
            record=dict(id=k,task=digest(t),batch=i,prompt=digest(inputs[j]),input_tokens=len(inputs[j]),
                        tokens=len(ids),sequence=digest(ids),response=sha(text.encode()),text=text,finish=reason)
            put(folder/(k+'.part'),record)
            (folder/(k+'.part')).rename(folder/(k+'.answer.json'))
            print('answer',k,len(ids),reason,bool(text.strip()),flush=True)
        print('elapsed',round(time.monotonic()-start,1),flush=True)
    put(folder/'done.json',dict(tasks=digest(tasks),completed=len(tasks)))


if __name__=='__main__':run(Path(sys.argv[1]))

