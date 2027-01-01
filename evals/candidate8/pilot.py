"""Fixed, paired local pilot. The only change across arms is the adapter."""
from prompts import *
import time
sys.path.insert(0,str(HERE.parent/'round6'))
from base6 import require,put,filehash,rows,RECEIPT
from experiment import model_details
from memory5 import bounded
RUN=REPORT/'pilot'
OLD=ROOT/'reports/investigation7/pilot'
MODEL=ROOT/'exports/.v4round6/model'
CAP=3072
SEED=80217
ARMS=('base','prior','current')
def plan():
    return dict(model=read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],seed=SEED,cap=CAP,arms=list(ARMS),
        prior=stamp(OLD/'pilot.safetensors'),training=digest(delta()[0]),panel=digest(panel()),
        inputs=digest([messages(t) for t in panel()]),settings='greedy, nonthinking, single answer, no repair',
        train=dict(last_block=31,rank=64,scale=2.,epochs=2,lr=.00008,batch=4),
        files={k:stamp(HERE/k) for k in ('browser.py','web.cjs','pilot.py','tune.py','prompts.py','lessons.py','scenes.py','solids.py','briefs.json')})
def encode(tok,t):
    templ=tok.apply_chat_template(messages(t),tokenize=False,add_generation_prompt=True,enable_thinking=False)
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
        src=OLD if mode=='prior' else RUN
        receipt=read(src/'fit.json')
        f=src/'pilot.safetensors'
        adapter=stamp(f)
        need(receipt['adapter']==adapter and receipt['plan']==digest(read(src/'plan.json')),'adapter')
        saved=mx.load(str(f))
        need(set(saved)==set(dict(tree_flatten(model.trainable_parameters()))),'layout')
        model.load_weights(list(saved.items()),strict=False)
        model.eval()
        need(all(mx.array_equal(saved[k],v).item() for k,v in tree_flatten(model.trainable_parameters())),'reload')
    items=panel()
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
        from controls import evaluate
        from overlap8 import check
        need(read(REPORT/'overlap.json')['inputs']==check(),'overlap')
        for r in catalog():
            if r['split']=='sft':
                for bad in [False,True]:evaluate(r,bad,False)
        need(read(OLD/'fit.json')['adapter']==plan()['prior'],'prior')
        save(RUN/'plan.json',plan())
    else:decode(sys.argv[1])

