"""Locked workers and positive / negative controls. Never imported by the model."""
from decode import *
sys.path.insert(0,str(HERE.parent/'stackprobe'))
import controls,probe,references,score,visual
import re

GROUPS={'native':('rust_build','rust_repair','wasm32'),'services':('agent','ts_repair','shipping','review'),
        'scene':('3d',),'animation':('motion',),'dialog':('layout',),'component':('svelte',)}


def data():
    return list(map(json.loads,(HERE/'briefs.jsonl').read_bytes().splitlines())),json.loads((HERE/'private.json').read_bytes())


def grade(t,src,o,folder):
    score.HERE=visual.HERE=HERE
    k=t['id']
    if t['track']=='review':
        probe.reviews[k]=(o['file'],'',o['source'],o['expected'],o['test'])
        return probe.grade(k,src,folder)
    if not src.strip():
        return dict(passed=False,reason='no complete final answer')
    result=score.grade_new(t,src,o,folder)
    tag=({'rust_build':'rust','rust_repair':'rust','wasm32':'rust','ts_repair':'(?:typescript|ts)'}).get(t['track'])
    if 'component' in o:
        tag='svelte' if o['component'] else 'html'
    if tag and not re.fullmatch(r'\s*```'+tag+r'[ \t]*\n.*?```\s*',src,re.S):
        result.update(passed=False,reason='wrong format. '+result['reason'])
    return result


def fixtures(t,o):
    k=t['id']
    track=t['track']
    if track=='review':
        ok=dict(verdict='PASS',escalation_reason=None,findings=[],patches=[],regression_test_patch=None)
        if k=='units':return json.dumps(ok),json.dumps(dict(ok,verdict='FAIL'))
        change=dict(verdict='FAIL',escalation_reason=None,findings=[dict(file=o['file'],line=1,evidence='partial row rounded down')],
                patches=[dict(file=o['file'],search='Math.floor',replace='Math.ceil')],
                regression_test_patch='if(rows(3,4)!==1)throw Error("missing row");')
        return json.dumps(change),json.dumps(dict(change,regression_test_patch='void rows(0,1);'))
    if track=='agent':
        return tuple('<tool_call>'+json.dumps(dict(name=name,arguments=o['args']))+'</tool_call>' for name in (o['tool'],'invalid'))
    if track=='shipping':
        return (json.dumps(dict(verdict=o['expected'],replacement=None if o['expected']=='PASS' else o['good'])),
                json.dumps(dict(verdict='FAIL',replacement=o['bad'])))
    if track=='svelte':
        body={
            'cups':'<script>let n=$state(2)</script><button onclick={()=>n=Math.min(8,n*2)}>Double</button><button onclick={()=>n=Math.max(1,n/2)}>Halve</button><output>Portions {n}</output>',
            'audio':'<script>let on=$state(false)</script><button onclick={()=>on=!on}>{on?"Unmute":"Mute"}</button><p role="status">{on?"Muted":"Audible"}</p>',
            'pin':'<script>let pin=$state(false)</script><button onclick={()=>pin=!pin}>{pin?"Unpin":"Pin"}</button><p role="status">{pin?"Pinned":"Loose"}</p>',
            'route':'<script>const values={Fern:15,Moss:21,Reed:8};let s=$state("Fern")</script>{#each Object.keys(values) as key}<button onclick={()=>s=key} aria-pressed={s===key}>{key}</button>{/each}<output>{s} {values[s]}</output>'
        }[k]
        a='<h1>'+o['title']+'</h1>'+body
        pair=(a,a.replace('onclick=','oncontextmenu='))
        tag='svelte'
    elif 'good' in o:
        pair=(o['good'],o['bad'])
        tag='ts' if track=='ts_repair' else 'rust'
    elif o['component']:
        proxy={'steps':'fan','switch':'liftgate','letters':'tasting'}[k]
        old=probe.contracts[proxy]
        return tuple(src.replace(old[1],o['title']).replace(old[3],o['output']).replace(old[2],o['button'])
                     for src in controls.fixtures(proxy))
    else:
        pair=references.fixtures(t|dict(id={'grade':'strata','stamp':'reel'}.get(k,k)),o)
        tag='html'
    return tuple('```'+tag+'\n'+s+'\n```' for s in pair)


def test(folder,group):
    tasks,checks=data()
    folder.mkdir(exist_ok=True)
    results=[]
    for t in tasks:
        if t['track'] not in GROUPS[group]:continue
        k=t['id']
        for truth,src in zip([True,False],fixtures(t,checks[k]),strict=True):
            g=grade(t,src,checks[k],folder/str(truth))
            print(k,truth,g['passed'],g['reason'][:140],flush=True)
            results.append(dict(id=k,expected=truth,source=sha(src.encode()),grade=g))
    (folder/(group+'.json')).write_text(json.dumps(results,indent=2)+'\n')
    require(results and all(r['expected'] is r['grade']['passed'] for r in results),'control mismatch')


if __name__=='__main__':
    import fcntl
    root=Path(sys.argv[1])
    group=sys.argv[2]
    with (root/(group+'.control-lock')).open('a') as marker:
        fcntl.flock(marker,fcntl.LOCK_EX)
        if not (root/'controls'/(group+'.json')).exists():
            test(root/'controls',group)
