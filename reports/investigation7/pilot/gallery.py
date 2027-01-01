"""Build a fully offline visual report. Never execute code from an answer in this page."""
from pathlib import Path
import json,hashlib,base64,sys
transfer=sys.argv[1:]==["--transfer"]
folder="transfer/" if transfer else ""
root=Path(__file__).resolve().parent
read=lambda f:json.loads((root/f).read_bytes())
modes={'before':'Base','after':'Adapter','examples':'Project example','combined':'Adapter + example'}
docs=[read('result.json'),read('reference_result.json')]
if transfer:
    docs=[read('transfer_result.json')]
    modes={m:modes[m] for m in ('examples','combined')}
results={k:v for doc in docs for k,v in doc['results'].items()}
cases=[]
images={}
for key,track,title,button,output,extra,prompt in read('transfer.json' if transfer else 'briefs.json'):
    case=dict(key=key,track=track,title=title,prompt=prompt,results=[])
    for mode in modes:
        r=results[mode][key]
        ans=read(f'{folder}{mode}/{key}.answer.json')
        grade=read(f'{folder}{mode}/{key}.grade.json')['grade']
        assert hashlib.sha256(ans['text'].encode()).hexdigest()==r['output']
        assert grade['passed']==r['passed']
        shots={}
        for run in grade.get('runs',[]):
            if run['name']!='chromium':continue
            for label,frame in run['frames'].items():
                raw=(root/folder/mode/'frames'/frame['file']).read_bytes()
                h=hashlib.sha256(raw).hexdigest()
                assert h==frame['sha256']
                images[h]=base64.b64encode(raw).decode()
                shots[str(run['width'])+('r' if run['reduced'] else '')+'-'+label]=h
        case['results'].append(dict(mode=mode,label=modes[mode],shots=shots,text=ans['text'],passed=r['passed'],
            reason=r['reason'],finish=ans['finish'],tokens=ans['tokens'],runs=r['runs']))
    cases.append(case)
data=dict(cases=cases,images=images,scores=[dict(name=modes[m],passed=sum(r['passed'] for r in results[m].values()),
    length=sum(r['finish']=='length' for r in results[m].values())) for m in modes])
template=(root/'template.html').read_text()
if transfer:
    template=template.replace('What changed on screen?', 'Does the result carry over?').replace('Eight new briefs, four ways of answering.', 'Eight fresh briefs, with identical project guidance in both conditions.').replace('repeat(4,minmax(0,1fr))','repeat(2,minmax(0,1fr))').replace('max-width:1540px','max-width:1190px')
    a=template.index('The first pair used only')
    b=template.index('The local adapter tuned')
    template=template[:a]+('The project example column uses base Qwen with a short instruction and one verified example. The second column adds the frozen adapter. Both use one greedy attempt with thinking off and a 3,072-token cap. The prompts and scoring checks were fixed before these 16 answers.</p><p>')+template[b:]
    template=template.replace('Qwen visual pilot','Qwen follow-up')
(root/('followup.html' if transfer else 'index.html')).write_text(template.replace('__SEALED_DATA__',json.dumps(data,ensure_ascii=True,separators=(',',':')).replace('<',r'\u003c')))
print(len(images),'distinct Chromium screenshots,',len(cases),'cases')

