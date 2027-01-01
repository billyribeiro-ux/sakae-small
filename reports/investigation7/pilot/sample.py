"""Same checkpoint, seed, token limit and public prompts. No grader or reference answers in the request."""
from pathlib import Path
import sys,time
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'evals/round6'))
from base6 import read,rows,put,digest,require,filehash,sha,RECEIPT
from experiment import model_details
from memory5 import bounded
NEW=ROOT/'data/sakae_mini_v4_candidate7'
MODEL=ROOT/'exports/.v4round6/model'
CAP=3072
SEED=70217
def plan():
    return dict(briefs=filehash(HERE/'briefs.json'),source=filehash(Path(__file__)),model=read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],
         corpus=filehash(NEW/RECEIPT),training_ids=[r['id'] for r in rows(NEW/'sft_train.jsonl') if r['id'].startswith('craft7_')],
         cap=CAP,seed=SEED,greedy=True,thinking=False,attempts=1,corrective_turns=0,
         train=dict(last_block=31,rank=64,scale=2.,epochs=4,lr=.0002,batch=3))
def decode(mode):
    import mlx.core as mx
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    spec=plan()
    assert mode in ('before','after')
    if mode=='before':put(HERE/'plan.json',spec)
    require(read(HERE/'plan.json')==spec,'plan drift')
    folder=HERE/mode
    folder.mkdir(exist_ok=False)
    model,tok,pins=model_details(MODEL)
    require(pins['snapshot']==spec['model'],'revision')
    bounded()
    if mode=='after':
        from fit import install
        install(model)
        weights=HERE/'pilot.safetensors'
        receipt=read(HERE/'fit.json')
        require(filehash(weights)==receipt['adapter'] and digest(spec)==receipt['plan'],'weight binding')
        saved=mx.load(str(weights))
        from mlx.utils import tree_flatten
        expected=dict(tree_flatten(model.trainable_parameters()))
        require(set(saved)==set(expected) and all(saved[k].shape==expected[k].shape for k in saved),'adapter layout')
        model.load_weights(list(saved.items()),strict=False)
        model.eval()
        require(all(mx.array_equal(saved[k],v).item() for k,v in tree_flatten(model.trainable_parameters())),'adapter reload')
    items=read(HERE/'briefs.json')
    prompts=[tok.encode(tok.apply_chat_template([dict(role='user',content=i[-1])],tokenize=False,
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
                              peak_bytes=mx.get_peak_memory(),adapter=None if mode=='before' else receipt['adapter']))
if __name__=='__main__':decode(sys.argv[1])
