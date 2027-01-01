"""One completion per task and profile. Never import hidden oracles into prompt construction."""
from __future__ import annotations
from dataclasses import asdict
import hashlib
import importlib.metadata as pkg
import json
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / 'runtime'), str(ROOT/'pipeline'), str(ROOT)]
import v4_inference as engine

PREVIOUS = HERE.parent/'round3'
RESULTS = ROOT/'reports/round4'
SEED = 20270102
LIMIT = 6144
PILOT = ('permit','claim','index','crop','premultiply','caption','teardown','range',
         'chime','stamp','house','steps','switch','pin','frames','clip','audio','letters')
PROFILES = ('instruct','precise')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(obj):
    return sha(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode())


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    return list(map(json.loads,path.read_bytes().splitlines()))


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


def put(path,obj):
    with path.open('x') as f:
        print(json.dumps(obj,indent=2,ensure_ascii=False),file=f)


def pilot():
    by_id={t['id']:t for t in rows(PREVIOUS/'briefs.jsonl')}
    return [by_id[k] for k in PILOT]


def schedule(tasks):
    # Interleave tracks without passing any track labels to inference.
    if len(tasks)==18:
        return [tasks]
    return [tasks[:12]+tasks[12:20]+tasks[36:],tasks[20:36]]


def model_details(folder):
    versions=dict(s.split('==') for s in (ROOT/'toolchains/v4/macos-py313.lock').read_text().splitlines())
    require(all(pkg.version(k)==v for k,v in versions.items()),'dependency drift')
    return engine.load_pinned(folder)


def compare(model,tok,tasks):
    """Test alignment of simultaneous and individual generations on seen requests."""
    from mlx_lm import batch_generate
    from mlx_lm.sample_utils import make_sampler
    ids=[engine.prompt(tok,tasks[i]) for i in (0,5,9,13)]
    def greedy(group):
        result=batch_generate(model,tok,[list(x) for x in group],max_tokens=32,return_token_ids=True,
                              sampler=make_sampler(temp=0),prefill_step_size=512,prefill_batch_size=1)
        return result.token_ids
    together=greedy(ids)
    alone=[greedy([i])[0] for i in ids]
    return [dict(prompt=digest(i),alone=digest(a),together=digest(b),
                 equal=a==b,common_prefix=next((j for j,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b))))
            for i,a,b in zip(ids,alone,together,strict=True)]


def run(base,development):
    import mlx.core as mx
    if development:
        profiles=PROFILES
        tasks=pilot()
        label='development'
    else:
        from protocol import verify
        seal=verify(base)
        profiles=[seal['choice']]
        tasks=rows(HERE/'briefs.jsonl')
        label='fresh'
    folder=base/label
    folder.mkdir()
    model,tok,pin=model_details(base/'model')
    if development:
        info=compare(model,tok,tasks)
        put(folder/'alignment.json',info)
        print('aligned',[r['common_prefix'] for r in info],flush=True)
    for mode in profiles:
        out=folder/mode
        out.mkdir()
        batches=schedule(tasks)
        meta=dict(model=pin['repo'],revision=pin['snapshot'],device=mx.device_info()['device_name'],
                  seed=SEED,limit=LIMIT,profile=mode,settings=asdict(engine.PRESETS[mode]),
                  panel=digest(tasks),attempts=1,thinking=False,
                  runner=sha(Path(__file__).read_bytes()),runtime=sha(Path(engine.__file__).read_bytes()),
                  batches=[[t['id'] for t in b] for b in batches])
        put(out/'meta.json',meta)
        for i,b in enumerate(batches):
            print('start',label,mode,i,len(b),flush=True)
            prompt_ids=[engine.prompt(tok,t) for t in b]
            start=time.monotonic()
            for j,tokens,reason in engine.generate(model,tok,prompt_ids,[mode]*len(b),LIMIT,SEED+i):
                t=b[j]
                result=tok.decode(tokens)
                record=dict(id=t['id'],task=digest(t),batch=i,prompt=digest(prompt_ids[j]),
                            input_tokens=len(prompt_ids[j]),tokens=len(tokens),sequence=digest(tokens),
                            response=sha(result.encode()),text=result,finish=reason)
                put(out/(t['id']+'.part'),record)
                (out/(t['id']+'.part')).replace(out/(t['id']+'.answer.json'))
                print('answer',t['id'],len(tokens),reason,flush=True)
            print('seconds',round(time.monotonic()-start,2),flush=True)
        put(out/'done.json',dict(ids=[t['id'] for t in tasks]))


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2]=='development')

