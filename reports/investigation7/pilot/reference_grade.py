"""Exploratory paired comparison, separate from the original predeclared pair."""
from grade import *
from reference import plan as ref_plan
MODES=['examples','combined']
def compute():
    spec=ref_plan()
    require(spec==read(HERE/'reference_plan.json'),'reference drift')
    fit=read(HERE/'fit.json')
    require(fit['adapter']==filehash(HERE/'pilot.safetensors'),'checkpoint drift')
    result={}
    for mode in MODES:
        done=read(HERE/mode/'done.json')
        require(done['plan']==digest(spec) and done['adapter']==(fit['adapter'] if mode=='combined' else None),'sampling')
        result[mode]={row[0]:grade(mode,row,False) for row in read(HERE/'briefs.json')}
    require(len(result['examples'])==8 and all(result['examples'][k]['prompt']==result['combined'][k]['prompt'] for k in result['examples']),'pairing')
    total={k:dict(passed=sum(r['passed'] for r in d.values()),runs=sum(r['runs'] for r in d.values()),
             frames=sum(r['frames'] for r in d.values()),tokens=sum(r['tokens'] for r in d.values())) for k,d in result.items()}
    print(total)
    return dict(scores=total,results=result,reference=digest(spec),grader=filehash(Path(__file__)))
if __name__=='__main__':
    if sys.argv[1:2]==['--run']:
        todo=[(m,r) for r in read(HERE/'briefs.json') for m in MODES][int(sys.argv[2])::3]
        deadline=time.monotonic()+850
        while todo:
            for m,r in todo.copy():
                if (HERE/m/(r[0]+'.answer.json')).exists():
                    grade(m,r,True)
                    todo.remove((m,r))
            require(time.monotonic()<deadline,'reference timeout')
            if todo:time.sleep(1)
    else:
        doc=compute()
        if sys.argv[1:]==['--record']:put(HERE/'reference_result.json',doc)
        require(doc==read(HERE/'reference_result.json'),'reference drift')
