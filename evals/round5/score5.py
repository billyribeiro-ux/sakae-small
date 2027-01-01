"""Dispatch the existing offline compiler and browser checks. Keep retries and unseen scores separate."""
from shared import *
from collections import Counter
import time
import checks
from generate import inputs,settings


def judge(task,text,oracle,folder,new=False):
    checks.HERE=HERE if new else PREV
    return checks.grade(task,text,oracle,folder)


def summary(base,name,live=False):
    folder=base/name
    tasks=panel(name)
    meta=read(folder/'run.json')
    require(meta['config']==settings(name) and read(folder/'done.json')['count']==len(tasks),'settings drift')
    if name=='fresh':
        from seal5 import verify
        verify(base)
    if live:
        from mlx_lm.tokenizer_utils import load
        tok=load(base/'model')
    ids={t['id'] for t in tasks}
    for suffix in ['.answer.json','.grade.json']:
        require({p.name.removesuffix(suffix) for p in folder.glob('*'+suffix)}==ids,'incomplete')
    observations=Counter()
    decisions={}
    for t in tasks:
        k=t['id']
        answer=read(folder/(k+'.answer.json'))
        entry=read(folder/(k+'.grade.json'))
        require(answer['id']==entry['id']==k and answer['task']==digest(t) and digest(answer)==entry['submission']
                and sha(answer['text'].encode())==answer['response'] and 0<answer['tokens']<=meta['config']['cap']
                and answer['finish'] in ('stop','length'),k+' binding')
        if live:
            q=inputs(tok,t)
            require(answer['prompt']==digest(q) and answer['input_tokens']==len(q),k+' input')
        g=entry['grade']
        expected={'rust_build':'cargo_test','rust_repair':'cargo_test','wasm32':'native_test_and_wasm_export',
                  'agent':'correct_action'}.get(t['track'],'behavior_verified')
        require(g['passed'] is (g['reason']==expected),k+' decision')
        if g['passed'] and expected=='behavior_verified':
            n=1 if t['track'] in ('ts_repair','shipping','review') else 3 if t['track']=='3d' else 9
            require(len(g['runs'])==n and not g['warnings'] and
                    not any(r['network'] or r['issues'] or r['errors'] for r in g['runs']),k+' browser')
        for r in g.get('runs',[]):
            observations['runs']+=1
            observations['frames']+=checks.verify_frames(r['frames'],folder/'frames')
        decisions[k]=dict(track=t['track'],prompt=answer['prompt'],answer=entry['submission'],grade=digest(g),
            passed=g['passed'],reason=g['reason'],finish=answer['finish'],tokens=answer['tokens'])
    require(len({g['prompt'] for g in decisions.values()})==len(tasks),'duplicate prompt')
    def measure(group):
        won=Counter(t['track'] for t in group if decisions[t['id']]['passed'])
        return dict(passed=sum(won.values()),total=len(group),tracks={k:[won[k],v] for k,v in Counter(t['track'] for t in group).items()})
    doc=dict(model=read(ROOT/'reports/v4_gpu_cache.json')[0]['repo'],config=meta['config'],device=meta['device'],
        receipt=filehash(DATA/RECEIPT),first_pass=name=='fresh',decisions=decisions,total=measure(tasks),observations=observations,
        elapsed=read(folder/'done.json')['elapsed'],training=False)
    if name=='fresh':doc.update(primary=measure(tasks[:32]),project=measure(tasks[32:]),controls=76,
                               passed=all(g['passed'] for g in decisions.values()))
    return doc


def watch(base,name):
    tasks=panel(name)
    folder=base/name
    truth=read((PREV if name=='retry' else HERE)/'private.json')
    if name=='fresh':
        from seal5 import verify
        verify(base)
    deadline=time.monotonic()+7200
    while time.monotonic()<deadline:
        pending=False
        for t in tasks:
            k=t['id']
            target=folder/(k+'.grade.json')
            if target.is_file():continue
            src=folder/(k+'.answer.json')
            if not src.is_file():
                pending=True
                continue
            answer=read(src)
            g=judge(t,answer['text'],truth[k],folder,name=='fresh')
            put(target,dict(id=k,submission=digest(answer),grade=g))
            print(k,g['passed'],g['reason'][:90],flush=True)
        if not pending and (folder/'done.json').is_file():
            doc=summary(base,name,True)
            put(REPORT/(name+'.json'),doc)
            print(doc['total'],flush=True)
            if name=='fresh' and not doc['passed']:raise SystemExit(2)
            return
        time.sleep(3)
    raise TimeoutError(name)


if __name__=='__main__':watch(Path(sys.argv[1]),sys.argv[2])

