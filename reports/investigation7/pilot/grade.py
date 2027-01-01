"""Apply the original offline Round 6 browser checks to untouched model responses."""
from sample import *
from score6 import judge,checks

def item(row):
    k,track,title,button,output,extra,prompt=row
    oracle=dict(title=title,button=button,output=output,component=track=='svelte',details=[],kind='toggle')
    oracle.update(extra)
    return dict(id='pilot_'+k,track=track,prompt=prompt),oracle

def grade(mode,row,live):
    task,o=item(row)
    folder=HERE/mode
    key=row[0]
    src=folder/(key+'.answer.json')
    target=folder/(key+'.grade.json')
    end=time.monotonic()+850
    while live and not src.exists() and time.monotonic()<end:time.sleep(2)
    a=read(src)
    require(a['id']==key and a['mode']==mode and a['hash']==sha(a['text'].encode()) and
          0<len(a['seq'])==a['tokens']<=CAP,'source drift')
    binding=digest([task,o,a])
    if live and not target.exists():
        g=judge(task,a['text'],o,folder,True)
        put(target,dict(binding=binding,grade=g))
    record=read(target)
    require(record['binding']==binding,'stale grade')
    g=record['grade']
    runs=g.get('runs',[])
    if g['passed']:
        require(g['reason']=='behavior_verified' and not g['warnings'] and len(runs)==(3 if row[1]=='3d' else 9)
                and not any(r['errors'] or r['issues'] or r['network'] for r in runs),'incomplete grade')
    frames=sum(checks.verify_frames(r['frames'],folder/'frames') for r in runs)
    print(mode,key,g['passed'],g['reason'][:115],frames,flush=True)
    return dict(passed=g['passed'],reason=g['reason'],frames=frames,runs=len(runs),warnings=g.get('warnings',[]),
                prompt=a['request'],tokens=a['tokens'],finish=a['finish'],output=a['hash'],grade=filehash(target))

def summary():
    spec=plan()
    require(read(HERE/'plan.json')==spec,'experiment drift')
    fit=read(HERE/'fit.json')
    require(fit['plan']==digest(spec) and fit['adapter']==filehash(HERE/'pilot.safetensors') and
            fit['script']==filehash(HERE/'fit.py') and fit['training']==digest([r for r in rows(NEW/'sft_train.jsonl') if r['id'] in spec['training_ids']]),'checkpoint')
    result={}
    for mode in ('before','after'):
        done=read(HERE/mode/'done.json')
        require(done['plan']==digest(spec) and done['adapter']==(fit['adapter'] if mode=='after' else None),'sampling')
        result[mode]={row[0]:grade(mode,row,False) for row in read(HERE/'briefs.json')}
    require(len(result['before'])==8 and all(result['before'][k]['prompt']==result['after'][k]['prompt'] for k in result['before']),'pairing')
    total={k:dict(passed=sum(r['passed'] for r in d.values()),runs=sum(r['runs'] for r in d.values()),
             frames=sum(r['frames'] for r in d.values()),tokens=sum(r['tokens'] for r in d.values())) for k,d in result.items()}
    print(total)
    return dict(scores=total,results=result,fit=filehash(HERE/'fit.json'),grader=filehash(Path(__file__)),
                harness=filehash(ROOT/'evals/round6/web.cjs'),changed=[k for k,v in result['before'].items() if v['output']!=result['after'][k]['output']])
if __name__=='__main__':
    if sys.argv[1:2]==['--run']:
        for mode in ['before','after']:
            for r in read(HERE/'briefs.json')[int(sys.argv[2])::3]:grade(mode,r,True)
    else:
        doc=summary()
        if sys.argv[1:]==['--record']:put(HERE/'result.json',doc)
        require(doc==read(HERE/'result.json'),'result drift')
