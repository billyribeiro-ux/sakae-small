"""One diagnostic retry per failed visual specification, with identical rules across conditions."""
from quality8 import *
from agent8 import RUN as FIRST,plan as first_plan
RUN=REPORT/'repair'
def retry(m,t):
    prev=read(FIRST/m/(t['id']+'.answer.json'))
    feedback=read(RUN/(m+'.first.json'))[t['id']]
    need(feedback['output']==digest(prev) and not feedback['passed'],'wrong retry')
    issue=' '.join(feedback['issues'])[:420]
    reminder=('Only one revision. Replace the entire JSON. '+issue+
          ' Keep the complete subject inside the image at both ends. Use distinct, non-overlapping volumes or shapes; do not stack identical primitives. '
          'Use at most seven moving and six fixed parts. Keep the original subject and direction. No comments, markdown or code.')
    return [*instructions(t),dict(role='assistant',content=prev['text']),dict(role='user',content=reminder)]
def selected(m):
    scores=read(RUN/(m+'.first.json'))
    return [t for t in panel2() if not scores[t['id']]['passed']]
def plan8(m):
    return dict(stage=digest(first_plan()),mode=m,feedback=stamp(RUN/(m+'.first.json')),model=training_plan()['model'],
        inputs=digest([retry(m,t) for t in selected(m)]),files={f:stamp(HERE/f) for f in ('geometry.cjs','repair8.py','quality8.py')},limit=CAP)
def encode8(tok,t,m):
    return tok.encode(tok.apply_chat_template(retry(m,t),tokenize=False,add_generation_prompt=True,enable_thinking=False),add_special_tokens=False)
def decode(mode):
    import mlx.core as mx
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    from mlx.utils import tree_flatten
    first=measure(mode)
    save(RUN/(mode+'.first.json'),first)
    spec=plan8(mode)
    save(RUN/(mode+'.plan.json'),spec)
    need(mode in ARMS and read(FIRST/'plan.json')==first_plan(),'plan drift')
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
    items=selected(mode)
    prompts=[encode8(tok,t,mode) for t in items]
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


def assess(m,live,tok):
    before=measure(m)
    need(before==read(RUN/(m+'.first.json')),'stale diagnoses')
    spec=plan8(m)
    folder=RUN/m
    done=read(folder/'done.json')
    need(done['plan']==digest(spec) and done['adapter']==read(FIRST/m/'done.json')['adapter'] and
            spec==read(RUN/(m+'.plan.json')),'drift')
    def one(t):
        k=t['id']
        a=read(folder/(k+'.answer.json'))
        need(a['id']==k and a['mode']==m and a['hash']==sha(a['text'].encode()) and
             tok.decode(a['seq'])==a['text'] and 0<len(a['seq'])==a['tokens']<=CAP and
             a['request']==digest(encode8(tok,t,m)),'tokens')
        g=inspect_task(t,folder,live)
        print(m,k,g['passed'],g['issues'][:1],flush=True)
        return k,g
    with ThreadPoolExecutor(4) as pool:changed=dict(pool.map(one,selected(m)))
    need({x.name.removesuffix('.answer.json') for x in folder.glob('*.answer.json')}==set(changed),'coverage')
    return dict(first=before,attempts=changed,final={**before,**changed})
if __name__=='__main__':
    command=sys.argv[1]
    if command in ARMS:decode(command)
    else:
        from transformers import AutoTokenizer
        tok=AutoTokenizer.from_pretrained(MODEL,local_files_only=True)
        modes=ARMS if command=='verify' else [sys.argv[2]]
        for m in modes:
            r=assess(m,command=='grade',tok)
            path=RUN/(m+'.results.json')
            if command=='grade':save(path,r)
            need(r==read(path),'repair drift')
            print(m,[k for k,v in r['final'].items() if v['passed']])
