"""Produce an offline report. Raw HTML from full-page prompts is never executed by this viewer."""
from lessons import *
from skill8 import parse,compile_page
from base64 import b64encode
from assembly8 import inspect_answer
ARMS=['base','prior','current']
def playback(folder,k):
    source=folder/(k+'.grade.json')
    if not source.exists():return {}
    runs=read(source)['doc'].get('runs',[])
    collection={}
    for run in runs:
        if run['name']!='chromium' or run['width']!=360 or run['reduced']:continue
        for state,f in run['frames'].items():
            if state not in ('initial','mid','end','back'):continue
            file=folder/'frames'/f['file']
            need(file.parent==folder/'frames' and stamp(file)==f['sha256'],'image')
            collection[state]='data:image/png;base64,'+b64encode(file.read_bytes()).decode()
    return collection

def load_data():
    result={}
    notes=read(HERE/'review8.json')
    for group in ['confirm','pilot','agent','repair']:
        panel=read(HERE/({'confirm':'confirm8','pilot':'briefs'}.get(group,'transfer8')+'.json'))
        result[group]={}
        for m in ARMS:
            rows=[]
            if group=='pilot':scores=read(REPORT/'pilot/scores.json')['results'][m]['scores']
            elif group=='confirm':scores=read(REPORT/group/(m+'.results.json'))
            else:
                repair=read(REPORT/'repair'/(m+'.results.json'))
                scores=repair['first' if group=='agent' else 'final']
            for k,track,title,button,output,desc,*_ in panel:
                score=scores[k]
                source='agent' if group=='repair' and k not in repair['attempts'] else group
                folder=REPORT/source/m
                a=read(folder/(k+'.answer.json'))
                need(digest(a)==score['response' if group=='pilot' else 'output'],'answer')
                html=None
                if group!='pilot' and (folder/(k+'.html')).exists():
                    html=compile_page(parse(a['text'],track),track,title,button,output)
                    need(html==(folder/(k+'.html')).read_text(),'source binding')
                note=notes.get(source,{}).get(m,{}).get(k)
                if score['passed']:need(note,(m,k,'missing visual review'))
                rows.append(dict(id=k,track=track,title=title,description=desc,passed=score['passed'],issues=score['issues'],
                    original=score.get('original_pass',score['passed']),frames=playback(folder,k),note=note,
                    flags=inspect_answer(a['text'],track) if html else [],live=html,tokens=a['tokens'],source=source,answer=a['text']))
            result[group][m]=rows
    refs=[]
    for c in catalog():
        title=c['oracle']['title']
        html=decode(c['good'],'html')
        refs.append(dict(id=c['id'],track=c['track'],title=title,description=c['prompt'],passed=True,
            original=True,issues=[],live=html,frames=playback(REPORT/'controls/accept',c['id']),
            note='Paired negative rejected for “'+c['reason']+'”.',source=c['split'],answer=html))
    result['lessons']={'current':refs}
    return result

def report(data):
    d={}
    for key,models in data.items():
        for m,rows in models.items():
            d.setdefault(key,{})[m]=dict(count=len(rows),accepted=sum(r['passed'] for r in rows),
                interaction=sum(r['original'] for r in rows),motion=sum(r['passed'] and r['track']=='motion' for r in rows),
                three=sum(r['passed'] and r['track']=='3d' for r in rows),tokens=sum(r.get('tokens',0) for r in rows))
    return d

def bundle():
    code="""const path=require('node:path')
const esbuild=require(path.resolve('toolchains/v4/study/node_modules/.pnpm/esbuild@0.28.2/node_modules/esbuild'))
const res=esbuild.buildSync({entryPoints:[path.resolve('toolchains/v4/web/node_modules/three/build/three.module.js')],bundle:true,format:'iife',globalName:'THREE',minify:true,write:false,legalComments:'inline'})
process.stdout.write(res.outputFiles[0].text)"""
    three=subprocess.check_output(['node','-e',code],cwd=ROOT,text=True)
    gsap=(ROOT/'toolchains/v4/web/node_modules/gsap/dist/gsap.min.js').read_text()
    text=(HERE/'viewer8.html').read_text()
    data=load_data()
    payload=json.dumps(dict(data=data,stats=report(data),gsap=gsap,three=three),ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')
    return text.replace('/*PAYLOAD*/',payload)
if __name__=='__main__':
    data=load_data()
    scores=report(data)
    extra={key:{m:{r['id']:r['flags'] for r in rows} for m,rows in models.items()} for key,models in data.items() if key in ('confirm','agent','repair')}
    if sys.argv[1:]==['build'] and not (REPORT/'assembly.json').exists():save(REPORT/'assembly.json',extra)
    need(read(REPORT/'assembly.json')==extra,'assembly drift')
    if sys.argv[1:]==['build']:
        (REPORT/'index.html').write_text(bundle())
        if not (REPORT/'scores.json').exists():save(REPORT/'scores.json',scores)
    need(read(REPORT/'scores.json')==scores,'summary drift')
    for k,v in scores.items():print(k,[(m,x['accepted'],x['interaction']) for m,x in v.items()])
