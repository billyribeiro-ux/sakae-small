"""Require each grading lane to distinguish an implementation from a faulty sibling."""
import sys
import json
from infer import HERE, ROOT, sha
from score import grade_new


def controls(folder, rust, only=None):
    records=[]
    tasks=list(map(json.loads,(HERE/'briefs.jsonl').read_bytes().splitlines()))
    oracle=json.loads((HERE/'oracles.json').read_bytes())
    for t in tasks:
        o=oracle[t['id']]
        track=t['track']
        isrust=track in ('rust_build','rust_repair','wasm32')
        if isrust!=rust or (only and track!=only):
            continue
        if isrust:
            source=o['good']
            wrong=o.get('bad') or source
            mutations={'kiln':('201','202'),'spools':('saturating_add','wrapping_add'),
                'ferry':('Semaphore::new(capacity)','Semaphore::new(capacity+1)'),
                'glass':('Err(3)','Err(1)'),'halftone':('>=threshold','>threshold'),
                'contours':('z<cutoff','z<=cutoff')}
            if t['id'] in mutations:
                wrong=wrong.replace(*mutations[t['id']])
            positive,negative=[f'```rust\n{s}\n```' for s in (source,wrong)]
        elif track=='agent':
            def call(k):
                return '<tool_call>'+json.dumps({'name':k,'arguments':o['args']})+'</tool_call>'
            positive,negative=call(o['tool']),call('bogus')
        elif track=='shipping':
            positive=json.dumps(dict(verdict=o['expected'],replacement=None if o['expected']=='PASS' else o['good']))
            negative=json.dumps(dict(verdict='FAIL',replacement=o['bad']))
        elif track=='ts_repair':
            positive,negative=[f'```ts\n{s}\n```' for s in (o['good'],o['bad'])]
        else:
            from references import fixtures
            positive,negative=fixtures(t,o)
        if positive==negative:
            raise RuntimeError('identical fixtures')
        for expected,value in [(True,positive),(False,negative)]:
            g=grade_new(t,value,o,folder/('ok' if expected else 'bad'))
            print(t['id'],expected,g['passed'],str(g['reason'])[:360],flush=True)
            records.append(dict(id=t['id'],expected=expected,result=g,source=sha(value.encode())))
    if only:
        results=folder/'web.json'
        if not records or not results.exists():
            raise ValueError('no previous full run')
        existing={(r['id'],r['expected']):r for r in json.loads(results.read_bytes())}
        existing.update({(r['id'],r['expected']):r for r in records})
        records=list(existing.values())
    (folder/('rust.json' if rust else 'web.json')).write_text(json.dumps(records,indent=2)+'\n')
    if any(r['result']['passed']!=r['expected'] for r in records):
        raise ValueError('control mismatch')


if __name__=='__main__':
    from pathlib import Path
    folder=Path(sys.argv[1])
    folder.mkdir(parents=True,exist_ok=True)
    controls(folder,sys.argv[2]=='rust',sys.argv[3] if len(sys.argv)>3 else None)
