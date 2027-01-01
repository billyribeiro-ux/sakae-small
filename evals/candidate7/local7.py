"""Preserve every existing draw. One additional generation only on a failed draw."""
from pathlib import Path
import sys,time
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'evals/assisted6'),str(ROOT/'evals/round6'),str(ROOT/'evals')]
from rust_prefix import RAW,read,put,digest,filehash,sha,require,model_details,wire,cases,rl
import retry7

OUT=ROOT/'reports/candidate7/repairs'
SOURCES=[ROOT/'reports/rust-prefix',*(ROOT/f'reports/rust-replication/{s}' for s in (20270111,20270112))]
SEED=20270115
LIMIT=2560


def originals():
    for j,src in enumerate(SOURCES):
        for kind in (['build','bug_fix'] if j==0 else ['bug_fix']):
            for arm in ('existing','prefill'):
                task=cases()[kind]
                for i in range(8):
                    key=f'{kind}-{arm}-{i}'
                    a=read(src/(key+'.answer.json'))
                    g=read(src/(key+'.grade.json'))
                    require(a['index']==i and a['arm']==arm and a['key']==kind and a['answer']==sha(a['text'].encode()),'source')
                    require(wire.digest(wire.payload(task,a['text']))==g['id'],'initial grade')
                    wire.valid_reply(g)
                    yield str(j)+'-'+key,task,a,g


def plan():
    inputs={}
    for key,t,a,g in originals():
        retry=retry7.public_failure(t,a['text'],g) if not g['passed'] else None
        inputs[key]=dict(original=digest(a),grade=digest(g),retry=retry)
    return dict(seed=SEED,cap=LIMIT,temperature=.35,top_k=20,top_p=.95,source=filehash(Path(__file__)),
                feedback=filehash(ROOT/'evals/candidate7/retry7.py'),training=False,known_tasks=True,
                image=read(ROOT/'reports/v4_rust_coverage.json')['image'],inputs=inputs)


def generate():
    import mlx.core as mx
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    from memory5 import bounded
    spec=plan()
    OUT.mkdir(exist_ok=False)
    put(OUT/'plan.json',spec)
    model,tok,pins=model_details(RAW/'model')
    require(pins['snapshot']==read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],'wrong weights')
    bounded()
    todo=[(k,v) for k,v in spec['inputs'].items() if v['retry']]
    prompts=[rl.rollout_prompt(tok,v['retry'],2048) for _,v in todo]
    print('Retries',len(todo),[k for k,_ in todo],flush=True)
    mx.random.seed(SEED)
    start=time.monotonic()
    g=BatchGenerator(model,sampler=make_sampler(temp=.35,top_p=.95,top_k=20),
             stop_tokens=[[x] for x in tok.eos_token_ids],prefill_step_size=512,
             prefill_batch_size=len(todo),completion_batch_size=len(todo))
    try:
        ids=g.insert([p.copy() for p in prompts],[LIMIT]*len(todo))
        buf={idx:[] for idx in ids}
        while events:=g.next_generated():
            for e in events:
                seq=buf[e.uid]
                if e.finish_reason!='stop':seq.append(e.token)
                if e.finish_reason is None:continue
                i=ids.index(e.uid)
                k,v=todo[i]
                answer=tok.decode(seq)
                put(OUT/(k+'.answer.json'),dict(key=k,request=digest(v),prompt=digest(prompts[i]),text=answer,
                     seq=seq,finish=e.finish_reason,tokens=len(seq),response=sha(answer.encode())))
                print(k,len(seq),e.finish_reason,flush=True)
                del buf[e.uid]
        require(not buf,'partial generation')
    finally:g.close()
    put(OUT/'done.json',dict(spec=digest(spec),device=mx.device_info()['device_name'],seconds=time.monotonic()-start))


def score(live):
    spec=plan()
    require(spec==read(OUT/'plan.json') and read(OUT/'done.json')['spec']==digest(spec),'drift')
    if live:
        from mlx_lm.tokenizer_utils import load
        tok=load(RAW/'model')
    groups={}
    for k,t,first,g in originals():
        name=k.rsplit('-',1)[0]
        row=groups.setdefault(name,dict(first=0,after=0,decisions=[]))
        row['first']+=g['passed']
        item=spec['inputs'][k]
        entry=dict(key=k,first=g['passed'])
        if item['retry']:
            a=read(OUT/(k+'.answer.json'))
            require(a['key']==k and a['request']==digest(item) and a['response']==sha(a['text'].encode())
                    and 0<a['tokens']==len(a['seq'])<=LIMIT,'reply')
            dst=OUT/(k+'.grade.json')
            data=wire.payload(t,a['text'])
            if live:
                require(tok.decode(a['seq'])==a['text'] and digest(rl.rollout_prompt(tok,item['retry'],2048))==a['prompt'],'decode')
                if not dst.exists():put(dst,wire.evaluate(spec['image'],data))
            g=read(dst)
            wire.valid_reply(g)
            require(g['id']==wire.digest(data),'binding')
            entry.update(answer=digest(a),grade=digest(g))
            print(k,g['passed'],g['reason'],flush=True)
        row['after']+=g['passed']
        row['decisions'].append(dict(entry,passed=g['passed']))
    require(len(groups)==8 and all(len(row['decisions'])==8 for row in groups.values()),'group coverage')
    for suffix in ['.answer.json','.grade.json']:
        require({p.name.removesuffix(suffix) for p in OUT.glob('*'+suffix)}==
                {k for k,v in spec['inputs'].items() if v['retry']},'extra outputs')
    if live:put(OUT/'scores.json',groups)
    require(read(OUT/'scores.json')==groups,'score drift')
    print({k:(v['first'],v['after']) for k,v in groups.items()})


if __name__=='__main__':
    if sys.argv[1:]==['--run']:generate()
    else:score(sys.argv[1:]==['--grade'])
