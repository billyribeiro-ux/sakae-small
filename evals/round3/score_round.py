"""Check every first answer and every frame before issuing a decision."""
from decode import *
from lock import verify,GROUPS,selection
from judge import data,grade
from report import verify_frames
from collections import Counter
from v4_firstpass_gate import TRACKS

DEST=ROOT/'reports/round3'

def read(path):return json.loads(path.read_bytes())
def lines(path):return list(map(json.loads,path.read_bytes().splitlines()))


def metrics(tasks,grades):
    wins=Counter(t['track'] for t in tasks if grades[t['id']]['grade']['passed'])
    sizes=Counter(t['track'] for t in tasks)
    return dict(passed=sum(wins.values()),total=len(tasks),percent=100*sum(wins.values())/len(tasks),
                tracks={k:[wins[k],sizes[k]] for k in sizes})


def check(base,partial=False,archived=False):
    tasks,groups,cap=verify(base)
    require(Counter(t['track'] for t in tasks[:32])==TRACKS,'coverage')
    ordered=sum(groups,[])
    folder=base/'unseen'
    answers=lines(folder/'answers.jsonl')
    path=folder/'grades.jsonl'
    grades=lines(path) if path.is_file() else []
    pin=read(ROOT/'reports/v4_gpu_cache.json')[0]
    meta=read(folder/'run.json')
    choice=selection(base)['choice']
    require(meta['repo']==pin['repo'] and meta['revision']==pin['snapshot']
            and meta['runner']==sha((HERE/'decode.py').read_bytes()) and meta['attempts']==1
            and meta['thinking'] is (choice!='direct') and meta['reasoning_cap']==(BUDGET if choice=='limited' else None)
            and meta['pilot'] is False and meta['sampler']==SAMPLER
            and meta['seed']==SEED and meta['cap']==cap and meta['tasks']==digest(tasks)
            and meta['batches']==[[t['id'] for t in group] for group in groups],'model or decoding')
    require(len(grades)<=len(answers)<=38 and (partial or len(answers)==38)
            and len({a['prompt'] for a in answers})==len(answers),'missing or duplicate answers')
    require(not archived or len(grades)==len(answers)==38,'incomplete archive')
    hidden=data()[1]
    if not (partial or archived):
        from mlx_lm.tokenizer_utils import load
        tok=load(base/'model')
    observations=Counter()
    for i,r in enumerate(answers):
        t=ordered[i]
        k=t['id']
        require(k==r['id'] and digest(t)==r['task'] and sha(r['text'].encode())==r['response']
                and 0<r['tokens']<=cap and k in meta['batches'][r['batch']],k)
        if not (partial or archived):
            ids=encode(tok,t,meta["thinking"])
            require(r['prompt']==digest(ids) and r['input_tokens']==len(ids),'model prompt')
        if i==len(grades):
            g=grade(t,r['text'],hidden[k],folder)
            entry=dict(id=k,submission=digest(r),grade=g)
            with path.open('a') as f:print(json.dumps(entry),file=f)
            grades.append(entry)
            print(i+1,k,g['passed'],g['reason'][:85],flush=True)
        entry=grades[i]
        require(entry['id']==k and entry['submission']==digest(r),'unbound grade')
        g=entry['grade']
        reason={'rust_build':'cargo_test','rust_repair':'cargo_test','wasm32':'native_test_and_wasm_export','agent':'correct_action'}.get(t['track'],'behavior_verified')
        require(g['passed'] is (reason==g['reason']),'unexpected verdict')
        runs=g.get('runs',[])
        if g['passed'] and reason=='behavior_verified':
            expected=1 if t['track'] in ('shipping','review','ts_repair') else 3 if t['track']=='3d' else 9
            require(not g.get('warnings') and len(runs)==expected,'missing observations')
            require(all(not any((j['network'],j['issues'],j['errors'])) for j in runs),'browser failed')
        for obs in runs:
            observations['runs']+=1
            observations['frames']+=verify_frames(obs['frames'],folder/'frames')
    if partial:return
    for name in GROUPS:
        for row in read(base/'controls'/(name+'.json')):
            require(row['expected'] is row['grade']['passed'],'inconsistent control')
            for obs in row['grade'].get('runs',[]):
                verify_frames(obs['frames'],base/'controls'/str(row['expected'])/'frames')
    index={g['id']:g for g in grades}
    ok=all(g['grade']['passed'] for g in grades)
    doc=dict(model=meta['repo'],revision=meta['revision'],device=meta['device'],attempts=1,
             mode=choice,controls=76,primary=metrics(tasks[:32],index),project=metrics(tasks[32:],index),
             total=metrics(tasks,index),passed_threshold=ok,training_started=False,
             observations=observations,limit=[r['id'] for r in answers if r['tokens']==cap],
             no_final=[r['id'] for r in answers if not r['text'].strip()],results=digest(grades),
             answers=digest(answers),panel=sha((HERE/'lock.json').read_bytes()),
             outcomes={t['id']:index[t['id']]['grade']['reason'] for t in tasks})
    if archived:require(doc==read(DEST/'scores.json'),'changed metrics')
    else:(DEST/'scores.json').write_text(json.dumps(doc,indent=2)+'\n')
    print(doc['total'],doc['project'],flush=True)
    return ok


if __name__=='__main__':
    result=check(Path(sys.argv[1]),'--partial' in sys.argv,'--archived' in sys.argv)
    if '--require-perfect' in sys.argv and not result:raise SystemExit(2)
