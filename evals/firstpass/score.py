"""Recount direct outputs and dispatch the appropriate local grader."""
from collections import Counter
from pathlib import Path
import argparse
import json
import re
import subprocess
import tempfile
from infer import HERE, ROOT, inputs, digest, sha, prompt
from v4_smoke_relay import ARGS
import sakae_stack_100_grader as stack
import sakae_bench_200_grader as bench
import run_20k_qwen_stress_replay as stress

IMAGE=json.loads((ROOT/'reports/v4_rust_coverage.json').read_bytes())['image']


def sandbox(task,text,test=None):
    if not re.fullmatch('sha256:[0-9a-f]{64}',IMAGE):
        raise ValueError('worker digest')
    raw=json.dumps(dict(task=task,raw=text,oracle=test))
    with tempfile.TemporaryDirectory() as temp:
        cid=Path(temp)/'id'
        try:
            result=subprocess.run([*ARGS,'--pull=never','--cidfile',str(cid),IMAGE,
                        'python3','-B','-c',(HERE/'rust_worker.py').read_text()],
                        input=raw,text=True,capture_output=True,timeout=145)
        except BaseException:
            if cid.is_file() and re.fullmatch(r'[0-9a-f]{64}',cid.read_text().strip()):
                subprocess.run(['docker','rm','-f',cid.read_text().strip()],timeout=10,capture_output=True)
            raise
    if result.returncode:
        raise RuntimeError('sandbox error '+result.stderr[-1300:])
    return json.loads(result.stdout)


def grade_existing(t,text):
    if t['track']=='stress':
        calls=[{'function':c} for c in bench.parse_xml_tool_calls(text)]
        ok,issues=stress.grade_case(t['id'],calls,None)
        return dict(passed=ok,reason='stress_pass' if ok else ','.join(issues))
    if t['track'] in ('rust_2024','wasm32') or t.get('subkind')=='wasm32':
        return sandbox(t,text)
    try:
        return stack.grade_v4_task(text,t) if t['id'].startswith('v4s_') else bench.grade_task(text,t)
    except (json.JSONDecodeError,TypeError,AttributeError,KeyError,IndexError) as exc:
        return dict(passed=False,reason='grader_exception',error=str(exc)[:200])


def grade_new(t,text,oracle,folder):
    if t['track'] in ('rust_build','rust_repair','wasm32'):
        return sandbox(t,text,oracle['test'])
    if t['track']=='agent':
        calls=bench.parse_xml_tool_calls(text)
        ok=(len(calls)==1 and calls[0]['name']==oracle['tool'] and calls[0]['arguments']==oracle['args'])
        return dict(passed=ok,reason='correct_action' if ok else 'action_mismatch')
    from visual import browser
    return browser(t,text,oracle,folder)


def score(folder,suite,tokenizer=None,partial=False):
    tasks=inputs(suite)
    index={t['id']:t for t in tasks}
    meta=json.loads((folder/f'{suite}.json').read_bytes())
    if (meta['tasks']!=digest(tasks) or meta['attempts']!=1 or meta['temperature']!=0 or meta['thinking']
        or meta['runner']!=sha((HERE/'infer.py').read_bytes())):
        raise ValueError('inference settings changed')
    order=[k for batch in meta['batches'] for k in batch]
    if len(order)!=len(index) or set(order)!=set(index):
        raise ValueError('missing batch ID')
    pred=folder/f'{suite}.jsonl'
    grades=folder/f'{suite}-grades.jsonl'
    checks=json.loads((HERE/'oracles.json').read_bytes()) if suite=='fresh' else {}
    records=list(map(json.loads,pred.read_bytes().splitlines()))
    if [r['id'] for r in records]!=order[:len(records)] or (not partial and len(records)!=len(tasks)):
        raise ValueError('missing, reordered or repeated attempt')
    graded=list(map(json.loads,grades.read_bytes().splitlines())) if grades.exists() else []
    if [g['id'] for g in graded]!=order[:len(graded)] or len(graded)>len(records):
        raise ValueError('mismatched grades')
    for i,r in enumerate(records):
        t=index[r['id']]
        if r['task']!=digest(t) or r['response']!=sha(r['text'].encode()) or not 0<r['tokens']<=meta['cap']:
            raise ValueError('altered output')
        if tokenizer is not None and digest(prompt(tokenizer,t))!=r['prompt']:
            raise ValueError('not the recorded prompt')
        if i<len(graded):
            if graded[i]['submission']!=digest(r):
                raise ValueError('altered grade binding')
            continue
        if suite=='fresh':
            g=grade_new(t,r['text'],checks[r['id']],folder)
        else:
            g=grade_existing(t,r['text'])
        if type(g['passed']) is not bool:
            raise ValueError('invalid grade')
        row=dict(id=r['id'],track=t['track'],submission=digest(r),grade=g,capped=r['tokens']==meta['cap'])
        with grades.open('a') as out:
            print(json.dumps(row),file=out)
        graded.append(row)
        if suite=='fresh' or i%10==9:
            print(i+1,r['id'],g['passed'],str(g['reason'])[:96],flush=True)
    print('counted',len(graded),'passed',sum(g['grade']['passed'] for g in graded),flush=True)
    return graded


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('directory',type=Path)
    ap.add_argument('suite',choices=['fresh','frozen','long'])
    ap.add_argument('--partial',action='store_true')
    ap.add_argument('--model',type=Path)
    args=ap.parse_args()
    tok=None
    if args.model:
        from mlx_lm.tokenizer_utils import load
        tok=load(args.model)
    score(args.directory,args.suite,tok,args.partial)

