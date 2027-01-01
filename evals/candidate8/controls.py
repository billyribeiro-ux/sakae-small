from lessons import *
from scenes import vectors,solids

def evaluate(item,negative,live):
    source=item['bad' if negative else 'good']
    r=grade({k:item[k] for k in ('id','track','oracle','prompt')},source,REPORT/'controls'/('reject' if negative else 'accept'),negative,live)
    valid=(not r['passed'] and any(item['reason'] in x for x in r['issues'])) if negative else r['passed']
    if live:print(item['id'],negative,valid,r['issues'][:4],flush=True)
    if not live:need(valid,(item['id'],negative,r['issues']))
    return dict(source=sha(source.encode()),valid=valid,**r)
def verify(live=False,track='all',workers=4):
    cases=[page(t,n,*row) for t,items in [('motion',vectors),('3d',solids)] if track in ('all',t) for n,row in enumerate(items)]
    jobs=[(item,neg,live) for item in cases for neg in (False,True)]
    with ThreadPoolExecutor(workers) as pool:
        res=list(pool.map(lambda t:evaluate(*t),jobs))
    need(all(x['valid'] for x in res),'mismatch')
    stats={k:sum(x[k] for x in res) for k in ('runs','frames')}
    print(stats)
    return dict(stats=stats,controls={r['id']:res[i*2:i*2+2] for i,r in enumerate(cases)},web=stamp(WEB),grader=stamp(HERE/'browser.py'),lessons=digest(cases))
if __name__=='__main__':
    if len(sys.argv)>1:verify(True,sys.argv[1],int(sys.argv[2]))
    else:
        report=verify()
        dest=REPORT/'controls.json'
        if not dest.exists():save(dest,report)
        need(read(dest)==report,'controls drift')
