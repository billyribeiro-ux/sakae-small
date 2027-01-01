from sample import *
from sample import plan as plain_plan
CHOICE={'3d':'abacus','motion':'lift','layout':'kiln','svelte':'press'}
RULE='Use the example as a guide to compact, complete, accessible code. Implement the new brief independently. Use its exact case for headings, button names and text. Use native controls with strong contrast, and output for live values. Keep the entire response under 2500 tokens.'
def examples():
    return {r['pillar']:r for r in rows(NEW/'sft_train.jsonl') if r['id']=='craft7_'+CHOICE.get(r.get('pillar'),'-')}
def plan():
    d=examples()
    require(set(d)==set(CHOICE) and all(r['id'] in plain_plan()['training_ids'] for r in d.values()),'references')
    return dict(**plain_plan(),examples=CHOICE,reference_hash=digest(d),instruction=RULE,driver=filehash(Path(__file__)),grader=filehash(HERE/'grade.py'),web=filehash(ROOT/'evals/round6/web.cjs'))
def messages(i):
    return [dict(role='system',content=RULE),*examples()[i[1]]['messages'],dict(role='user',content=i[-1])]
def decode(mode):
    import mlx.core as mx
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    spec=plan()
    assert mode in ('examples','combined','seal')
    if mode=='seal':return put(HERE/'reference_plan.json',spec)
    require(read(HERE/'reference_plan.json')==spec,'plan drift')
    folder=HERE/mode
    folder.mkdir(exist_ok=False)
    model,tok,pins=model_details(MODEL)
    require(pins['snapshot']==spec['model'],'revision')
    bounded()
    if mode=='combined':
        from fit import install
        install(model)
        weights=HERE/'pilot.safetensors'
        receipt=read(HERE/'fit.json')
        require(filehash(weights)==receipt['adapter'] and digest(plain_plan())==receipt['plan'],'weight binding')
        saved=mx.load(str(weights))
        from mlx.utils import tree_flatten
        expected=dict(tree_flatten(model.trainable_parameters()))
        require(set(saved)==set(expected) and all(saved[k].shape==expected[k].shape for k in saved),'adapter layout')
        model.load_weights(list(saved.items()),strict=False)
        model.eval()
        require(all(mx.array_equal(saved[k],v).item() for k,v in tree_flatten(model.trainable_parameters())),'adapter reload')
    items=read(HERE/'briefs.json')
    prompts=[tok.encode(tok.apply_chat_template(messages(i),tokenize=False,
                add_generation_prompt=True,enable_thinking=False),add_special_tokens=False) for i in items]
    mx.random.seed(SEED)
    g=BatchGenerator(model,sampler=make_sampler(temp=0.),stop_tokens=[[x] for x in tok.eos_token_ids],
           prefill_step_size=512,prefill_batch_size=len(items),completion_batch_size=len(items))
    start=time.monotonic()
    try:
        ids=g.insert([p.copy() for p in prompts],[CAP]*len(items))
        buf={i:[] for i in ids}
        while events:=g.next_generated():
            for e in events:
                a=buf[e.uid]
                if e.finish_reason!='stop':a.append(e.token)
                if e.finish_reason is None:continue
                i=ids.index(e.uid)
                text=tok.decode(a)
                key=items[i][0]
                d=dict(request=digest(prompts[i]),id=key,seq=a,tokens=len(a),finish=e.finish_reason,
                    text=text,hash=sha(text.encode()),mode=mode)
                put(folder/(key+'.part'),d)
                (folder/(key+'.part')).rename(folder/(key+'.answer.json'))
                print(mode,key,len(a),e.finish_reason,flush=True)
                del buf[e.uid]
        require(not buf,'partial batch')
    finally:g.close()
    put(folder/'done.json',dict(plan=digest(spec),device=mx.device_info()['device_name'],seconds=time.monotonic()-start,
                              peak_bytes=mx.get_peak_memory(),adapter=None if mode=='examples' else receipt['adapter']))
if __name__=='__main__':decode(sys.argv[1])
