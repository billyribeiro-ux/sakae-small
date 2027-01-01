"""Matched agent test. The same runtime is available to all three checkpoints."""
from pilot import *
from skill8 import panel2,instructions,parse,direction,compile_page
from pilot import RUN as TRAIN,plan as training_plan
RUN=REPORT/'agent'
CAP=1320
def plan():
    return dict(model=training_plan()["model"],training=digest(training_plan()),fit=stamp(TRAIN/'fit.json'),seed=SEED,cap=CAP,arms=list(ARMS),
        panel=digest(panel2()),inputs=digest([instructions(t) for t in panel2()]),overlap=stamp(REPORT/'agent_overlap.json'),
        settings='greedy, nonthinking, single answer, no repair, identical project player',
        files={f:stamp(HERE/f) for f in ('transfer8.json','agent8.py','skill8.py','skill_grade.py','web.cjs','browser.py')})
def encode(tok,t):
    templ=tok.apply_chat_template(instructions(t),tokenize=False,add_generation_prompt=True,enable_thinking=False)
    return tok.encode(templ,add_special_tokens=False)
def decode(mode):
    import mlx.core as mx
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    from mlx.utils import tree_flatten
    spec=plan()
    need(mode in ARMS and read(RUN/'plan.json')==spec,'plan drift')
    folder=RUN/mode
    folder.mkdir(exist_ok=False)
    model,tok,pins=model_details(MODEL)
    need(pins['snapshot']==spec['model'],'revision')
    bounded()
    adapter=None
    if mode!='base':
        from tune import install
        install(model)
        src=OLD if mode=='prior' else TRAIN
        receipt=read(src/'fit.json')
        f=src/'pilot.safetensors'
        adapter=stamp(f)
        need(receipt['adapter']==adapter and receipt['plan']==digest(read(src/'plan.json')),'adapter')
        saved=mx.load(str(f))
        need(set(saved)==set(dict(tree_flatten(model.trainable_parameters()))),'layout')
        model.load_weights(list(saved.items()),strict=False)
        model.eval()
        need(all(mx.array_equal(saved[k],v).item() for k,v in tree_flatten(model.trainable_parameters())),'reload')
    items=panel2()
    prompts=[encode(tok,t) for t in items]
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
                key=items[i]['id']
                d=dict(request=digest(prompts[i]),id=key,seq=a,tokens=len(a),finish=e.finish_reason,
                    text=text,hash=sha(text.encode()),mode=mode)
                put(folder/(key+'.part'),d)
                (folder/(key+'.part')).rename(folder/(key+'.answer.json'))
                print(mode,key,len(a),e.finish_reason,flush=True)
                del buf[e.uid]
        need(not buf,'partial batch')
    finally:g.close()
    put(folder/'done.json',dict(plan=digest(spec),device=mx.device_info()['device_name'],seconds=time.monotonic()-start,
                              peak_bytes=mx.get_peak_memory(),adapter=adapter))

if __name__=='__main__':
    if sys.argv[1]=='seal':
        from overlap8 import sources,older,prev,grams
        older.DATA=ROOT/'data/sakae_mini_v4_candidate8'
        cards=[dict(id=x['id'],prompt=x['design']) for x in panel2()]
        scan=older.audit(cards)
        _,_,old=sources()
        old.extend(x['prompt'] for x in panel())
        high=max(len(a&b)/len(a|b) for a in [grams(x['prompt']) for x in cards] for b in map(grams,old))
        need(high<.8 and scan['highest']<.8,'overlap')
        save(REPORT/'agent_overlap.json',dict(scan=scan,history=high,briefs=digest(cards)))
        save(RUN/'plan.json',plan())
    else:decode(sys.argv[1])
