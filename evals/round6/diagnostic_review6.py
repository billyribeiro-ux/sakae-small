"""Post-hoc regression checks over public inputs only. Never used by the scorer."""
from base6 import *
from advisory6 import cases
from contract_audit import inspect
from zipfile import ZipFile
from controls5 import fixtures as prior_fixtures


def summary(base,live=False):
    coverage={}
    for prev in [False,True]:
        report=OLD if prev else REPORT
        scores=read(report/'fresh.json')['decisions']
        checks=read(report/'advisory.json')['records']
        if prev:
            old_tasks=rows(PREV/'briefs.jsonl')
            oracle=read(PREV/'private.json')
            controls={t['id']:(t,prior_fixtures(t,oracle[t['id']])[0]) for t in old_tasks if t['id'] in checks}
            with ZipFile(ROOT/'exports/v4-round5-local-evidence.zip') as z:
                inputs={k:json.loads(z.read(f'fresh/{k}.answer.json')) for k in checks}
        else:
            controls={t['id']:(t,c) for t,_,c in cases()}
            inputs={k:read(base/'fresh'/(k+'.answer.json')) for k in checks}
        out=base/'diagnostics'/report.name
        if live:out.mkdir(parents=True,exist_ok=True)
        alerts={}
        missed=[]
        false=[]
        flagged_controls=[]
        for k,item in checks.items():
            task,good=controls[k]
            answer=inputs[k]
            require(digest(answer)==scores[k]['answer']==item['submission'] and sha(good.encode())==item['source'],k)
            path=out/(k+'.json')
            lock=digest([task['prompt'],item['contract'],good,answer['text']])
            if live and not path.exists():
                test=lambda text:inspect(task['prompt'],text,item['contract'])
                put(path,dict(lock=lock,issues=test(answer['text']),control=test(good)))
                print(report.name,k,flush=True)
            result=read(path)
            require(result['lock']==lock,k+' diagnostic inputs')
            detected=bool(result['issues'])
            if detected and not item['issues']:alerts[k]=result['issues']
            if result['control']:flagged_controls.append(k)
            if scores[k]['passed'] and detected:false.append(k)
            if not scores[k]['passed'] and not detected:missed.append(k)
        coverage['previous' if prev else 'fresh']=dict(additional=alerts,missed=missed,alerts_on_passes=false,
            controls_flagged=flagged_controls,examined=len(checks),failures=sum(not scores[k]['passed'] for k in checks))
    return dict(post_hoc=True,contributes_to_score=False,results=coverage,
                source=filehash(ROOT/'runtime/v4_round6/contract_audit.py'))


if __name__=='__main__':
    d=summary(Path(sys.argv[1]),'--save' in sys.argv)
    print(d['results'])
    if '--save' in sys.argv:put(REPORT/'diagnostic-review.json',d)
