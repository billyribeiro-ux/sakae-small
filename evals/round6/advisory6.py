"""Evaluate the existing local diagnostic separately from generation. It never sees the oracle."""
from base6 import *
from controls6 import fixtures
sys.path[:0]=[str(PREV.parent/'round4'),str(ROOT/'runtime/v4_round6')]
import diagnostics
from edge_checks import check
import time


def cases():
    specs=read(HERE/'private.json')
    for t in panel('fresh'):
        name=diagnostics.contract(t)
        if name:
            good,_=fixtures(t,specs[t['id']])
            yield t,name,good


def summary(base):
    grades=read(REPORT/'fresh.json')['decisions']
    records={}
    for t,name,good in cases():
        k=t['id']
        d=read(base/'precheck'/(k+'.json'))
        require(d['submission']==grades[k]['answer'] and d['contract']==name and d['source']==sha(good.encode()),k)
        records[k]=d
    require(len(records)==36,'advisory coverage')
    return dict(only_advisory=True,used_for_inference=False,records=records,
        extension=filehash(ROOT/"runtime/v4_round6/edge_checks.py"),checker={n:filehash(ROOT/'runtime/v4_local'/n) for n in ('precheck.py','contract.py','offline.cjs','feedback.py')},
        caught=[k for k,d in records.items() if d['issues'] and not grades[k]['passed']],
        missed=[k for k,d in records.items() if not d['issues'] and not grades[k]['passed']],
        pass_alerts=[k for k,d in records.items() if d['issues'] and grades[k]['passed']],
        control_alerts=[k for k,d in records.items() if d['control']])


def run(base):
    out=base/'precheck'
    out.mkdir(exist_ok=True)
    end=time.monotonic()+7200
    for t,mode,good in cases():
        k=t['id']
        pos=out/(k+'.control.json')
        if not pos.exists():
            put(pos,dict(control=check(good,mode,t['prompt']),source=sha(good.encode()),contract=mode))
            print('control',k,len(read(pos)['control']),flush=True)
    while time.monotonic()<end:
        for t,mode,good in cases():
            k=t['id']
            p=out/(k+'.json')
            source=base/'fresh'/(k+'.answer.json')
            if p.exists() or not source.exists():continue
            a=read(source)
            issues=check(a['text'],mode,t['prompt'])
            put(p,dict(read(out/(k+'.control.json')),submission=digest(a),issues=issues))
            print(k,len(issues),flush=True)
        if (REPORT/'fresh.json').is_file() and all((out/(t['id']+'.json')).exists() for t,_,_ in cases()):
            doc=summary(base)
            put(REPORT/'advisory.json',doc)
            print({k:len(doc[k]) for k in ('caught','missed','pass_alerts','control_alerts')})
            return
        time.sleep(4)
    raise TimeoutError('missing transcript')


if __name__=='__main__':run(Path(sys.argv[1]))
