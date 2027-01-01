"""Collect additional compiler and browser diagnostics without changing a grade."""
import argparse
import json
import subprocess
from pathlib import Path
from infer import HERE, inputs, sha, digest, prompt
from score import bench, stack
from diagnose import diagnosis


def inspect_component(src,folder,key):
    req=json.dumps(dict(id=key,source=src,folder=str(folder.resolve())))
    p=subprocess.run(['node',str(HERE/'inspect_components.cjs')],input=req,text=True,
                     capture_output=True,timeout=70)
    if p.returncode:
        raise RuntimeError(p.stderr[-480:])
    return json.loads(p.stdout)


def blocks(task,raw):
    for n,(header,body) in enumerate(bench.FENCE_RE.findall(bench.strip_think(raw))):
        name=header.strip().lower().split(' ',1)[0]
        if name in ('svelte','html') or name.endswith('.svelte'):
            yield n,'svelte',body
        elif name in ('ts','typescript','js','javascript') or name.endswith(('.ts','.js')):
            yield n,'ts',body
        elif name in ('rs','rust') or name.endswith('.rs'):
            yield n,'wasm' if task.get('track')=='wasm32' else 'rust',body
        elif name=='json':
            yield n,'json',body
        elif not name and ('<script' in body or '<style' in body):
            yield n,'svelte',body


def run(folder,suite,tokenizer):
    tasks={t['id']:t for t in inputs(suite)}
    frames=folder/'extra-frames'
    frames.mkdir(exist_ok=True)
    dest=folder/(suite+'-extra.jsonl')
    prev={r['id']:r for r in map(json.loads,dest.read_bytes().splitlines())} if dest.exists() else {}
    for r in map(json.loads,(folder/(suite+'.jsonl')).read_bytes().splitlines()):
        key=r['id']
        t=tasks[key]
        if r['task']!=digest(t) or r['response']!=sha(r['text'].encode()):
            raise ValueError('altered candidate')
        if tokenizer is not None and r['prompt']!=digest(prompt(tokenizer,t)):
            raise ValueError('wrong input')
        if key in prev:
            if prev[key]['submission']!=digest(r):
                raise ValueError('changed candidate')
            continue
        if suite=='frozen' and not (t['track'] in ('svelte5','motion_gsap_lenis','sk35_ts','drizzle_sk37') or t.get('subkind') in ('svelte','ts')):
            continue
        record=dict(id=key,submission=digest(r),parts=[],truncated=r['cap']==r['tokens'])
        for n,lang,src in blocks(t,r['text']):
            if lang=='svelte':
                output=inspect_component(src,frames,key+'-'+str(n))
            elif lang=='ts':
                ok,errors=stack.check_ts_syntax(src)
                output=dict(syntax=ok,errors=errors)
            elif lang=='json':
                try:
                    json.loads(src)
                    output={'valid_json':True}
                except ValueError:
                    output={'valid_json':False}
            elif lang in ('wasm','rust') and suite=='open':
                output=diagnosis(src,lang=='wasm')
            else:
                continue
            record['parts'].append(dict(index=n,kind=lang,source=sha(src.encode()),**output))
        print(key,[(p['kind'],p.get('bundled',p.get('status',p.get('syntax')))) for p in record['parts']],flush=True)
        with dest.open('a') as out:
            print(json.dumps(record),file=out)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    ap.add_argument('suite',choices=['frozen','open'])
    ap.add_argument('--model',type=Path)
    args=ap.parse_args()
    tok=None
    if args.model:
        from mlx_lm.tokenizer_utils import load
        tok=load(args.model)
    run(args.folder,args.suite,tok)
