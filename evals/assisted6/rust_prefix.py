"""Paired opening-fence ablation with the project's public training-bank guidance."""
import sys
import time
from pathlib import Path
from revise import ROOT,RAW,read,rows,digest,put,require,model_details,filehash,sha
from base6 import DATA,BANK
import rlvr_grpo_v3 as rl
import v4_smoke_relay as wire
from v4_rust_fixture import bug_task
from v4_rust_repair import UPLOAD

OUT=ROOT/'reports/rust-prefix'
SEED=20270109
CAP=2048
OPEN=chr(96)*3+'rust\n'
ARMS={'existing':'','prefill':OPEN}
TASKS={'build':.55,'bug_fix':.4}


def cases():
    base,=[t for t in rows(DATA/BANK) if t['id']==UPLOAD]
    return {'build':base,'bug_fix':bug_task(base)}


def plan():
    return dict(seed=SEED,arms=ARMS,tasks=TASKS,cap=CAP,group=8,top_k=20,top_p=.95,
                training=False,training_bank=True,first_pass=False,retries=0,
                worker=read(ROOT/'reports/v4_rust_coverage.json')['image'],
                weights=read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],
                code=filehash(Path(__file__)),bank=filehash(DATA/BANK),
                guidance=filehash(ROOT/'pipeline/v4_rust_guidance.py'),
                cases={k:digest(t) for k,t in cases().items()})


def prompts(tok,task,prefix):
    ids=rl.rollout_prompt(tok,task,CAP)
    require(not rl.rollout_thinking(task,CAP),'expected direct response')
    extra=tok.encode(prefix,add_special_tokens=False) if prefix else []
    require(tok.decode(extra)==prefix,'opening fence changed')
    return ids+extra,CAP-len(extra)


def generate():
    import mlx.core as mx
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    from memory5 import bounded
    spec=plan()
    OUT.mkdir(exist_ok=False)
    put(OUT/'plan.json',spec)
    model,tok,pins=model_details(RAW/'model')
    require(pins['snapshot']==spec['weights'],'revision')
    bounded()
    start=time.monotonic()
    for i,(key,task) in enumerate(cases().items()):
        for arm,prefix in ARMS.items():
            prompt,limit=prompts(tok,task,prefix)
            mx.random.seed(SEED+i)
            print(key,arm,len(prompt),limit,flush=True)
            g=BatchGenerator(model,sampler=make_sampler(temp=TASKS[key],top_p=.95,top_k=20),
                         stop_tokens=[[x] for x in tok.eos_token_ids],prefill_step_size=512,
                         prefill_batch_size=8,completion_batch_size=8)
            try:
                indexes=g.insert([prompt.copy() for _ in range(8)],[limit]*8)
                buf={k:[] for k in indexes}
                while events:=g.next_generated():
                    for e in events:
                        seq=buf[e.uid]
                        if e.finish_reason!='stop':seq.append(e.token)
                        if e.finish_reason is None:continue
                        j=indexes.index(e.uid)
                        text=prefix+tok.decode(seq)
                        item=dict(key=key,arm=arm,index=j,prompt=digest(prompt),tokens=len(seq),
                                  finish=e.finish_reason,sequence=seq,text=text,answer=sha(text.encode()))
                        p=OUT/f'{key}-{arm}-{j}.answer.json'
                        tmp=p.with_suffix('.part')
                        put(tmp,item)
                        tmp.rename(p)
                        del buf[e.uid]
                require(not buf,'partial batch')
            finally:
                g.close()
                mx.clear_cache()
    put(OUT/'done.json',dict(seconds=time.monotonic()-start,spec=digest(spec),device=mx.device_info()['device_name']))


def measure(live):
    from collections import Counter
    spec=plan()
    require(spec==read(OUT/'plan.json'),'protocol drift')
    if live:
        from mlx_lm.tokenizer_utils import load
        tok=load(RAW/'model')
    deadline=time.monotonic()+1800
    result={}
    for key,task in cases().items():
        result[key]={}
        for arm,prefix in ARMS.items():
            items=[]
            for i in range(8):
                src=OUT/f'{key}-{arm}-{i}.answer.json'
                while live and not src.exists() and time.monotonic()<deadline:time.sleep(1)
                a=read(src)
                require(a['index']==i and a['key']==key and a['arm']==arm and a['text'].startswith(prefix)
                        and a['tokens']==len(a['sequence']) and a['answer']==sha(a['text'].encode()),'response')
                dst=OUT/f'{key}-{arm}-{i}.grade.json'
                if live:
                    prompt,cap=prompts(tok,task,prefix)
                    require(a['text']==prefix+tok.decode(a['sequence']) and a['prompt']==digest(prompt)
                            and 0<a['tokens']<=cap,'generation')
                data=wire.payload(task,a['text'])
                if live and not dst.exists():put(dst,wire.evaluate(spec['worker'],data))
                grade=read(dst)
                wire.valid_reply(grade)
                require(grade['id']==wire.digest(data),'wrong grade')
                items.append(dict(answer=digest(a),grade=digest(grade),passed=grade['passed'],reason=grade['reason'],
                                  text=a['answer'],tokens=a['tokens'],finish=a['finish']))
                print(key,arm,i,grade['passed'],grade['reason'][:94],flush=True)
            result[key][arm]=dict(passed=sum(a['passed'] for a in items),total=len(items),
                distinct_texts=len({a['text'] for a in items}),reasons=dict(Counter(a['reason'] for a in items)),items=items)
    require(read(OUT/'done.json')['spec']==digest(spec),'completion')
    doc=dict(protocol=digest(spec),known_training_problem=True,training=False,first_pass=False,results=result)
    dst=OUT/'scores.json'
    if live and not dst.exists():put(dst,doc)
    require(doc==read(dst),'score drift')
    print({k:{a:v['passed'] for a,v in r.items()} for k,r in result.items()})


if __name__=='__main__':
    if sys.argv[1:]==['--run']:generate()
    elif sys.argv[1:]==['--grade']:measure(True)
    elif not sys.argv[1:]:measure(False)
    else:raise SystemExit('unknown option')
