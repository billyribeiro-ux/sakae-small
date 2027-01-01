"""The public training brief, source and mechanical negative control travel together."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'round6'))
from base6 import ROOT,read,save,filehash,require,sha,digest
from score6 import judge,checks

OUT=ROOT/'reports/candidate7/browser'
def material(stem):
    spec=read(HERE/'lessons'/(stem+'.json'))
    mode,track,prompt,o,edit=spec
    ext='svelte' if track=='svelte' else 'html'
    o['component']=ext=='svelte'
    src=(HERE/'lessons'/(stem+'.'+ext)).read_text()
    require(mode in ('sft','dpo') and src.count(edit[0])==1 and edit[0]!=edit[1],stem+' mutation')
    k='craft7_'+stem
    task=dict(id=k,track=track,prompt=prompt)
    msg=dict(role='user',content=prompt)
    fence=chr(96)*3
    yes=fence+ext+'\n'+src+fence
    no=yes.replace(*edit)
    if mode=='sft':
        row=dict(id=k,mode='instruct',pillar=track,topic=stem,messages=[msg,dict(role='assistant',content=yes)])
    else:
        header='<think>\n'+o['title']+'\n</think>\n\n'
        row=dict(id=k,category='visual_interaction',prompt_messages=[msg],chosen=header+yes,rejected=header+no)
    return row,task,o,yes,no

def check(k,live):
    row,t,o,yes,no=material(k)
    stats={}
    for side,source in [('good',yes),('bad',no)]:
        expected=side=='good'
        folder=OUT/k/side
        target=folder/'grade.json'
        if live:
            g=judge(t,source,o,folder,True)
            folder.mkdir(exist_ok=True,parents=True)
            save(target,dict(inputs=digest([row,t,o,source]),grade=g))
            print(k,side,g['passed'],g['reason'][:120],flush=True)
        doc=read(target)
        g=doc['grade']
        require(doc['inputs']==digest([row,t,o,source]),'source drift')
        require(g['passed'] is expected and g['reason']!='' and not g.get('warnings') and
                len(g.get('runs',[]))==(3 if t['track']=='3d' else 9),k+' behavior '+str(g.get('reason',''))[:150])
        runs=g['runs']
        require(not any(r['network'] or r['errors'] for r in runs),k+' network or error')
        if not expected:
            # The lift and press mutations only touch the animated branch.
            # The reduced-motion path is independent and must keep working.
            animated_only=k in ('lift','pressing')
            require(all(bool(r['issues'])==(not animated_only or not r['reduced']) for r in runs),
                    k+' incorrect negative coverage')
        frames=sum(checks.verify_frames(r['frames'],folder/'frames') for r in runs)
        stats[side]=dict(grade=filehash(target),frames=frames,runs=len(runs),reason=g['reason'],passed=expected)
    return dict(row=digest(row),tests=stats)

def keys():return sorted(p.stem for p in (HERE/'lessons').glob('*.json'))
if __name__=='__main__':
    failed=[]
    for k in sys.argv[2:] or keys():
        try:check(k,sys.argv[1]=='run')
        except Exception as exc:
            print('FAILED',k,repr(exc)[:300],flush=True)
            failed.append(k)
    if failed:raise SystemExit('Failures '+str(failed))
