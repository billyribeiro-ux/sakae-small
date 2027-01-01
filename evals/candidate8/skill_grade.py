"""Fresh matched evaluation. Recompute all prompt IDs, token decodes, grades and frame metrics."""
from agent8 import *
from browser import grade as judge
def grade(t,text,folder,run=True):
    try:spec=parse(text,t['track'])
    except (ValueError,TypeError,RecursionError,OverflowError) as e:
        return dict(passed=False,frames=0,runs=0,issues=['format '+str(e)[:95]],metrics=[])
    o=t['oracle']
    source=compile_page(spec,t['track'],o['title'],o['button'],o['output'])
    dest=folder/(t['id']+'.html')
    if run and not dest.exists():dest.write_text(source)
    need(dest.read_text()==source,'changed model scene')
    report=judge(t,wrap(source),folder,run=run)
    report['direction']=direction(spec,t['axis'])
    if not report['direction']:
        report['passed']=False
        report['issues'].append('requested direction or angle')
    return report
def consume(worker):
    todo=[(m,t) for t in panel2() for m in ARMS]
    todo=todo[worker::4]
    end=time.monotonic()+1400
    while todo:
        for m,t in todo.copy():
            f=RUN/m/(t['id']+'.answer.json')
            if not f.exists():continue
            src=read(f)
            need(sha(src['text'].encode())==src['hash'],'source')
            r=grade(t,src['text'],RUN/m)
            print(m,t['id'],r['passed'],r['issues'][:3],flush=True)
            todo.remove((m,t))
        need(time.monotonic()<end,'incomplete generation')
        if todo:time.sleep(1)
def summary():
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(MODEL,local_files_only=True)
    spec=plan()
    need(read(RUN/'plan.json')==spec,'plan')
    receipt=read(TRAIN/'fit.json')
    need(receipt['adapter']==stamp(TRAIN/'pilot.safetensors') and receipt['training']==training_plan()['training']
           and receipt['plan']==digest(training_plan()) and receipt['script']==stamp(HERE/'tune.py'),'checkpoint')
    result={}
    for m,adapter in zip(ARMS,[None,training_plan()['prior'],receipt['adapter']],strict=True):
        folder=RUN/m
        done=read(folder/'done.json')
        need(done['adapter']==adapter and done['plan']==digest(spec),'generation')
        scores={}
        for t in panel2():
            k=t['id']
            a=read(folder/(k+'.answer.json'))
            need(a['mode']==m and a['id']==k and digest(encode(tok,t))==a['request'] and
                tok.decode(a['seq'])==a['text'] and sha(a['text'].encode())==a['hash'] and
                len(a['seq'])==a['tokens']<=CAP and a['finish'] in ('stop','length') and
                (a['tokens']==CAP)==(a['finish']=='length'),'token binding')
            g=grade(t,a['text'],folder,run=False)
            scores[k]=dict(**g,track=t['track'],response=digest(a),tokens=a['tokens'],finish=a['finish'])
        for suffix in ['.answer.json','.grade.json']:
            expected=set(scores) if suffix=='.answer.json' else {k for k,s in scores.items() if 'grade_hash' in s}
            need({x.name.removesuffix(suffix) for x in folder.glob('*'+suffix)}==expected,'partial panel')
        summary={k:sum(s[k] for s in scores.values()) for k in ('passed','frames','runs','tokens')}
        summary.update({k:sum(s['track']==k and s['passed'] for s in scores.values()) for k in ('motion','3d')})
        summary['cutoffs']=sum(s['finish']=='length' for s in scores.values())
        result[m]=dict(scores=scores,summary=summary,adapter=adapter)
        print(m,summary)
    return dict(plan=digest(spec),fit=stamp(TRAIN/'fit.json'),results=result)
if __name__=='__main__':
    if sys.argv[1:2]==['worker']:consume(int(sys.argv[2]))
    else:
        report=summary()
        if sys.argv[1:]==['record']:save(RUN/'scores.json',report)
        need(report==read(RUN/'scores.json'),'score changed')

