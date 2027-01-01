"""Single-example inference on known public tasks, exclusively from the locked V4 SFT set."""
import re
import sys
import time
from collections import Counter
from math import log
from pathlib import Path
from revise import RAW, BRIEFS, ROOT, read, rows, put, digest, filehash, sha, require, model_details
from base6 import DATA

OUT=ROOT/'reports/examples6'
TRAIN=DATA/'sft_train.jsonl'
SEED=20270106
CAP=4608
BATCH=13
PARAMS=dict(temp=.3,top_p=.95,top_k=20)
INSTRUCTIONS="""You are Sakae, a software engineer. The previous exchange demonstrates a related solution from the project. Solve only the last request. Follow its exact output contract, even when it differs from the example. Adapt the technique to the new requirements. Use no unrelated example names, text, files, or extra explanation. Check boundaries, compilation, and exact behavior before answering."""
TAGS={'rust_build':{'rust_2024','rust_service_metrics','rust_path_geometry','axum_rust','axum_http'},
      'rust_repair':{'rust_2024','rust2024_deep'},'wasm32':{'wasm32','wasm32_canon','wasm_rust'},
      'ts_repair':{'ts_repair','ts_sk35','ts_sk35_v19'},'shipping':{'ship_auditor'},
      'review':{'ship_auditor'},'3d':{'3d'},'motion':{'motion'},'layout':{'layout'},'svelte':{'svelte5'}}


def pairs(row):
    msgs=[m for m in row['messages'] if m['role']!='system']
    if row['mode']!='instruct' or len(msgs)<2 or [m['role'] for m in msgs[:2]]!=['user','assistant']:
        return
    a,b=msgs[:2]
    if not isinstance(a.get('content'),str) or len(a['content'])>2400:
        return
    if row.get('tools'):
        calls=b.get('tool_calls',[])
        if len(calls)==1 and not b.get('content') and calls[0]['function']['name'] in ('edit','read_file'):
            yield 'agent',[a,b]
        return
    s=b.get('content')
    if len(msgs)!=2 or not isinstance(s,str) or not s or len(s)>7200 or '<think>' in s:
        return
    for track,tags in TAGS.items():
        if row.get('pillar') not in tags:continue
        if track=='review' and not ('regression_test_patch' in s and 'TypeScript' in a['content']):continue
        if track=='shipping' and '"replacement"' not in s:continue
        if track=='svelte' and '```svelte' not in s:continue
        if track=='ts_repair' and '```ts' not in s:continue
        if (track.startswith('rust') or track=='wasm32') and '```rust' not in s:continue
        yield track,[a,b]


def words(prompt):
    return set(re.findall(r'[a-z_]{3,}',prompt.lower()))


def plan():
    # Retrieval uses only the public track and request, never graders or prior responses.
    corpus=rows(TRAIN)
    pool=[(track,r['id'],digest(r),m,words(m[0]['content'])) for r in corpus for track,m in pairs(r)]
    freq=Counter(w for *_,tokens in pool for w in tokens)
    inputs={}
    for t in rows(BRIEFS):
        query=words(t['prompt'])
        def score(entry):
            common=query & entry[-1]
            return (sum(log((len(pool)+1)/(1+freq[w])) for w in sorted(common))/(len(entry[-1])+10)**.5,entry[1])
        _,name,h,m,_=max((p for p in pool if p[0]==t['track']),key=score)
        require(t['prompt']!=m[0]['content'],'exact duplicate')
        messages=[dict(role='system',content=INSTRUCTIONS),*m,dict(role='user',content=t['prompt'])]
        inputs[t['id']]=dict(task=digest(t),example=name,row=h,messages=messages,tools=t.get('tools'))
    return dict(kind='one project example per known brief',first_pass=False,training=False,feedback=False,
                code=filehash(Path(__file__)),source=filehash(TRAIN),public=filehash(BRIEFS),seed=SEED,
                batch=BATCH,params=PARAMS,cap=CAP,thinking=False,penalty=1.,
                weights=read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],inputs=inputs)


def encode(tok,item):
    s=tok.apply_chat_template(item['messages'],tools=item['tools'],tokenize=False,add_generation_prompt=True,enable_thinking=False)
    require(s.endswith('<think>\n\n</think>\n\n'),'template')
    return tok.encode(s,add_special_tokens=False)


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
    items=list(record['inputs'].items())
    start=time.monotonic()
    for i in range(0,len(items),BATCH):
        batch=items[i:i+BATCH]
        prompts=[encode(tok,v) for _,v in batch]
        print('Batch',i,len(prompts),'longest prefill',max(map(len,prompts)),flush=True)
        mx.random.seed(SEED+i)
        g=BatchGenerator(model,sampler=make_sampler(**PARAMS),stop_tokens=[[x] for x in tok.eos_token_ids],
                         prefill_step_size=512,prefill_batch_size=1,completion_batch_size=len(batch))
        try:
            ids=g.insert([q.copy() for q in prompts],[CAP]*len(batch))
            buf={uid:[] for uid in ids}
            while events:=g.next_generated():
                for event in events:
                    tokens=buf[event.uid]
                    if event.finish_reason!='stop':tokens.append(event.token)
                    if event.finish_reason is None:continue
                    j=ids.index(event.uid)
                    k,v=batch[j]
                    text=tok.decode(tokens)
                    entry=dict(id=k,request=digest(v),prompt=digest(prompts[j]),input_tokens=len(prompts[j]),
                               response=sha(text.encode()),tokens=len(tokens),sequence=digest(tokens),
                               finish=event.finish_reason,text=text)
                    temp=OUT/(k+'.part')
                    put(temp,entry)
                    temp.rename(OUT/(k+'.answer.json'))
                    print(k,len(tokens),event.finish_reason,flush=True)
                    del buf[event.uid]
            require(not buf,'lost draft')
        finally:
            g.close()
            mx.clear_cache()
    put(OUT/'done.json',dict(count=len(items),plan=digest(record),seconds=time.monotonic()-start,
                             peak=mx.get_peak_memory(),device=mx.device_info()['device_name']))


if __name__=='__main__':
    if sys.argv[1:]==['--run']:run()
    else:print({k:v['example'] for k,v in plan()['inputs'].items()})
