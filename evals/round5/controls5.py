"""Pre-run controls for both signs of all 38 decisions."""
from shared import *
from score5 import judge
import checks


def fixtures(t,o):
    if 'component' in o:
        from visual5 import pair
        return pair(t['id'],t['track'],o)
    if t['id']=='framesec':
        value=dict(verdict='FAIL',escalation_reason=None,findings=[dict(file=o['file'],evidence='Math.round')],
            patches=[dict(file=o['file'],search='Math.round',replace='Math.floor')],
            regression_test_patch='if(seconds(23,24)!==0)throw Error("partial")')
        return json.dumps(value),json.dumps(dict(value,regression_test_patch='void seconds(23,24)'))
    return checks.fixtures(t,o)


def run(base,group):
    out=base/'controls'
    out.mkdir(exist_ok=True)
    truth=read(HERE/'private.json')
    records=[]
    for t in panel('fresh'):
        if t['track'] not in checks.GROUPS[group]:continue
        k=t['id']
        for ok,text in zip([True,False],fixtures(t,truth[k]),strict=True):
            g=judge(t,text,truth[k],out/str(ok),True)
            print(k,ok,g['passed'],g['reason'][:110],flush=True)
            records.append(dict(id=k,expected=ok,source=sha(text.encode()),grade=g))
    save(out/(group+'.json'),records)
    require(records and all(r['grade']['passed'] is r['expected'] for r in records),'control mismatch')


if __name__=='__main__':
    for group in sys.argv[2:]:run(Path(sys.argv[1]),group)

