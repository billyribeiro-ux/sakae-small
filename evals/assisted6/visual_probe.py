"""Evaluate the same offline UI guide on both historical panels. No answer selection."""
import sys,time
from pathlib import Path
from examples import ROOT, RAW, read, rows, filehash, digest, sha, require, put, model_details, encode, CAP, PARAMS
from runtime.v4_candidate import guide

OUT=ROOT/'reports/visual-probe'
SEED=20270108


def panels():
    for n in [6,5]:
        tasks=rows(ROOT/f'evals/round{n}/briefs.jsonl')
        ui=[t for t in tasks if t['track'] in {'3d','svelte','motion','layout'}]
        require(len(ui)==16 and len({t['id'] for t in ui})==16,'coverage')
        yield n,ui


def plan():
    requests={}
    for n,ts in panels():
        for t in ts:
            prompt=t['prompt']
            require(('svelte fence' in prompt.lower())!=('html fence' in prompt.lower()),'ambiguous contract')
            messages=guide.guide(prompt,component='svelte fence' in prompt.lower())
            requests[str(n)+'/'+t['id']]=dict(task=digest(t),tools=None,messages=messages)
    return dict(kind='known visual tasks, guided, one answer each, no examples or feedback',
                training=False,first_pass=False,guide=filehash(ROOT/'runtime/v4_candidate/guide.py'),
                shared=filehash(ROOT/'runtime/stack_context.py'),code=filehash(Path(__file__)),
                weights=read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],seed=SEED,
                params=PARAMS,cap=CAP,thinking=False,requests=requests)


def run():
    from memory5 import bounded
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    import mlx.core as mx
    record=plan()
    OUT.mkdir(exist_ok=False)
    put(OUT/'plan.json',record)
    model,tok,pins=model_details(RAW/'model')
    require(pins['snapshot']==record['weights'],'weights')
    bounded()
    for n,ts in panels():
        folder=OUT/str(n)
        folder.mkdir()
        start=time.monotonic()
        items=[record['requests'][str(n)+'/'+t['id']] for t in ts]
        prompts=[encode(tok,v) for v in items]
        print('Panel',n,len(prompts),'longest prefill',max(map(len,prompts)),flush=True)
        mx.random.seed(SEED+n)
        g=BatchGenerator(model,sampler=make_sampler(**PARAMS),stop_tokens=[[x] for x in tok.eos_token_ids],
                         prefill_step_size=512,prefill_batch_size=1,completion_batch_size=len(ts))
        try:
            ids=g.insert([q.copy() for q in prompts],[CAP]*len(ts))
            buf={uid:[] for uid in ids}
            while events:=g.next_generated():
                for event in events:
                    tokens=buf[event.uid]
                    if event.finish_reason!='stop':tokens.append(event.token)
                    if event.finish_reason is None:continue
                    j=ids.index(event.uid)
                    k=ts[j]['id']
                    text=tok.decode(tokens)
                    entry=dict(id=k,request=digest(items[j]),prompt=digest(prompts[j]),input_tokens=len(prompts[j]),
                               response=sha(text.encode()),tokens=len(tokens),sequence=digest(tokens),
                               finish=event.finish_reason,text=text)
                    temp=folder/(k+'.part')
                    put(temp,entry)
                    temp.rename(folder/(k+'.answer.json'))
                    print(k,len(tokens),event.finish_reason,flush=True)
                    del buf[event.uid]
            require(not buf,'lost draft')
        finally:
            g.close()
            mx.clear_cache()
        put(folder/'done.json',dict(count=len(items),plan=digest(record),seconds=time.monotonic()-start,
                                    peak=mx.get_peak_memory(),device=mx.device_info()['device_name']))


if __name__=='__main__':
    if sys.argv[1:]==['--run']:run()
    else:print(len(plan()['requests']))
