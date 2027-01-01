"""Compare recorded prefixes against single-input forward logits. No decoding or retries."""
import json
from pathlib import Path
import sys
from infer import inputs, prompt,digest
from report import load_rows,require
from seal import validate


def check(model_dir,folder):
    import mlx.core as mx
    from mlx_lm import load
    from v4_local_smoke import check_model
    validate()
    check_model(model_dir)
    mx.set_memory_limit(38*1024**3)
    mx.set_cache_limit(512*1024**2)
    model,tok=load(str(model_dir))
    tasks={t['id']:t for t in inputs('fresh')}
    checks=[]
    for row in load_rows(folder/'fresh.jsonl'):
        key=row['id']
        prefix=prompt(tok,tasks[key])
        require(digest(prefix)==row['prompt'],'changed prompt')
        seq=tok.encode(row['text'],add_special_tokens=False)
        exact=digest(seq)==row['token_hash']
        length=min(48,len(seq))
        entry=dict(id=key,submission=digest(row),exact_retokenization=exact,positions=length)
        # Some decoded strings have more than one valid token segmentation.
        # Count only prefixes recovered from an exact full token sequence.
        if exact:
            x=mx.array([prefix+seq[:length-1]])
            logits=model(x)
            logits=getattr(logits,'logits',logits)
            logits=logits[0,-length:,:].astype(mx.float32)
            chosen=mx.array(seq[:length])
            ratios=mx.max(logits,axis=-1)-logits[mx.arange(length),chosen]
            ranks=mx.sum(logits>logits[mx.arange(length),chosen,None],axis=-1)
            entry.update(lower_than_max=sum(z>0 for z in ranks.tolist()),
                         max_rank=1+max(ranks.tolist()),max_gap=max(ratios.tolist()))
            print(key,length,entry['lower_than_max'],entry['max_rank'],entry['max_gap'],flush=True)
            del logits
            mx.clear_cache()
        checks.append(entry)
    (folder/'forward.json').write_text(json.dumps(checks,indent=2)+'\n')


if __name__=='__main__':
    check(Path(sys.argv[1]),Path(sys.argv[2]))
