"""Fresh matched evaluation. Recompute all prompt IDs, token decodes, grades and frame metrics."""
from pilot import *
from browser import grade
def consume(worker):
    todo=[(m,t) for t in panel() for m in ARMS]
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
    receipt=read(RUN/'fit.json')
    need(receipt['adapter']==stamp(RUN/'pilot.safetensors') and receipt['training']==spec['training']
           and receipt['plan']==digest(spec) and receipt['script']==stamp(HERE/'tune.py'),'checkpoint')
    result={}
    for m,adapter in zip(ARMS,[None,spec['prior'],receipt['adapter']],strict=True):
        folder=RUN/m
        done=read(folder/'done.json')
        need(done['adapter']==adapter and done['plan']==digest(spec),'generation')
        scores={}
        for t in panel():
            k=t['id']
            a=read(folder/(k+'.answer.json'))
            need(a['mode']==m and a['id']==k and digest(encode(tok,t))==a['request'] and
                tok.decode(a['seq'])==a['text'] and sha(a['text'].encode())==a['hash'] and
                len(a['seq'])==a['tokens']<=CAP and a['finish'] in ('stop','length') and
                (a['tokens']==CAP)==(a['finish']=='length'),'token binding')
            g=grade(t,a['text'],folder,run=False)
            scores[k]=dict(**g,track=t['track'],response=digest(a),tokens=a['tokens'],finish=a['finish'])
        for suffix in ['.answer.json','.grade.json']:
            need({x.name.removesuffix(suffix) for x in folder.glob('*'+suffix)}==set(scores),'partial panel')
        summary={k:sum(s[k] for s in scores.values()) for k in ('passed','frames','runs','tokens')}
        summary.update({k:sum(s['track']==k and s['passed'] for s in scores.values()) for k in ('motion','3d')})
        summary['cutoffs']=sum(s['finish']=='length' for s in scores.values())
        result[m]=dict(scores=scores,summary=summary,adapter=adapter)
        print(m,summary)
    return dict(plan=digest(spec),fit=stamp(RUN/'fit.json'),results=result)
if __name__=='__main__':
    if sys.argv[1:2]==['worker']:consume(int(sys.argv[2]))
    else:
        report=summary()
        if sys.argv[1:]==['record']:save(RUN/'scores.json',report)
        need(report==read(RUN/'scores.json'),'score changed')

