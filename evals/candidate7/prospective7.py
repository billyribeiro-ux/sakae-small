"""New seed on the same training-bank exercise. Controls are reported separately."""
import sys
import local7 as fix
import rust_prefix as initial
import feedback7,policy7
from local7 import ROOT,read,put,require,wire,cases,filehash,digest,Path

BASE=ROOT/'reports/candidate7'
FOLDER=BASE/'prospective'
initial.OUT=FOLDER/'initial'
initial.SEED=20270204
initial.ARMS={'existing':''}
fix.SEED=20270206
fix.OUT=FOLDER/'retries'
fix.retry7=feedback7

def originals():
    for kind,task in cases().items():
        for i in range(8):
            k=f'{kind}-existing-{i}'
            yield k,task,read(initial.OUT/(k+'.answer.json')),read(initial.OUT/(k+'.grade.json'))
    # Two difficult existing drafts as a separate stress test. Only initial drafts
    # are eligible. Neither revised answers nor the grader's private tests enter the request.
    for kind,seed in [('build',20270125),('bug_fix',20270129)]:
        src=BASE/'confirm'/str(seed)
        key=kind+'-existing-3'
        a=read(src/(key+'.answer.json'))
        g=read(src/(key+'.grade.json'))
        require(not g['passed'] and g['id']==wire.digest(wire.payload(cases()[kind],a['text'])),'invalid stressor')
        for i in range(8):
            yield f'stress-{kind}-{i}',cases()[kind],a,g

prior=fix.plan
def plan():
    return dict(prior(),driver=filehash(Path(__file__)),policy=filehash(Path(feedback7.__file__)),
                previous=filehash(Path(policy7.__file__)),initial=filehash(initial.OUT/'scores.json'))
fix.plan=plan
fix.originals=originals

def score(live):
    spec=plan()
    require(spec==read(fix.OUT/'plan.json') and read(fix.OUT/'done.json')['spec']==digest(spec),'stale plan')
    if live:
        from mlx_lm.tokenizer_utils import load
        tok=load(fix.RAW/'model')
    result={}
    for k,t,a,g in originals():
        record=result.setdefault(k.rsplit('-',1)[0],dict(first=0,after=0,draws=[]))
        record['first']+=g['passed']
        req=spec['inputs'][k]
        if req['retry']:
            new=read(fix.OUT/(k+'.answer.json'))
            require(new['key']==k and new['request']==digest(req) and new['response']==fix.sha(new['text'].encode()) and
                    0<new['tokens']==len(new['seq'])<=fix.LIMIT,'unbound draft')
            file=fix.OUT/(k+'.grade.json')
            payload=wire.payload(t,new['text'])
            if live:
                require(tok.decode(new['seq'])==new['text'] and digest(fix.rl.rollout_prompt(tok,req['retry'],2048))==new['prompt'],'tokens')
                if not file.exists():put(file,wire.evaluate(spec['image'],payload))
            g=read(file)
            wire.valid_reply(g)
            require(wire.digest(payload)==g['id'],'unbound grade')
        record['after']+=g['passed']
        record['draws'].append(dict(key=k,grade=digest(g),passed=g['passed']))
    require(len(result)==4 and all(len(x['draws'])==8 for x in result.values()),'coverage')
    if live:put(fix.OUT/'scores.json',result)
    require(result==read(fix.OUT/'scores.json'),'score drift')
    print({k:(r['first'],r['after']) for k,r in result.items()})

if __name__=='__main__':
    live=sys.argv[1:]==['--run']
    if live:
        FOLDER.mkdir(exist_ok=False)
        put(FOLDER/'settings.json',dict(seed=initial.SEED,feedback_seed=fix.SEED,driver=filehash(Path(__file__)),
                policy=filehash(Path(feedback7.__file__)),prior=filehash(Path(policy7.__file__))))
        initial.generate()
    require(read(FOLDER/'settings.json')==dict(seed=initial.SEED,feedback_seed=fix.SEED,driver=filehash(Path(__file__)),
                policy=filehash(Path(feedback7.__file__)),prior=filehash(Path(policy7.__file__))), 'protocol')
    initial.measure(live)
    if live:fix.generate()
    score(live)
