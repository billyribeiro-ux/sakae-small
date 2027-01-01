"""Verify prompt, model and response bindings and preserve unedited machine grades."""
import sys
import json
from pathlib import Path
from collections import Counter
from run import infer,validate,sha,digest,prompt,ROOT
from checks import grade,load


def require(ok,reason):
    if not ok:raise ValueError(reason)


def lines(path):
    return list(map(json.loads,path.read_bytes().splitlines()))


def check(base,partial=False):
    lock=validate(base/'controls')
    folder=base/'blind'
    meta=json.loads((folder/'fresh.json').read_bytes())
    tasks,oracle=load()
    pin=json.loads((ROOT/'reports/v4_gpu_cache.json').read_bytes())[0]
    require(meta['runner']==lock['runner'] and meta['tasks']==digest(tasks) and meta['cap']==6144
            and meta['revision']==pin['snapshot'] and meta['model']==pin['repo'] and meta['attempts']==1
            and meta['temperature']==0 and meta['thinking'] is False,'wrong run')
    jobs={t['id']:t for t in tasks}
    order=[k for batch in meta['batches'] for k in batch]
    records=lines(folder/'fresh.jsonl')
    path=folder/'scored.jsonl'
    previous=lines(path) if path.exists() else []
    require(len(order)==len(set(order))==len(jobs)==32 and set(order)==set(jobs),'unexpected panel')
    require([r['id'] for r in records]==order[:len(records)] and (partial or len(records)==32),'missing or repeated answer')
    require([r['id'] for r in previous]==order[:len(previous)] and len(previous)<=len(records),'grade order')
    if not partial:
        from mlx_lm.tokenizer_utils import load as tokenizer
        tok=tokenizer(base/'model')
    for n,r in enumerate(records):
        k=r['id']
        t=jobs[k]
        require(r['task']==digest(t) and r['response']==sha(r['text'].encode()) and 0<r['tokens']<=r['cap']==6144
                and k in meta['batches'][r['batch']],'response binding')
        if not partial:
            ids=prompt(tok,t)
            require(digest(ids)==r['prompt'] and len(ids)==r['input_tokens'],'input hash')
        if n<len(previous):
            require(previous[n]['submission']==digest(r) and previous[n]['track']==t['track'],'altered response')
            continue
        result=grade(t,r['text'],oracle[k],folder)
        require(type(result['passed']) is bool,'invalid result')
        item=dict(id=k,submission=digest(r),track=t['track'],grade=result,at_limit=r['tokens']==r['cap'])
        print(n+1,k,result['passed'],result['reason'][:110],flush=True)
        with path.open('a') as f:print(json.dumps(item),file=f)
        previous.append(item)
    if partial:return
    require(len({r['prompt'] for r in records})==32,'repeated prompt')
    frames=0
    for item in previous:
        for obs in item['grade'].get('runs',[]):
            for frame in obs['frames'].values():
                require(sha((folder/'frames'/frame['file']).read_bytes())==frame['sha256'],'frame integrity')
                frames+=1
    total=Counter(x['track'] for x in previous)
    wins=Counter(x['track'] for x in previous if x['grade']['passed'])
    report=dict(model=meta['model'],revision=meta['revision'],device=meta['device'],thinking=False,
        policy=lock['rule'],attempts=1,unique_inputs=32,verified_frames=frames,controls=64,
        training_started=False,passed=sum(wins.values()),total=32,percent=sum(wins.values())*100/32,
        tracks={k:[wins[k],total[k]] for k in total},at_limit=[i['id'] for i in previous if i['at_limit']],
        failures={i['id']:i['grade']['reason'] for i in previous if not i['grade']['passed']},
        inputs=digest(tasks),responses=digest(records),results=digest(previous),
        passed_threshold=sum(wins.values())==32)
    print(report['tracks'],report['passed'],flush=True)
    (ROOT/'reports/blind/scores.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    summary=check(Path(sys.argv[1]),'--partial' in sys.argv)
    if '--require-perfect' in sys.argv and not summary['passed_threshold']:raise SystemExit(2)
