"""Separate project-format diagnostic. No effect on the primary score or on training."""
import json
import re
import sys
from pathlib import Path
from collections import Counter
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'firstpass'))
import infer, visual, seal
from infer import digest, sha, ROOT, prompt
from report import require, verify_frames
from v4_similarity import grams
visual.HERE = HERE

contracts = {
    'fan': ('3d','Field Mill','Rotate','Turned',
            'An isometric windmill study in Three.js. Use a perspective WebGL camera, lights and a hub with three blades. Rotate the blades by a quarter turn in 600ms and back on the next click. Support mid-motion reversal. Keep the mill visible in the first viewport.'),
    'liftgate': ('motion','Night Crossing','Raise','Raised',
            'Create an SVG harbor poster with a lifting bridge in the first viewport. Pivot the bridge deck upwards over 650ms. The control must also reverse from any point.'),
    'tasting': ('layout','Orchard Notes','Ingredients','Pear and thyme',
            'A recipe page for a pear cordial. The ingredient list should appear inside a named modal dialog that dismisses on Escape, restores focus and reopens.'),
    'hold': ('svelte','Studio Feed','Pause','Paused',
            'Fix the player control that gets stuck after the first pause. Initially the live region says Playing. When paused change the control name to Resume. Resuming must restore both the button and the status.')
}
reviews = {
    'borders': ('src/lib/edges.ts','A stroke centered at x with thickness w extends from x minus half the thickness to x plus half the thickness, inclusive. Thickness is nonnegative.',
      'export function touches(x:number,w:number,p:number){return Math.abs(p-x)<=w/2}', 'PASS',
      'return m.touches(3,4,1)&&m.touches(3,4,5)&&!m.touches(3,4,0)&&m.touches(2,0,2)'),
    'dwell': ('src/lib/stay.ts','An exhibit runs from start inclusive to end exclusive. A zero-length exhibition is never active.',
      'export function active(start:number,end:number,at:number){return start<=at && at<=end}', 'FAIL',
      'return m.active(2,6,2)&&!m.active(2,6,6)&&!m.active(2,2,2)&&!m.active(2,6,1)&&m.active(2,6,4)')
}


def tasks():
    rows = []
    for key,(track,title,button,status,description) in contracts.items():
        spec = (f'{description} Give it a distinctive composition. Use the h1 "{title}" and a native button named "{button}". '
                f'Activation must show "{status}" as visible text. Support 360px and 1280px widths, keyboard and reduced motion. '
                'Return a single Svelte 5 file in a svelte code block. Local Svelte, Three.js and GSAP are installed. No external requests.')
        rows.append(dict(id=key,track='component',prompt=spec))
    for key,(path,spec,code,_,_) in reviews.items():
        spec += (f'\nReview {path} for shipping.\n```ts\n{code}\n```\nReturn only JSON with verdict, escalation_reason, findings, patches and regression_test_patch. '
                 'Each patch has file, search and replace strings. Include a TypeScript regression assertion for a defect.')
        rows.append(dict(id=key,track='review',prompt=spec))
    return rows


def grade(key,text,folder):
    def fail(msg):
        return dict(passed=False,reason=msg)
    if key in contracts:
        track,title,button,status,_ = contracts[key]
        doc = visual.browser(dict(id=key,track=track),text,dict(title=title,button=button,output=status,kind='toggle'),folder)
        if not re.fullmatch(r'\s*```svelte[ \t]*\n.*?```\s*',text,re.S):
            doc.update(passed=False,reason='single Svelte block required. '+doc['reason'])
        return doc
    path,_,code,verdict,test = reviews[key]
    try:
        obj = json.loads(text)
    except ValueError:
        return fail('invalid JSON')
    if (not isinstance(obj,dict) or set(obj)!={'verdict','escalation_reason','findings','patches','regression_test_patch'}
        or obj['verdict']!=verdict or obj['escalation_reason'] is not None
        or not isinstance(obj['patches'],list) or not isinstance(obj['findings'],list)):
        return fail('verdict or review protocol')
    if verdict=='PASS':
        if obj['patches'] or obj['findings'] or obj['regression_test_patch']:
            return fail('modified a clean change')
    else:
        if not obj['patches'] or not obj['findings'] or not isinstance(obj['regression_test_patch'],str) or not obj['regression_test_patch'].strip():
            return fail('missing evidence, patch or regression')
        for p in obj['patches']:
            if (not isinstance(p,dict) or p.get('file')!=path or not isinstance(p.get('search'),str)
                or code.count(p['search'])!=1 or not isinstance(p.get('replace'),str)):
                return fail('patch cannot apply uniquely')
            code=code.replace(p['search'],p['replace'])
        # Execute candidate assertions only in the network-blocked browser.
        suffix='\nexport function regression(){\n'+obj['regression_test_patch']+'\nreturn true\n}'
        broken = visual.browser(dict(id=key,track='ts_repair'),reviews[key][2]+suffix,dict(test='return m.regression()'),folder)
        if broken['passed'] or 'runs' not in broken:
            return fail('regression did not catch the defect')
        code+=suffix
        test='return m.regression() && (' + test[7:]+')'
    return visual.browser(dict(id=key,track='ts_repair'),code,dict(test=test),folder)


