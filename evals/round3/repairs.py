"""Replay every miss under its original scorer. Never admit corrections to the panel."""
import json
import sys
from pathlib import Path
from zipfile import ZipFile
from collections import Counter

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BLIND=HERE.parent/'blind'
STACK=HERE.parent/'stackprobe'
DEST=ROOT/'reports/round3'
sys.path[:0]=[str(BLIND),str(STACK),str(HERE.parent/'firstpass')]
import checks,probe,visual
from infer import sha,digest
from report import require,verify_frames
from v4_firstpass_gate import REPORT

GROUPS={'rust_build':'native','rust_repair':'native','wasm32':'native','ts_repair':'web','shipping':'web',
        '3d':'scene','layout':'dialog','motion':'animation','svelte':'component','review':'review','component':'project'}
SUFFIX={'native':'rs','web':'json','scene':'html','animation':'html','dialog':'html','component':'svelte','review':'json','project':'svelte'}
EXTRA='const a=[[1,2]],b=m.move(a,4,3);return b!==a && b.length===1 && b[0]===a[0]'

def read(f):
    return json.loads(f.read_bytes())


def cases():
    archive=ROOT/'exports/v4-blind-local-evidence.zip'
    require(sha(archive.read_bytes())=='ef4cb8b980baa49bb7b4d4a19fcdd55cd5238788644699de3aebb19c4608789c','archive')
    items={}
    with ZipFile(archive) as z:
        manifest=json.loads(z.read('index.json'))
        for k,v in manifest.items():
            if k.startswith(('sources/evals/blind/','sources/evals/firstpass/','sources/evals/stackprobe/')):
                require(sha((ROOT/k.removeprefix('sources/')).read_bytes())==v,k)
        for study,src in [('blind',BLIND),('stack',STACK)]:
            tasks={r['id']:r for r in map(json.loads,(src/'briefs.jsonl').read_bytes().splitlines())}
            answers=list(map(json.loads,z.read(study+'/fresh.jsonl').splitlines()))
            grades=(json.loads(z.read('stack/grades.json')) if study=='stack' else
                    list(map(json.loads,z.read('blind/scored.jsonl').splitlines())))
            for a,g in zip(answers,grades,strict=True):
                k=a['id']
                task=tasks[k]
                require(k==g['id'] and a['response']==sha(a['text'].encode()) and g['submission']==digest(a)
                        and a['task']==digest(task),'prior submission')
                if g['grade']['passed'] and k!='immutable':
                    continue
                group=GROUPS[task['track']]
                suffix='ts' if task['track']=='ts_repair' else SUFFIX[group]
                items[k]=(task,a,group,DEST/'repairs'/(k+'.'+suffix))
    require(len(items)==33,'coverage')
    return items


def evaluate(base,stage,group):
    require(stage in ('before','after') and group in SUFFIX,'arguments')
    out=base/'replay'/stage
    out.mkdir(parents=True,exist_ok=True)
    ref=checks.load()[1]
    data=[]
    for k,(task,attempt,batch,path) in cases().items():
        if batch!=group:continue
        src=attempt['text'] if stage=='before' else path.read_text()
        fmt={'.ts':'ts','.rs':'rust','.svelte':'svelte','.html':'html'}.get(path.suffix)
        raw='```'+fmt+'\n'+src+'\n```' if fmt and stage=='after' else src
        if group in ('review','project'):
            visual.HERE=STACK
            g=probe.grade(k,raw,out)
        else:
            g=checks.grade(task,raw,ref[k],out)
            if k=='immutable':
                g['missing_index']=checks.grade(task,raw,ref[k]|dict(test=EXTRA),out)
        ok=g['passed'] and g.get('missing_index',{'passed':True})['passed']
        print(k,stage,ok,g['reason'][:115],flush=True)
        data.append(dict(id=k,track=task['track'],source=sha(src.encode()),prior=attempt['response'],
                         passed=ok,grade=g))
    (out/(group+'.json')).write_text(json.dumps(data,indent=2)+'\n')
    require(data and all(row['passed'] is (stage=='after') for row in data),'unexpected outcomes')


def summarize(base,verify=False):
    summary={}
    totals={}
    for stage in ('before','after'):
        folder=base/'replay'/stage
        rows=[row for k in SUFFIX for row in read(folder/(k+'.json'))]
        index={r['id']:r for r in rows}
        frames=runs=0
        require(len(index)==len(rows)==33,stage)
        for key,(t,answer,group,file) in cases().items():
            r=index[key]
            g=r['grade']
            require(r['source']==(answer['response'] if stage=='before' else sha(file.read_bytes()))
                    and r['prior']==answer['response'] and r['track']==t['track'],key)
            ok=g['passed'] and g.get('missing_index',{'passed':True})['passed']
            require(ok is r['passed'] is (stage=='after'),key)
            for obs in g.get('runs',[]):
                frames+=verify_frames(obs['frames'],folder/'frames')
                runs+=1
            summary.setdefault(key,dict(file=str(file.relative_to(ROOT)),track=t['track'],
                panel='edge' if key=='immutable' else 'stack' if group in ('project','review') else 'blind'))
            summary[key][stage]=dict(sha256=r['source'],passed=ok,reason=g['reason'] if key!='immutable' else
                'missing index returns original array' if stage=='before' else 'both contracts passed')
        totals[stage]=dict(frames=frames,runs=runs)
    require({v['file'] for v in summary.values()}=={str(p.relative_to(ROOT)) for p in (DEST/'repairs').iterdir()},'unbound file')
    doc=dict(scope='Maintainer repairs excluded from scoring and training.',reproduced=33,corrected=33,
             coverage=Counter(r['panel'] for r in summary.values()),observations=totals,cases=summary)
    if verify:require(read(DEST/'repairs.json')==doc,'stale repair record')
    else:(DEST/'repairs.json').write_text(json.dumps(doc,indent=2)+'\n')
    print(totals,doc['coverage'])


if __name__=='__main__':
    if len(sys.argv)==2:summarize(Path(sys.argv[1]))
    else:evaluate(Path(sys.argv[1]),*sys.argv[2:])
