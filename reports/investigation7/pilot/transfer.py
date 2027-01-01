from reference import *
import grade as scoring
TEST=HERE/'transfer'
def sealed():
    p=plan()
    require(p==read(HERE/'reference_plan.json'),'frozen reference config')
    u=read(HERE/'transfer.json')
    require(len(u)==len({r[0] for r in u})==8 and all(sum(r[1]==t for r in u)==2 for t in CHOICE),'task balance')
    text=(NEW/'sft_train.jsonl').read_text()+(NEW/'dpo_v4_train.jsonl').read_text()+(HERE/'briefs.json').read_text()
    require(all(r[-1] not in text and r[2] not in text for r in u),'verbatim overlap')
    return dict(model=p['model'],reference=digest(p),adapter=filehash(HERE/'pilot.safetensors'),briefs=filehash(HERE/'transfer.json'),driver=filehash(Path(__file__)),criterion='unchanged paired browser pass counts, one attempt each')
def decode(mode):
    import mlx.core as mx
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    spec=sealed()
    assert mode in ('examples','combined','seal')
    if mode=='seal':return put(HERE/'transfer_plan.json',spec)
    require(read(HERE/'transfer_plan.json')==spec,'plan drift')
    folder=TEST/mode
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
    items=read(HERE/'transfer.json')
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

def check(which):
    spec=sealed()
    require(read(HERE/'transfer_plan.json')==spec,'seal drift')
    scoring.HERE=TEST
    modes=['examples','combined']
    briefs=read(HERE/'transfer.json')
    if which.isdigit():
        todo=[(m,r) for r in briefs for m in modes][int(which)::3]
        end=time.monotonic()+900
        while todo:
            for m,r in todo.copy():
                if (TEST/m/(r[0]+'.answer.json')).exists():
                    scoring.grade(m,r,True)
                    todo.remove((m,r))
            require(time.monotonic()<end,'timeout')
            if todo:time.sleep(1)
        return
    result={}
    for m in modes:
        done=read(TEST/m/'done.json')
        require(done['plan']==digest(spec) and done['adapter']==(spec['adapter'] if m=='combined' else None),'sample binding')
        result[m]={r[0]:scoring.grade(m,r,False) for r in briefs}
    require(all(a['prompt']==result['combined'][k]['prompt'] for k,a in result['examples'].items()),'match')
    scores={m:dict(passed=sum(v['passed'] for v in d.values()),runs=sum(v['runs'] for v in d.values()),frames=sum(v['frames'] for v in d.values()),tokens=sum(v['tokens'] for v in d.values())) for m,d in result.items()}
    print(scores)
    record=dict(results=result,scores=scores,seal=digest(spec))
    if which=='record':put(HERE/'transfer_result.json',record)
    require(read(HERE/'transfer_result.json')==record,'score drift')
if __name__=='__main__':
    k=sys.argv[1]
    if k in ('seal','examples','combined'):decode(k)
    else:check(k)
