"""Compare two independent BF16 loaders on identical historical token prefixes."""
from experiment import *
import numpy as np


def queries(folder):
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(str(folder),local_files_only=True)
    answers=read(PREVIOUS/'private.json')
    tasks={t['id']:t for t in pilot()}
    for k in ('claim','premultiply','caption','teardown','range','steps'):
        source=answers[k].get('good','')
        ids=engine.prompt(tok,tasks[k])
        continuation=tok.encode(source,add_special_tokens=False)[:48]
        yield k,tasks[k],ids,continuation


def reference(base):
    import torch
    from transformers import Qwen3_5ForConditionalGeneration
    torch.set_num_threads(12)
    folder=base/'model'
    model=Qwen3_5ForConditionalGeneration.from_pretrained(
        str(folder),local_files_only=True,dtype=torch.bfloat16,attn_implementation='eager').eval()
    with torch.inference_mode():
        for k,t,ids,continuation in queries(folder):
            values=model(input_ids=torch.tensor([ids+continuation]),use_cache=False,
                         logits_to_keep=1+len(continuation)).logits[0].float().numpy()
            require(np.isfinite(values).all(),k)
            np.save(base/(k+'.npy'),values)
            print(k,len(ids),values.shape,flush=True)


def compare(a,b):
    from torch import from_numpy
    P=from_numpy(a).log_softmax(-1)
    Q=from_numpy(b).log_softmax(-1)
    kl=(P.exp()*(P-Q)).sum(-1)
    return dict(mean_kl=float(kl.mean()),max_kl=float(kl.max()),rows=len(a),
                top1_equal=int((P.argmax(-1)==Q.argmax(-1)).sum()),
                top1_in_top5=int((P.argmax(-1)[:,None]==Q.topk(5).indices).any(-1).sum()))


def parity(base):
    import mlx.core as mx
    from mlx_lm.models.cache import make_prompt_cache
    model,tok,info=model_details(base/'model')
    result={}
    for k,t,ids,suffix in queries(base/'model'):
        require(ids==engine.prompt(tok,t),'tokenizer disagreement '+k)
        ref=np.load(base/(k+'.npy'))
        def arr(values):return np.array(values.astype(mx.float32))
        full=arr(model(mx.array([ids+suffix]))[0,len(ids)-1:])
        cache=make_prompt_cache(model)
        state=model(mx.array([ids[:-1]]),cache=cache)
        mx.eval(state)
        parts=[]
        for token in [ids[-1],*suffix]:
            parts.append(arr(model(mx.array([[token]]),cache=cache)[0,0]))
        stepped=np.stack(parts)
        result[k]=dict(input_hash=digest(ids),suffix_hash=digest(suffix),prompt_length=len(ids),
                       full=compare(ref,full),stream=compare(ref,stepped),internal=compare(full,stepped))
        print(k,result[k]['stream'],flush=True)
        mx.clear_cache()
    put(RESULTS/'parity.json',dict(model=info['repo'],revision=info['snapshot'],items=result))


if __name__=='__main__':
    (reference if sys.argv[2]=='reference' else parity)(Path(sys.argv[1]))

