"""Teacher-forced diagnostics on the staged DPO rows. These are not generated task scores."""
from experiment import *
from candidate import ADD,exercises
import math


def aggregate(items):
    summary={}
    for verdict in ('PASS','FAIL'):
        subset=[r for r in items.values() if r['expected']==verdict]
        require(len(subset)==8,'balance')
        summary[verdict]=dict(n=len(subset),**{k:sum(r[k]>0 for r in subset) for k in ('total','mean','decision')})
    return summary


def run(base):
    from transformers import AutoProcessor
    from dpo_train_v4 import encode_pair
    import mlx.core as mx
    proof=read(ADD/'verification.json')
    processor=AutoProcessor.from_pretrained(str(base/'model'),local_files_only=True)
    model,tok,info=model_details(base/'model')
    def score(prompt,target,branch):
        logits=model(mx.array([prompt+target[:-1]]))[0,len(prompt)-1:].astype(mx.float32)
        require(logits.shape[0]==len(target),'offset')
        selected=mx.take_along_axis(logits,mx.array(target)[:,None],axis=-1)[:,0]
        values=(selected-mx.logsumexp(logits,axis=-1)).tolist()
        require(all(map(math.isfinite,values)),'non-finite')
        return dict(total=sum(values),mean=sum(values)/len(target),decision=values[branch])
    items={}
    for k,r,_,_,_ in exercises():
        ids,w,l=encode_pair(processor.tokenizer,r,24576)
        require(digest([ids,w,l])==proof['dpo_checks'][k]['encoded'],'new encoding')
        diff=next(i for i,(x,y) in enumerate(zip(w,l)) if x!=y)
        expected=json.loads(r['chosen'])['verdict']
        branches=[tok.decode([t[diff]]) for t in [w,l]]
        require(set(branches)=={'PASS','FAIL'} and branches[0]==expected,'verdict tokens '+repr(branches))
        win=score(ids,w,diff)
        lose=score(ids,l,diff)
        items[k]=dict(expected=expected,encoded=digest([ids,w,l]),chosen=win,rejected=lose,
                      **{field:win[field]-lose[field] for field in win})
        print(k,expected,round(items[k]['decision'],3),flush=True)
        mx.clear_cache()
    report=dict(revision=info['snapshot'],type='teacher_forced',training=False,
                positive_margins=aggregate(items),items=items)
    print(report['positive_margins'],flush=True)
    put(RESULTS/'likelihood.json',report)


if __name__=='__main__':run(Path(sys.argv[1]))

