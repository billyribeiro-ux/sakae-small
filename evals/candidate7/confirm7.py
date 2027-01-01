"""Four prospectively fixed 8+8 repetitions. Never discard a bad batch."""
import sys
import local7 as fix
import rust_prefix as model
import policy7
from local7 import ROOT,read,put,require,filehash,digest
BASE=ROOT/'reports/candidate7/confirm'
SEEDS=(20270125,20270127,20270129,20270131)
model.ARMS={'existing':''}
fix.SEED=20270201
fix.OUT=BASE/'retries'
fix.retry7=policy7

def originals():
    for seed in SEEDS:
        for kind,task in model.cases().items():
            for i in range(8):
                stem=f'{kind}-existing-{i}'
                p=BASE/str(seed)
                yield f'{seed}-{stem}',task,read(p/(stem+'.answer.json')),read(p/(stem+'.grade.json'))

base_plan=fix.plan
def plan():
    return dict(base_plan(),wrapper=filehash(fix.Path(__file__)),policy=filehash(fix.Path(policy7.__file__)),
                initial=[filehash(BASE/str(s)/'scores.json') for s in SEEDS])
fix.plan=plan
fix.originals=originals
if __name__=='__main__':
    live=sys.argv[1:]==['--run']
    config=dict(seeds=list(SEEDS),retry_seed=fix.SEED,policy=filehash(fix.Path(policy7.__file__)),
                wrapper=filehash(fix.Path(__file__)),group=8,arms=model.ARMS,retries=1)
    if live and not BASE.exists():
        BASE.mkdir()
        put(BASE/'settings.json',config)
    require(config==read(BASE/'settings.json'),'changed protocol')
    for seed in SEEDS:
        model.SEED=seed
        model.OUT=BASE/str(seed)
        if live and not model.OUT.exists():model.generate()
        model.measure(live)
    if any(not g['passed'] for _,_,_,g in originals()):
        if live and not fix.OUT.exists():fix.generate()
        fix.score(live)
    else:print('All 64 first draws passed')