def state():
    files = [HERE/'probe.py',HERE/'web.cjs',HERE/'controls.py',Path(infer.__file__),Path(visual.__file__),HERE.parent/'blind/lock.json',
             ROOT/'data/sakae_mini_v4_ready/V4_APEX_CORPUS_RECEIPT.json']
    return {str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in files}


def prepare(base):
    data=tasks()
    comparisons=seal.audit(data)
    prev=[json.loads(x) for f in ('blind','firstpass') for x in (HERE.parent/f/'briefs.jsonl').read_bytes().splitlines()]
    near=max(len(a&b)/len(a|b) for a in (grams(t['prompt']) for t in data) for b in (grams(t['prompt']) for t in prev))
    require(near < .8,'overlap')
    check=base/'checks.json'
    results=json.loads(check.read_bytes())
    require(len(results)==12 and {(r['id'],r['expected']) for r in results}=={(t['id'],b) for t in data for b in (False,True)}
            and all(r['grade']['passed'] is r['expected'] for r in results),'controls')
    blob=''.join(json.dumps(t)+'\n' for t in data).encode()
    lock=dict(files=state(),controls=sha(check.read_bytes()),briefs=sha(blob),runner=sha(Path(infer.__file__).read_bytes()),
              overlap=comparisons,prior_max=near)
    (HERE/'briefs.jsonl').write_bytes(blob)
    with (HERE/'lock.json').open('x') as f: print(json.dumps(lock,indent=2),file=f)
    print('sealed',comparisons['highest'],near,flush=True)


def run(base,action):
    folder=base/'stack'
    if action=='prepare':
        return prepare(folder)
    lock=json.loads((HERE/'lock.json').read_bytes())
    require(lock['files']==state() and lock['controls']==sha((folder/'checks.json').read_bytes()),'changed checks')
    infer.HERE=HERE
    inputs=infer.inputs('fresh')
    require(inputs==tasks(),'briefs')
    if action=='infer':
        require(not (folder/'fresh.jsonl').exists(),'already attempted')
        return infer.run(base/'model',folder,['fresh'])
    meta=json.loads((folder/'fresh.json').read_bytes())
    answers=list(map(json.loads,(folder/'fresh.jsonl').read_bytes().splitlines()))
    require(meta['attempts']==1 and meta['temperature']==0 and meta['thinking'] is False
            and meta['tasks']==digest(inputs) and meta['runner']==lock['runner'],'protocol')
    from mlx_lm.tokenizer_utils import load
    tok=load(base/'model')
    results=[]
    for t,r in zip(inputs,answers,strict=True):
        k=t['id']
        require(r['id']==k and r['response']==sha(r['text'].encode()) and r['task']==digest(t)
                and digest(prompt(tok,t))==r['prompt'] and 0<r['tokens']<=6144,k)
        result=grade(k,r['text'],folder)
        frames=sum(verify_frames(run['frames'],folder/'frames') for run in result.get('runs',[]))
        results.append(dict(id=k,submission=digest(r),grade=result,frames=frames))
        print(k,result['passed'],result['reason'][:110],flush=True)
    (folder/'grades.json').write_text(json.dumps(results,indent=2)+'\n')
    report=dict(model=meta['model'],revision=meta['revision'],controls=12,total=len(results),
                passed=sum(r['grade']['passed'] for r in results),results=digest(results),
                outcomes={r['id']:r['grade']['reason'] for r in results})
    (ROOT/'reports/blind/stack.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    run(Path(sys.argv[1]),sys.argv[2])
