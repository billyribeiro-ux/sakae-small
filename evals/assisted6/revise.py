"""Replay public drafts with one diagnostic-guided revision. Never reads grades or oracles."""
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT/'evals/round6'), str(ROOT/'runtime/v4_local')]
from base6 import read, rows, filehash, digest, put, sha, require
from feedback import revision_messages
from experiment import model_details

RAW = ROOT/'exports/.v4round6'
OUT = ROOT/'reports/assisted6'
BRIEFS = ROOT/'evals/round6/briefs.jsonl'
SEED = 20270105
CAP = 4608
PARAMS = dict(temp=0.3, top_p=0.95, top_k=20)
SYSTEM = """You are a careful software engineer revising your own solution before delivery.
Prefer the smallest complete implementation that meets the public contract. Rebuild from scratch if simpler. Treat the previous draft as fallible. No extra files or commentary.
In a review, reject only with a concrete in-domain failing example. Check every stated precondition and strict output schema. For a failing change give a minimal executable regression that distinguishes it from the corrected code.
For Rust emit only lib.rs contents inside the requested fence. No Cargo metadata, feature gates, nightly, warning suppressions or unused imports. Check public types, ownership and errors against actual crate APIs. Prefer the standard library.
For standalone HTML, use no external assets, script src, stylesheets or import maps. When needed, the host supplies window.gsap and resolves import * as THREE from 'three' inside a module script. No plugins. Use addEventListener and real buttons. Keep output labels exact and visible only in the correct state.
In Svelte 5 use one instance script, $state, onclick and native HTML. Avoid legacy directives, unnecessary ARIA, access keys and unused CSS. Clean up work on unmount. For modals use native dialog.showModal(), aria-labelledby, focus transfer, Escape, focus return and re-opening.
For motion use a single reversible playhead. Change visible status text immediately based on intended state even mid-animation. Support reduced motion with immediate final geometry and no tween. Keep artwork in view, handle resizing, ensure readable contrast, and stop rendering at rest."""


def inputs():
    for t in rows(BRIEFS):
        key = t['id']
        a = read(RAW/'fresh'/(key+'.answer.json'))
        require(a['task']==digest(t) and a['response']==sha(a['text'].encode()),key)
        hint = RAW/'diagnostics/round6'/(key+'.json')
        issues = read(hint)['issues'] if hint.exists() else []
        if not hint.exists():
            require('tools' in t, 'missing diagnostics')
        messages = revision_messages(t['prompt'],a['text'],SYSTEM,issues) if issues else []
        yield key, dict(task=digest(t), draft=digest(a), issues=issues, messages=messages)


def plan():
    return dict(experiment='known tasks, post-hoc checks, one independent revision per alert',
                first_pass=False, training=False, seed=SEED, cap=CAP, params=PARAMS, thinking=False,
                penalty=1.0, code=filehash(Path(__file__)), source=filehash(BRIEFS),
                weights=read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],
                inputs=dict(inputs()))


def run():
    from memory5 import bounded
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    import mlx.core as mx
    record=plan()
    put(OUT/'plan.json',record)
    model,tok,pins=model_details(RAW/'model')
    require(pins['snapshot']==record['weights'],'weights')
    bounded()
    items=[(k,v) for k,v in record['inputs'].items() if v['issues']]
    print('Flagged',len(items),'of',len(record['inputs']),flush=True)
    start=time.monotonic()
    for i in range(0,len(items),13):
        batch=items[i:i+13]
        prompts=[]
        for key,item in batch:
            s=tok.apply_chat_template(item['messages'],tokenize=False,add_generation_prompt=True,enable_thinking=False)
            require(s.endswith('<think>\n\n</think>\n\n'),'template')
            prompts.append(tok.encode(s,add_special_tokens=False))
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
    run()
