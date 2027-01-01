"""Test public contract checks on preserved answers and positives. No changes to model scores."""
from experiment import *
from checks import fixtures
sys.path.insert(0,str(HERE))
import diagnostics
from contract import check
from extra import supplement


def scan(base):
    evidence={}
    for t in rows(HERE/'briefs.jsonl'):
        k=t['id']
        mode=diagnostics.contract(t)
        if mode is None:continue
        good,_=fixtures(t,read(HERE/'private.json')[k])
        item=read(base/'fresh'/(k+'.answer.json'))
        evidence[k]=dict(contract=mode,control=check(good,mode,t['prompt']),source=sha(good.encode()),
                         submission=digest(item),issues=check(item['text'],mode,t['prompt']))
        print(k,len(evidence[k]['control']),len(evidence[k]['issues']),flush=True)
    more={}
    for item in supplement(base)[0]:
        k=item['topic']
        mode='svelte' if item['pillar']=='svelte5' else 'wasm32' if 'wasm-bindgen' in item['messages'][0]['content'] else 'rust'
        more[k]=check(item['messages'][1]['content'],mode,item['messages'][0]['content'])
    report=summary(evidence,more)
    print({k:len(report[k]) for k in ['flagged_failures','misses','pass_alerts','control_alerts','practice_alerts']},flush=True)
    put(RESULTS/'public_contracts.json',report)


def summary(evidence,practice):
    scores=read(RESULTS/'scores.json')['decisions']
    old=read(RESULTS/'diagnostics.json')['records']
    require(set(old)==set(evidence) and len(practice)==13,'coverage')
    for k,d in evidence.items():
        for field in ('source','contract','submission'):require(old[k][field]==d[field],k+' input mismatch')
    return dict(post_hoc=True,advisory_only=True,records=evidence,practice=practice,
        flagged_failures=[k for k,d in evidence.items() if d['issues'] and not scores[k]['passed']],
        misses=[k for k,d in evidence.items() if not d['issues'] and not scores[k]['passed']],
        pass_alerts=[k for k,d in evidence.items() if d['issues'] and scores[k]['passed']],
        control_alerts=[k for k,d in evidence.items() if d['control']],
        practice_alerts=[k for k,v in practice.items() if v])


if __name__=='__main__':scan(Path(sys.argv[1]))
