"""Independent compiler and behavior checks. No generated file is executed on the host."""
from experiment import *
import re
sys.path.insert(0,str(PREVIOUS))
import judge as previous
from report import verify_frames
from cases import block
from collections import Counter

GROUPS={'native':('rust_build','rust_repair','wasm32'),'service':('agent','shipping','ts_repair','review'),
        'mesh':('3d',),'motion':('motion',),'layout':('layout',),'svelte':('svelte',)}


def fail(why):
    return dict(passed=False,reason=why)


def grade(t,text,o,folder):
    previous.score.HERE=previous.visual.HERE=HERE
    k=t['id']
    track=t['track']
    if not text.strip():return fail('empty output')
    if track in ('shipping','review'):
        def strict(items):
            if len(dict(items))!=len(items):raise ValueError('duplicate keys')
            return dict(items)
        try:obj=json.loads(text,object_pairs_hook=strict)
        except (ValueError,RecursionError):return fail('invalid JSON')
        if not isinstance(obj,dict):return fail('object required')
        if track=='review':
            if obj.get('verdict')=='PASS' and obj.get('regression_test_patch') is not None:
                return fail('changed clean file')
            if obj.get('verdict')=='FAIL':
                findings=obj.get('findings')
                if not isinstance(findings,list) or not any(isinstance(r,dict) and r.get('evidence') for r in findings):
                    return fail('missing evidence')
            previous.probe.reviews[k]=(o['file'],'',o['source'],o['expected'],o['test'])
            return previous.probe.grade(k,text,folder)
        if set(obj)!={'verdict','replacement'}:return fail('review keys')
    if track=='agent' and not re.fullmatch(r'\s*<tool_call>.*?</tool_call>\s*',text,re.S):
        return fail('only a tool invocation allowed')
    tag={'rust_build':'rust','rust_repair':'rust','wasm32':'rust','ts_repair':'(?:ts|typescript)'}.get(track)
    if 'component' in o:tag='svelte' if o['component'] else 'html'
    if tag and track not in GROUPS['native'] and (text.count('```')!=2 or not re.fullmatch(r'\s*```'+tag+r'[ \t]*\n.*?```\s*',text,re.S)):
        return fail('one requested code fence required')
    return previous.score.grade_new(t,text,o,folder)


def fixtures(t,o):
    k=t['id']
    track=t['track']
    if track=='review':
        clean=dict(verdict='PASS',escalation_reason=None,findings=[],patches=[],regression_test_patch=None)
        if o['expected']=='PASS':return json.dumps(clean),json.dumps(dict(clean,verdict='FAIL'))
        fix=dict(verdict='FAIL',escalation_reason=None,findings=[dict(file=o['file'],evidence='floor division gives the row')],
                 patches=[dict(file=o['file'],search='Math.floor(i/n)',replace='i%n')],
                 regression_test_patch='if(column(2,4)!==2)throw Error("expected column two")')
        return json.dumps(fix),json.dumps(dict(fix,regression_test_patch='void column(1,1)'))
    if track in ('agent','shipping'):return previous.fixtures(t,o)
    if track in GROUPS['native'] or track=='ts_repair':
        return tuple(block('ts' if track=='ts_repair' else 'rust',o[label]) for label in ('good','bad'))
    from visual_controls import pair
    return pair(k,track,o)


def controls(base,group):
    folder=base/'controls'
    folder.mkdir(exist_ok=True)
    oracles=read(HERE/'private.json')
    records=[]
    for t in rows(HERE/'briefs.jsonl'):
        if t['track'] not in GROUPS[group]:continue
        k=t['id']
        for ok,source in zip((True,False),fixtures(t,oracles[k]),strict=True):
            g=grade(t,source,oracles[k],folder/str(ok))
            print(k,ok,g['passed'],g['reason'][:128],flush=True)
            records.append(dict(id=k,expected=ok,source=sha(source.encode()),grade=g))
    path=folder/(group+'.json')
    path.write_text(json.dumps(records,indent=2)+'\n')
    require(records and all(r['grade']['passed'] is r['expected'] for r in records),'control mismatch')


if __name__=='__main__':controls(Path(sys.argv[1]),sys.argv[2])

