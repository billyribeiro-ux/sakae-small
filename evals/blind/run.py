"""Single completion per sealed prompt. Never loads private checks into task messages."""
import json
from pathlib import Path
import sys

DIR=Path(__file__).resolve().parent
PREVIOUS=DIR.parent/'firstpass'
sys.path.insert(0,str(PREVIOUS))
import infer
from infer import sha,digest,ROOT,prompt
DATA=ROOT/'data/sakae_mini_v4_ready'


def state():
    files=[DIR/name for name in ('briefs.jsonl','private.json','panel.py','run.py','checks.py','web.cjs','rust_worker.py','grade.py')]
    files+=[PREVIOUS/name for name in ('infer.py','visual.py','score.py','references.py','seal.py','briefs.jsonl','lock.json')]
    files+=[DATA/name for name in ('V4_APEX_CORPUS_RECEIPT.json','sft_train.jsonl','sft_valid.jsonl','rlvr_v4_prompts.jsonl','dpo_v4_train.jsonl')]
    return dict(files={str(f.relative_to(ROOT)):sha(f.read_bytes()) for f in files},
                runner=sha((PREVIOUS/'infer.py').read_bytes()),briefs=sha((DIR/'briefs.jsonl').read_bytes()),
                rule='All 32 required. One greedy completion per prompt. No system examples, history, added instructions, corrective feedback, retrieval or execution of model tool requests.')


def audit():
    from seal import audit as compare
    from v4_similarity import grams
    tasks=list(map(json.loads,(DIR/'briefs.jsonl').read_bytes().splitlines()))
    prior=list(map(json.loads,(PREVIOUS/'briefs.jsonl').read_bytes().splitlines()))
    private=json.loads((DIR/'private.json').read_bytes())
    if len(tasks)!=32 or set(t['id'] for t in tasks)!=set(private) or set(private)&{r['id'] for r in prior}:
        raise ValueError('request coverage')
    for t in tasks:
        if set(t)!={'id','track','prompt'}|({'tools'} if t['track']=='agent' else set()):
            raise ValueError('additional metadata')
        ref=private[t['id']]
        if any(ref.get(k,'') and ref[k] in t['prompt'] for k in ('test','good') if k!='good' or ref.get('expected')!='PASS'):
            raise ValueError('reference in prompt')
    data=compare(tasks)
    pairs=[(grams(r['prompt']),grams(t['prompt'])) for r in prior for t in tasks]
    maximum=max(len(x&y)/len(x|y) for x,y in pairs)
    if maximum>=.8:raise ValueError('old prompt neighbor')
    return data|dict(prior_max=maximum)


def seal(folder):
    from checks import load,fixtures,TRACKS
    tasks,refs=load()
    expected={(t['id'],b):sha(src.encode()) for t in tasks for b,src in zip((True,False),fixtures(t,refs[t['id']]),strict=True)}
    seen={}
    controls={}
    for group in TRACKS:
        blob=(folder/(group+'.json')).read_bytes()
        controls[group]=sha(blob)
        for row in json.loads(blob):
            k=(row['id'],row['expected'])
            if k in seen or row['expected'] is not row['grade']['passed']:raise ValueError(k)
            seen[k]=row['source']
    if seen!=expected or len(seen)!=64:raise ValueError('control discrepancy')
    result=state()|dict(overlap=audit(),controls=controls)
    with (DIR/'lock.json').open('x') as f:json.dump(result,f,sort_keys=True,indent=2);f.write('\n')
    print('64 confirmed controls',result['overlap']['highest'],result['overlap']['prior_max'],flush=True)


def validate(folder):
    lock=json.loads((DIR/'lock.json').read_bytes())
    if lock!=state()|dict(overlap=lock['overlap'],controls=lock['controls']):raise ValueError('panel or data changed')
    for name,hashval in lock['controls'].items():
        if sha((folder/(name+'.json')).read_bytes())!=hashval:raise ValueError('changed controls')
    infer.HERE=DIR
    return lock


if __name__=='__main__':
    base=Path(sys.argv[2])
    if sys.argv[1]=='audit':
        r=audit()
        print(r['counts'],r['highest'],r['prior_max'])
    elif sys.argv[1]=='seal':seal(base/'controls')
    elif sys.argv[1]=='infer':
        validate(base/'controls')
        if (base/'blind/fresh.jsonl').exists():raise ValueError('panel already attempted')
        infer.run(base/'model',base/'blind',['fresh'])
    else:raise ValueError('unknown action')
