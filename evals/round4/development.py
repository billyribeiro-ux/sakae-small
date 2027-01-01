"""Replay the historical calibration slice with the original frozen Round 3 tests."""
from experiment import *
sys.path.insert(0,str(PREVIOUS))
import judge
from report import verify_frames
from zipfile import ZipFile


def reference():
    archive=ROOT/'exports/v4-round3-local-evidence.zip'
    require(sha(archive.read_bytes())==read(ROOT/'reports/round3/evidence.json')['sha256'],'prior evidence')
    with ZipFile(archive) as z:
        grades=list(map(json.loads,z.read('unseen/grades.jsonl').splitlines()))
    require(digest(grades)==read(ROOT/'reports/round3/scores.json')['results'],'prior decisions')
    return {r['id']:r['grade']['passed'] for r in grades if r['id'] in PILOT}


def result(base,mode):
    folder=base/'development'/mode
    scored={}
    capped=0
    records={}
    for task in pilot():
        k=task['id']
        row=read(folder/(k+'.answer.json'))
        decision=read(folder/(k+'.grade.json'))
        require(decision['submission']==digest(row) and digest(task)==row['task']
                and row['response']==sha(row['text'].encode()),k)
        for obs in decision['grade'].get('runs',[]):
            verify_frames(obs['frames'],folder/'frames')
        scored[k]=decision['grade']['passed']
        records[k]=digest(decision)
        capped+=int(row['finish']=='length')
    return dict(passed=sum(scored.values()),total=len(scored),limit=capped,decisions=scored,receipt=digest(records))


def choose(base):
    scores={k:result(base,k) for k in PROFILES}
    previous=reference()
    choice=max(PROFILES,key=lambda k:(scores[k]['passed'],-scores[k]['limit']))
    return dict(previous=previous,results=scores,choice=choice)


def watch(base):
    specs=judge.data()[1]
    start=time.monotonic()
    while time.monotonic()-start<2400:
        complete=True
        for mode in PROFILES:
            out=base/'development'/mode
            for t in pilot():
                k=t['id']
                answer=out/(k+'.answer.json')
                target=out/(k+'.grade.json')
                if target.exists():continue
                if not answer.exists():
                    complete=False
                    continue
                raw=read(answer)
                g=judge.grade(t,raw['text'],specs[k],out)
                put(target,dict(id=k,submission=digest(raw),grade=g))
                print(mode,k,g['passed'],g['reason'][:74],flush=True)
            if not (out/'done.json').is_file():complete=False
        if complete:
            doc=choose(base)
            put(RESULTS/'development.json',doc)
            print(doc['choice'],[v['passed'] for v in doc['results'].values()])
            return
        time.sleep(3)
    raise TimeoutError('pilot incomplete')


if __name__=='__main__':watch(Path(sys.argv[1]))

