"""Native reasoning calibration. Persist final answer text and a sequence digest only."""
from experiment import *
import v4_reasoning as native


def run(base):
    import mlx.core as mx
    out=base/'development/native'
    out.mkdir()
    tasks=pilot()
    model,tok,pin=model_details(base/'model')
    meta=dict(model=pin['repo'],revision=pin['snapshot'],device=mx.device_info()['device_name'],
              seed=SEED,limit=native.LIMIT,profile='native',settings=asdict(native.SETTINGS),
              panel=digest(tasks),attempts=1,thinking=True,
              runner=sha(Path(__file__).read_bytes()),runtime=sha(Path(native.__file__).read_bytes()),
              batches=[[t['id'] for t in tasks]])
    put(out/'meta.json',meta)
    prompts=[native.prompt(tok,t) for t in tasks]
    for i,ids,reason in native.generate(model,tok,prompts,SEED):
        t=tasks[i]
        text=native.answer(tok.decode(ids))
        rec=dict(id=t['id'],task=digest(t),batch=0,prompt=digest(prompts[i]),input_tokens=len(prompts[i]),
                 tokens=len(ids),sequence=digest(ids),response=sha(text.encode()),text=text,finish=reason)
        put(out/(t['id']+'.part'),rec)
        (out/(t['id']+'.part')).replace(out/(t['id']+'.answer.json'))
        print(t['id'],len(ids),reason,bool(text),flush=True)
    put(out/'done.json',dict(ids=list(PILOT)))


if __name__=='__main__':run(Path(sys.argv[1]))

