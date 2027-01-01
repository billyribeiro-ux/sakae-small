"""Prospective Rust batches plus a separate synthetic callback-error control."""
import sys
import local7 as fix
import rust_prefix as initial
from local7 import ROOT,read,put,sha,require,wire,cases,filehash,digest
ROOT7=ROOT/'reports/candidate7/fresh'
ORIG=ROOT7/'initial'
SEEDED=ROOT7/'control'
initial.OUT=ORIG
initial.ARMS={'existing':''}
initial.SEED=20270121
fix.SEED=20270123
fix.OUT=ROOT7/'retries'

def control():
    # A previously passing output, with just the success value deleted.
    a=read(ROOT/'reports/rust-prefix/bug_fix-existing-1.answer.json')
    end='            Ok(())\n        });'
    require(a['text'].count(end)==1,'control edit')
    return a['text'].replace(end,'        });')

def originals():
    for kind in ['build','bug_fix']:
        t=cases()[kind]
        for i in range(8):
            k=f'{kind}-existing-{i}'
            yield k,t,read(ORIG/(k+'.answer.json')),read(ORIG/(k+'.grade.json'))
    text=control()
    t=cases()['bug_fix']
    g=read(SEEDED/'grade.json')
    require(not g['passed'] and 'E0271' in str(g['diagnostics']) and g['id']==wire.digest(wire.payload(t,text)), 'E0271 control')
    for i in range(8):yield 'induced-E0271-'+str(i),t,dict(text=text,index=i),g

base_plan=fix.plan
def plan():
    return dict(base_plan(),fresh=filehash(__file_path),initial=filehash(ORIG/'scores.json'),synthetic='induced-E0271')
__file_path=fix.Path(__file__)
fix.originals=originals
fix.plan=plan
if __name__=='__main__':
    live=sys.argv[1:]==['--run']
    if live:
        ROOT7.mkdir(exist_ok=False)
        SEEDED.mkdir()
        put(SEEDED/'grade.json',wire.evaluate(read(ROOT/'reports/v4_rust_coverage.json')['image'],wire.payload(cases()['bug_fix'],control())))
        print('Control',read(SEEDED/'grade.json')['reason'][:120],flush=True)
        list_of_errors=read(SEEDED/'grade.json')['diagnostics']
        require('E0271' in str(list_of_errors),'wrong control type')
        initial.generate()
    initial.measure(live)
    if live:fix.generate()
    spec=plan()
    out=fix.OUT
    require(read(out/'plan.json')==spec and read(out/'done.json')['spec']==digest(spec),'plan binding')
    if live:
        from mlx_lm.tokenizer_utils import load
        tok=load(fix.RAW/'model')
    results={}
    for k,t,a,g in originals():
        row=results.setdefault(k.rsplit('-',1)[0],dict(first=0,after=0,draws=[]))
        row['first']+=g['passed']
        request=spec['inputs'][k]
        if request['retry']:
            r=read(out/(k+'.answer.json'))
            require(r['key']==k and r['request']==digest(request) and r['response']==sha(r['text'].encode()) and
                    0<r['tokens']==len(r['seq'])<=fix.LIMIT,'generation binding')
            dst=out/(k+'.grade.json')
            payload=wire.payload(t,r['text'])
            if live:
                require(tok.decode(r['seq'])==r['text'] and digest(fix.rl.rollout_prompt(tok,request['retry'],2048))==r['prompt'],'decode')
                put(dst,wire.evaluate(spec['image'],payload))
            g=read(dst)
            wire.valid_reply(g)
            require(g['id']==wire.digest(payload),'grade binding')
        row['after']+=g['passed']
        row['draws'].append(dict(key=k,grade=digest(g),passed=g['passed']))
    require(len(results)==3 and all(len(v['draws'])==8 for v in results.values()),'group count')
    if live:put(out/'scores.json',results)
    require(read(out/'scores.json')==results,'score drift')
    print({k:(v['first'],v['after']) for k,v in results.items()})
