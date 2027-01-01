"""Isolate Rustdoc parsing effects, then compare decoders on one historical slice."""
from experiment import *
from checks import grade,previous,verify_frames,GROUPS
from zipfile import ZipFile

NATIVE=GROUPS['native']
MODES=('prior','instruct','precise','native')


def archived(base):
    prior=ROOT/'exports/v4-round3-local-evidence.zip'
    require(sha(prior.read_bytes())==read(ROOT/'reports/round3/evidence.json')['sha256'],'prior evidence')
    with ZipFile(prior) as archive:
        answers=list(map(json.loads,archive.read('unseen/answers.jsonl').splitlines()))
        grades=list(map(json.loads,archive.read('unseen/grades.jsonl').splitlines()))
    scores=read(ROOT/'reports/round3/scores.json')
    require(scores['results']==digest(grades) and scores['answers']==digest(answers),'prior scores')
    return ({a['id']:a for a in answers},{g['id']:g for g in grades})


def check_fences(base):
    cfg=previous.data()[1]['claim']
    task=next(t for t in pilot() if t['id']=='claim')
    s=cfg['good']
    sample='```rust\n//! ```ignore\n//! pop(&m, 9);\n//! ```\n'+s+'\n```'
    doc={}
    for k,raw,ok in [('doc',sample,True),('double',sample+'\n'+sample,False),('truncated',sample[:-3],False),('prose','Here:\n'+sample,False),('bad',sample.replace(s,cfg['bad']),False)]:
        g=grade(task,raw,cfg,base)
        require(g['passed'] is ok,k)
        doc[k]=dict(source=sha(raw.encode()),grade=g)
    put(base/'development/fences.json',doc)


def watch(base):
    answers,grades=archived(base)
    check_fences(base)
    oracles=previous.data()[1]
    saved=base/'development/decisions'
    saved.mkdir(exist_ok=True)
    start=time.monotonic()
    while time.monotonic()-start<2400:
        waiting=False
        for mode in MODES:
            out=base/'development'/mode
            for t in pilot():
                k=t['id']
                path=saved/(mode+'-'+k+'.json')
                if path.exists():continue
                f=out/(k+'.answer.json')
                if mode!='prior' and not f.exists():
                    waiting=True
                    continue
                raw=answers[k] if mode=='prior' else read(f)
                require(raw['response']==sha(raw['text'].encode()) and raw['task']==digest(t),k)
                if mode=='native':
                    g=previous.grade(t,raw['text'],oracles[k],out)
                    put(out/(k+'.grade.json'),dict(id=k,submission=digest(raw),grade=g))
                original=grades[k] if mode=='prior' else read(out/(k+'.grade.json'))
                require(original['submission']==digest(raw),k)
                before=original['grade']
                after=grade(t,raw['text'],oracles[k],out) if t['track'] in NATIVE else before
                cap=LIMIT if mode in PROFILES else 12288
                put(path,dict(id=k,submission=digest(raw),previous=before['passed'],passed=after['passed'],
                          reason=after['reason'],tokens=raw['tokens'],capped=raw['tokens']==cap,evidence=digest(after)))
                if mode=='native' or t['track'] in NATIVE:print(mode,k,before['passed'],after['passed'],after['reason'][:50],flush=True)
        if not waiting:
            doc=choose(base)
            put(RESULTS/'selection.json',doc)
            print('selection',doc['choice'],[v['passed'] for v in doc['profiles'].values()])
            return
        time.sleep(4)
    raise TimeoutError('native inference')


def choose(base):
    profiles={}
    for mode in MODES:
        scores=[read(base/'development/decisions'/(mode+'-'+k+'.json')) for k in PILOT]
        profiles[mode]=dict(passed=sum(x['passed'] for x in scores),previous=sum(x['previous'] for x in scores),
                            capped=sum(x['capped'] for x in scores),tokens=sum(x['tokens'] for x in scores),
                            passed_ids=[x['id'] for x in scores if x['passed']],commitment=digest(scores))
    choice=max(MODES,key=lambda k:(profiles[k]['passed'],-profiles[k]['capped'],-profiles[k]['tokens']))
    return dict(choice=choice,profiles=profiles,calibration_only=True,items=len(PILOT))


if __name__=='__main__':watch(Path(sys.argv[1]))

