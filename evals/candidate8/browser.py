"""Offline visual scorer. Keep hashes, measurements and raw decisions independently reproducible."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import subprocess,json,hashlib,re,sys,os
from PIL import Image,ImageChops
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
REPORT=ROOT/'reports/candidate8'
WEB=HERE/'web.cjs'
def read(f):return json.loads(f.read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def stamp(p):return sha(p.read_bytes())
def digest(d):return sha(json.dumps(d,sort_keys=True,ensure_ascii=False,allow_nan=False).encode())
def need(ok,msg):
    if not ok:raise ValueError(str(msg))
def save(f,d):
    f.parent.mkdir(parents=True,exist_ok=True)
    with f.open('x') as stream:json.dump(d,stream,indent=2,ensure_ascii=False,allow_nan=False);stream.write('\n')

def decode(text,tag):
    block=re.fullmatch(r'\s*\x60{3}'+tag+r'[ \t]*\n(.*?)\x60{3}\s*',text,re.S)
    return block.group(1) if block and text.count(chr(96)*3)==2 else None

def pixels(a,b):
    if a.size!=b.size:return 1.
    diff=ImageChops.difference(a,b)
    r,g,b=diff.split()
    hist=ImageChops.lighter(r,ImageChops.lighter(g,b)).histogram()
    return sum(hist[24:])/sum(hist)
def decision(job,doc):
    art=job['track'] in ('motion','3d')
    runs=doc.get('runs',[])
    issues=[]
    def expect(ok,tag):
        if not ok:issues.append(tag)
    if doc.get('compile'):issues.append('compile '+doc['compile'][:100])
    issues.extend(doc.get('warnings',[]))
    checks=[]
    engines=['chromium'] if job['quick'] or job['track']=='3d' else ['chromium','firefox','webkit']
    view=[(360,False),(360,True)] if job['quick'] else [(360,False),(1280,False),(360,True)]
    expect([(r['name'],r['width'],r['reduced']) for r in runs]==[(n,w,s) for n in engines for w,s in view],'browser coverage')
    count=0
    for r in runs:
        issues.extend(r['errors']+r['issues'])
        expect(not r['network'],'external request')
        frames={}
        for k,v in r['frames'].items():
            path=Path(job['folder'])/v['file']
            need(path.parent==Path(job['folder']) and stamp(path)==v['sha256'],'image integrity')
            with Image.open(path) as im:frames[k]=im.convert('RGB')
            count+=1
        expect('initial' in frames and 'end' in frames,'missing frames')
        if r['name']=='chromium' and not r['reduced']:
            expect(set(r.get('audits',{}))=={'initial','end' if art else 'open' if job['track']=='layout' else 'updated'},'missing active audit')
        if not art:continue
        keys={'initial','end','back'}|({'early'} if r['reduced'] else {'mid','returning','recovered'})
        if not keys<=frames.keys():issues.append('motion coverage');continue
        expect(len({im.size for im in frames.values()})==1,'unstable crop')
        def diff(a,b):return pixels(frames[a],frames[b])
        delta=diff('initial','end')
        measure={'travel':delta,'drift':diff('initial','back')}
        expect(delta>=.0015,'static artwork')
        tolerance=max(.0006,delta*.045)
        expect(measure['drift']<=tolerance,'return drift')
        if r['reduced']:
            measure['snap']=diff('early','end')
            expect(measure['snap']<=tolerance,'late reduced motion')
        else:
            for key in ('mid','returning'):
                measure[key]=min(diff(key,'initial'),diff(key,'end'))
                expect(measure[key]>=max(.0003,delta*.015),key+' no intermediate frame')
            measure['recovery']=diff('end','recovered')
            expect(measure['recovery']<=tolerance,'interruption drift')
        checks.append(measure)
    return dict(passed=not issues,issues=list(dict.fromkeys(issues)),frames=count,runs=len(runs),metrics=checks)

def grade(item,text,folder,quick=False,run=True):
    key,track,oracle=item['id'],item['track'],item['oracle']
    need(re.fullmatch('[a-z0-9_-]+',key),'id')
    src=decode(text,'svelte' if track=='svelte' else 'html')
    job=dict(id=key,track=track,oracle=oracle,source=src,quick=quick,folder=str(folder/'frames'))
    binding=digest([item,sha(text.encode()),quick,stamp(WEB),stamp(Path(__file__))])
    target=folder/(key+'.grade.json')
    if run and not target.exists():
        Path(job['folder']).mkdir(parents=True,exist_ok=True)
        doc={}
        if src:
            proc=subprocess.run(['node',WEB],input=json.dumps(job),text=True,capture_output=True,timeout=150)
            need(proc.returncode==0,proc.stderr[:400])
            doc=json.loads(proc.stdout)
        save(target,dict(binding=binding,doc=doc))
    record=read(target)
    need(record['binding']==binding,key+' drift')
    result=decision(job,record['doc']) if src else dict(passed=False,issues=['incomplete or missing fence'],frames=0,runs=0,metrics=[])
    result['grade_hash']=stamp(target)
    return result

def wrap(s,tag='html'):
    return chr(96)*3+tag+'\n'+s.rstrip()+'\n'+chr(96)*3

def regress():
    prior=ROOT/'reports/investigation7/pilot'
    def old(mode,key):
        root=prior/mode
        row=next(r for r in read(prior/('transfer.json' if 'transfer' in mode else 'briefs.json')) if r[0]==key)
        return dict(id=key,track=row[1],oracle=dict(title=row[2],button=row[3],output=row[4],**row[5])),read(root/(key+'.answer.json'))['text']
    cases=[]
    fox,code=old('transfer/combined','fox')
    cases.append((fox,code,'open color-contrast'))
    plant,code=old('before','florist')
    cases.append((plant,code,'dismiss'))
    poster,code=old('combined','loft')
    cases.append((poster,code,None))
    pasta,code=old('combined','pasta')
    pasta['oracle']['bounds']=['1 guest · 90 g','8 guests · 720 g']
    cases.append((pasta,code,'boundary 1 guest · 90 g'))
    test=dict(id='split',track='svelte',oracle=dict(title='Counter',button='Raise +',output='Two jars',initial='One jar',undo='Drop'))
    cases.append((test,wrap("""<script>let n=$state(false)</script>
<h1>Counter</h1><output><span>{n?'Two':'One'}</span> <span>{n?'jars':'jar'}</span></output>
<button onclick={()=>n=true}>Raise +</button><button onclick={()=>n=false}>Drop</button>""",'svelte'),None))
    def check(case):
        item,text,issue=case
        r=grade(item,text,REPORT/'regress',quick=True)
        print(item['id'],r['issues'],flush=True)
        need((r['passed'] if issue is None else issue in r['issues']) and 'control missing' not in r['issues'],item['id'])
        return r
    with ThreadPoolExecutor(3) as pool:list(pool.map(check,cases))
if __name__=='__main__':regress()
