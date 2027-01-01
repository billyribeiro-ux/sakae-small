"""Recheck locked requests, complete coverage, immutable decisions and captured frames."""
from experiment import *
from protocol import verify,control_checks,LOCK
from fresh import settings,plan,encode
from checks import grade,verify_frames
from collections import Counter


def measure(tasks,index):
    totals=Counter(t['track'] for t in tasks)
    wins=Counter(t['track'] for t in tasks if index[t['id']]['passed'])
    return dict(passed=sum(wins.values()),total=len(tasks),percent=100*sum(wins.values())/len(tasks),
                tracks={k:[wins[k],v] for k,v in totals.items()})


def accepted(tasks,grades):
    require(len(tasks)==38 and len(grades)==len(tasks) and {t['id'] for t in tasks}==set(grades),'missing decisions')
    require(all(type(v['passed']) is bool for v in grades.values()),'non-boolean verdict')
    return all(g['passed'] for g in grades.values())


def recount(base,archived=False):
    mode=verify(base)['choice']
    controls=control_checks(base)
    folder=base/'fresh'
    meta=read(folder/'run.json')
    tasks=rows(HERE/'briefs.jsonl')
    batches=plan(tasks,mode)
    pin=read(ROOT/'reports/v4_gpu_cache.json')[0]
    require(meta['attempts']==1 and meta['system_context'] is meta['feedback'] is False and meta['profile']==mode
            and meta['model']==pin['repo'] and meta['revision']==pin['snapshot'] and meta['lock']==sha(LOCK.read_bytes())
            and meta['seed']==SEED and meta['tasks']==digest(tasks) and settings(mode).items()<=meta.items()
            and meta['batches']==[[t['id'] for t in b] for b in batches],'run configuration')
    require(read(folder/'done.json')==dict(tasks=digest(tasks),completed=38),'interrupted')
    if not archived:
        from mlx_lm.tokenizer_utils import load
        tok=load(base/'model')
    ids={t['id'] for t in tasks}
    for suffix in ('.answer.json','.grade.json'):
        require({p.name.removesuffix(suffix) for p in folder.glob('*'+suffix)}==ids,'missing record')
    grades={}
    decisions={}
    records=[]
    observations=Counter()
    for t in tasks:
        k=t['id']
        answer=read(folder/(k+'.answer.json'))
        entry=read(folder/(k+'.grade.json'))
        require(answer['id']==entry['id']==k and digest(t)==answer['task'] and k in meta['batches'][answer['batch']]
                and sha(answer['text'].encode())==answer['response'] and digest(answer)==entry['submission']
                and 0<answer['tokens']<=meta['limit'] and answer['finish'] in ('stop','length'),k+' binding')
        if not archived:
            inputs=encode(tok,t,mode)
            require(answer['prompt']==digest(inputs) and answer['input_tokens']==len(inputs),k+' prompt')
        g=entry['grade']
        good={'rust_build':'cargo_test','rust_repair':'cargo_test','wasm32':'native_test_and_wasm_export',
              'agent':'correct_action'}.get(t['track'],'behavior_verified')
        require(g['passed'] is (g['reason']==good),k+' decision')
        runs=g.get('runs',[])
        if g['passed'] and good=='behavior_verified':
            expected=1 if t['track'] in ('review','shipping','ts_repair') else 3 if t['track']=='3d' else 9
            require(len(runs)==expected and not g.get('warnings') and not any(
                r['errors'] or r['network'] or r['issues'] for r in runs),k+' incomplete browser result')
        for r in runs:
            observations['runs']+=1
            observations['frames']+=verify_frames(r['frames'],folder/'frames')
        grades[k]=g
        decisions[k]=dict(track=t['track'],passed=g['passed'],reason=g['reason'],tokens=answer['tokens'],
                          answer=entry['submission'],grade=digest(g))
        records.append(answer)
    require(len({r['prompt'] for r in records})==38,'duplicate requests')
    ok=accepted(tasks,grades)
    doc=dict(model=meta['model'],revision=meta['revision'],device=meta['device'],profile=mode,
             lock=meta['lock'],primary=measure(tasks[:32],grades),project=measure(tasks[32:],grades),
             total=measure(tasks,grades),first_pass=True,system_context=False,feedback=False,
             capped=[r['id'] for r in records if r['finish']=='length'],
             empty=[r['id'] for r in records if not r['text'].strip()],observations=observations,
             controls=76,control_frames=controls,threshold_passed=ok,training_started=False,
             decisions=decisions)
    if archived:require(doc==read(RESULTS/'scores.json'),'decision drift')
    else:put(RESULTS/'scores.json',doc)
    print(doc['total'],doc['project'],flush=True)
    return ok


def watch(base):
    verify(base)
    folder=base/'fresh'
    tasks=rows(HERE/'briefs.jsonl')
    oracles=read(HERE/'private.json')
    start=time.monotonic()
    while time.monotonic()-start<5400:
        ready=True
        for t in tasks:
            k=t['id']
            target=folder/(k+'.grade.json')
            if target.exists():continue
            f=folder/(k+'.answer.json')
            if not f.is_file():
                ready=False
                continue
            raw=read(f)
            g=grade(t,raw['text'],oracles[k],folder)
            put(target,dict(id=k,submission=digest(raw),grade=g))
            print(k,g['passed'],g['reason'][:95],flush=True)
        if ready and (folder/'done.json').is_file():return recount(base)
        time.sleep(3)
    raise TimeoutError('missing inference results')


if __name__=='__main__':
    base=Path(sys.argv[1])
    ok=recount(base,True) if '--archived' in sys.argv else watch(base)
    if not ok and '--require-perfect' in sys.argv:raise SystemExit(2)

