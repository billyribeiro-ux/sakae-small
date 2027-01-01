"""Behavior and rendered-frame checks. Model text is never executed as a Node script."""
from pathlib import Path
import json
import re
import subprocess
import tempfile
from PIL import Image
from infer import HERE,ROOT,sha

WEB=ROOT/'toolchains/v4/web'


def delta(folder,left,right):
    import numpy as np
    def rgb(frame):
        path=folder/frame['file']
        if sha(path.read_bytes())!=frame['sha256']:
            raise ValueError('frame hash mismatch')
        with Image.open(path) as img:
            return np.asarray(img.convert('RGB'),dtype=np.int16)
    return round(float((abs(rgb(left)-rgb(right)).max(axis=2)>12).mean()),6)


def fail(reason):
    return dict(passed=False,reason=reason)


def browser(t,raw,o,folder):
    track=t['track']
    text=raw.strip()
    block=re.fullmatch(r'```([^\n]*)\n(.*?)```',text,re.S)
    if block:
        text=block[2].strip()
    if track=='shipping':
        try:
            result=json.loads(text)
        except ValueError:
            return fail('invalid JSON')
        if (not isinstance(result,dict) or result.get('verdict')!=o['expected']
                or 'replacement' not in result):
            return fail('wrong release decision or missing replacement')
        patch=result['replacement']
        if o['expected']=='PASS':
            if patch is not None:
                return fail('changed clean file')
            text=o['source']
        else:
            if not isinstance(patch,str) or patch.strip()==o['source'].strip():
                return fail('no effective repair')
            text=patch
    elif '```' in text:
        return fail('expected one file')
    if not text:
        return fail('empty answer')
    if track in ('ts_repair','shipping'):
        with tempfile.TemporaryDirectory() as tmp:
            fp=Path(tmp)/'index.ts'
            fp.write_text(text)
            res=subprocess.run([str(WEB/'node_modules/.bin/tsc'),'--strict','--noEmit','--noResolve','--skipLibCheck',
                                '--target','ES2022','--module','ESNext',str(fp)],cwd=tmp,capture_output=True,text=True,timeout=20)
            if res.returncode:
                return fail('typecheck: '+(res.stdout+res.stderr)[:220])
    frames=folder/'frames'
    frames.mkdir(parents=True,exist_ok=True)
    job=dict(source=text,oracle=o,id=t['id'],track=track,folder=str(frames.resolve()))
    p=subprocess.run(['node',str(HERE/'web.cjs')],input=json.dumps(job),text=True,capture_output=True,timeout=155)
    if p.returncode:
        raise RuntimeError('browser harness: '+p.stderr[-900:])
    doc=json.loads(p.stdout)
    if doc.get('compile'):
        return fail('compile: '+doc['compile'])
    runs=doc['runs']
    expected=1 if track in ('ts_repair','shipping') else 3 if track=='3d' else 9
    if len(runs)!=expected:
        raise RuntimeError('missing browser observations')
    problems=list(doc['warnings'])
    for row in runs:
        f=row['frames']
        if row['network']:
            problems.append('external request')
        problems.extend(row['errors'])
        if track in ('3d','motion') and not row['issues']:
            scroll=o.get('kind')=='scroll'
            a='start' if scroll else 'initial'
            pairs=[(a,'end','change'),(a,'back','drift')]
            if scroll or not row['reduced']:
                mid='half' if scroll else 'mid'
                pairs.extend([(a,mid,'progress'),(mid,'end','remaining')])
            else:
                pairs.append(('early','end','settling'))
            if 'recovered' in f:
                pairs.append(('end','recovered','interruption'))
            row['pixel_change']={}
            for u,v,label in pairs:
                fraction=delta(frames,f[u],f[v])
                row['pixel_change'][label]=fraction
                if label in ('change','progress','remaining') and fraction<.001:
                    row['issues'].append('insufficient '+label)
                if label in ('drift','interruption','settling') and fraction>.006:
                    row['issues'].append('endpoint '+label)
        problems.extend(row['issues'])
    return dict(passed=not problems,reason='behavior_verified' if not problems else '; '.join(dict.fromkeys(problems))[:380],
                warnings=doc['warnings'],runs=runs)

