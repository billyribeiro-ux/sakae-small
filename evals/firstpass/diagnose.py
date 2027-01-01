"""Compile every returned Rust source, including submissions rejected by the rubric.
This is a separate diagnostic and cannot replace any original score.
"""
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
from infer import inputs,digest,sha
from score import ARGS, IMAGE, bench

WORKER=r'''
import json,sys,shutil,re,subprocess
from pathlib import Path
import sakae_bench_200_grader as bench
from v4_smoke_worker import require_isolation
require_isolation()
req=json.load(sys.stdin)
kind='wasm32_canon' if req['wasm'] else 'rust_2024_canon'
dir=Path('/tmp')/kind
shutil.copytree(Path('/opt')/kind,dir)
bench.rust_source(dir,req['src'])
def cargo(cmd):
    return subprocess.run(['cargo']+cmd+['--offline','--locked','--lib','--message-format=json'],
       cwd=dir,env=bench._rust_env(),text=True,capture_output=True,stdin=subprocess.DEVNULL,timeout=75)
def diagnostics(p):
    messages=[]
    for line in p.stdout.splitlines():
        if not line.startswith('{'):continue
        try:obj=json.loads(line)
        except ValueError:continue
        m=obj.get('message',{})
        if obj.get('reason')=='compiler-message' and m.get('level') in ('error','warning'):
            msg=m['message']
            if msg.startswith('aborting due') or 'warnings emitted' in msg:continue
            messages.append({'level':m['level'],'code':(m.get('code') or {}).get('code'),'message':msg[:176]})
    return messages[:14]
try:
    args=['build','--target','wasm32-unknown-unknown'] if req['wasm'] else ['test']
    p=cargo(args)
    if re.search(r'No space left|failed to download|failed to get .* as a dependency',p.stderr):
        raise RuntimeError('environment failure')
    matches=re.findall(r'^test result: ok\. (\d+) passed',p.stdout,re.M)
    diag=diagnostics(p)
    status='compile_failed' if any(m['level']=='error' for m in diag) else 'failed' if p.returncode else 'wasm_built' if req['wasm'] else 'tests_passed' if matches and int(matches[-1]) else 'no_tests'
    print(json.dumps(dict(status=status,diagnostics=diag,tests=int(matches[-1]) if matches else 0,
                    tail=p.stderr[-260:] if status=='failed' else '')))
except subprocess.TimeoutExpired:
    print(json.dumps(dict(status='timeout',diagnostics=[])))
'''


def diagnosis(source,wasm):
    if not source:
        return dict(status='no_source',diagnostics=[])
    with tempfile.TemporaryDirectory() as d:
        cid=Path(d)/'id'
        try:
            p=subprocess.run([*ARGS,'--cidfile',str(cid),'--pull=never',IMAGE,'python3','-B','-c',WORKER],
                             input=json.dumps(dict(src=source,wasm=wasm)),capture_output=True,text=True,timeout=120)
        except BaseException:
            if cid.exists() and re.fullmatch('[a-f0-9]{64}',cid.read_text().strip()):
                subprocess.run(['docker','rm','-f',cid.read_text().strip()],capture_output=True,timeout=10)
            raise
        if p.returncode:
            raise RuntimeError(p.stderr[-450:])
        return json.loads(p.stdout)


def run(directory):
    tasks={t['id']:t for t in inputs('frozen')}
    dest=directory/'native.jsonl'
    done={r['id']:r for r in map(json.loads,dest.read_bytes().splitlines())} if dest.exists() else {}
    for row in map(json.loads,(directory/'frozen.jsonl').read_bytes().splitlines()):
        t=tasks[row['id']]
        if t['track'] not in ('rust_2024','wasm32') and t.get('subkind')!='wasm32':
            continue
        if row['id'] in done:
            if done[row['id']]['submission']!=digest(row):
                raise ValueError('source changed')
            continue
        code=bench.extract_code_block(row['text'],('rs','rust'))
        data=diagnosis(code,t['track']!='rust_2024')
        out=dict(id=t['id'],track=t['track'],submission=digest(row),hash=sha(code.encode()),**data)
        with dest.open('a') as f:
            print(json.dumps(out),file=f)
        print(t['id'],data['status'],flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]))
