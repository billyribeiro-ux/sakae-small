"""Isolated compiler grading over a private stdin/stdout stream. No shell commands cross the link."""
import hashlib
import json
import math
import os
import secrets
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PREFIX='V4_COMPILER_REQUEST '
IMAGE_SOURCE="""FROM rust:1.101.0-slim-trixie@sha256:80ef3a39857119e38e07dec5b547e64e0834a0454a94786fd3b4addf82d18f97
RUN apt-get update && apt-get install -y --no-install-recommends python3 bubblewrap cmake pkg-config libssl-dev perl git && rm -rf /var/lib/apt/lists/*
RUN rustup target add wasm32-unknown-unknown
ENV CARGO_PROFILE_DEV_DEBUG=0 CARGO_BUILD_JOBS=6 CARGO_INCREMENTAL=0 RUSTUP_TOOLCHAIN=1.101.0
COPY rust_2024_canon/Cargo.* /opt/rust_2024_canon/
COPY wasm32_canon/Cargo.* /opt/wasm32_canon/
RUN for p in rust_2024_canon wasm32_canon; do mkdir /opt/$p/src; echo '#![forbid(unsafe_code)]' >/opt/$p/src/lib.rs; cargo fetch --locked --manifest-path /opt/$p/Cargo.toml || exit 1; done
ENV CARGO_NET_OFFLINE=true
RUN cd /opt/wasm32_canon && cargo build -q --locked --offline --lib --target wasm32-unknown-unknown && cargo test -q --offline --locked --lib
RUN cd /opt/rust_2024_canon && cargo test -q --locked --offline --lib
COPY *.py contracts.json /grader/
ENV HOME=/tmp
WORKDIR /grader
USER 65534:65534"""
ARGS='docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --read-only --pids-limit 192 --memory=4g --cpus=6 --tmpfs /tmp:rw,exec,nosuid,nodev,size=2600m --user 65534:65534 -i'.split()

def contracts():
    bank=ROOT/'data/sakae_mini_v4_ready/rlvr_v4_prompts.jsonl'
    rows={t['id']:{k:t[k] for k in ('id','track','subtrack','required_substrings','prompt')}
          for t in map(json.loads,bank.read_text().splitlines()) if t['track'] in ('rust_2024','wasm32')}
    if len(rows)!=64:raise ValueError('Missing Rust/WASM contracts')
    return json.dumps(rows,sort_keys=True)


def enabled():
    return os.environ.get('SAKAE_SMOKE_RELAY')=='1' or os.environ.get('SAKAE_COMPILER')=='docker-relay'


def build():
    import shutil
    with tempfile.TemporaryDirectory() as td:
        context=Path(td)
        for name in ('rust_2024_canon','wasm32_canon'):
            (context/name).mkdir()
            for filename in ('Cargo.toml','Cargo.lock'):
                shutil.copyfile(ROOT/'toolchains/v4'/name/filename,context/name/filename)
        for name in ('sakae_stack_100_grader','sakae_bench_200_grader','grade_ship_auditor'):
            shutil.copyfile(ROOT/'evals'/(name+'.py'),context/(name+'.py'))
        for name in ('v4_smoke_worker','v4_rust_repair','v4_rust_fixture','v4_rust_coverage','v4_quality','v4_numerics',
                     'v4_wasm_contracts','v4_tracks','v4_studio','v4_diversity'):
            shutil.copyfile(ROOT/'pipeline'/(name+'.py'),context/(name+'.py'))
        (context/'contracts.json').write_text(contracts())
        (context/'Dockerfile').write_text(IMAGE_SOURCE)
        subprocess.run(['docker','build','--iidfile',str(context/'iid'),str(context)],check=True)
        return (context/'iid').read_text().strip()

def payload(task,text):
    return {'track':task['track'],'required':task.get('required_substrings',[]),'text':text,
            'task_id':task.get('id',''),'bug_fix':bool(task.get('bug_fix'))}

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()

def request(task,text):
    data=payload(task,text)
    if data['task_id']:
        data['challenge']=secrets.token_hex(16)
    print(PREFIX+json.dumps(data),flush=True)
    response=json.loads(input())
    if response.get('id')!=digest(data) or type(response.get('passed')) is not bool:
        raise RuntimeError('Unexpected compiler result')
    if data['task_id']:
        valid_reply(response)
    reward=response['reward']
    if not math.isfinite(reward) or not -1<=reward<=1:raise ValueError('Invalid compiler score')
    return response

def valid_reply(answer):
    if (type(answer.get('passed')) is not bool or type(answer.get('reward')) not in (float,int)
            or not -1<=answer['reward']<=1 or answer['passed']!=(answer['reward']>=.7)
            or not isinstance(answer.get('reason'),str) or not 0<len(answer['reason'])<=300
            or type(answer.get('diagnostics')) is not list or len(answer['diagnostics'])>4
            or any(type(x) is not str or len(x)>200 for x in answer['diagnostics'])):
        raise ValueError('Invalid compiler evidence')


def evaluate(image,data):
    if not re.fullmatch('sha256:[a-f0-9]{64}',image):raise ValueError('Use a local image digest')
    if (set(data)-{'challenge'}!={'track','required','text','task_id','bug_fix'} or type(data['bug_fix']) is not bool or data['track'] not in ('rust_2024','wasm32')
            or type(data['task_id']) is not str or type(data['required']) is not list):
        raise ValueError('Unexpected grader input')
    if not isinstance(data['text'],str) or len(json.dumps(data))>150000:
        raise ValueError('Invalid answer length')
    # Only trusted local argv is used. The answer travels as data on stdin.
    with tempfile.TemporaryDirectory() as tmp:
        cid=Path(tmp)/'cid'
        try:
            p=subprocess.run([*ARGS,'--pull=never','--cidfile',str(cid),image,'python3','-B','v4_smoke_worker.py'],
                             input=json.dumps(data),capture_output=True,timeout=165,text=True)
        except BaseException:
            if cid.exists() and re.fullmatch('[a-f0-9]{64}',cid.read_text().strip()):
                subprocess.run(['docker','rm','-f',cid.read_text().strip()],capture_output=True,timeout=12)
            raise
    if p.returncode:raise RuntimeError('Docker grading failed '+p.stderr[-350:])
    answer=json.loads(p.stdout)
    if set(answer)!={'reward','passed','reason','diagnostics'}:raise RuntimeError('Unexpected Docker response')
    valid_reply(answer)
    return dict(answer,id=digest(data))

def controls(grade):
    tests=[
        ('rust_2024','#[test] fn smoke(){assert_eq!(2+2,4)}',True),
        ('rust_2024','#[test] fn smoke(){assert_eq!(2+2,5)}',False),
        ('wasm32','use wasm_bindgen::prelude::*;\n#[wasm_bindgen] pub fn smoke()->u32{4}',True),
        ('wasm32','use wasm_bindgen::prelude::*;\n#[wasm_bindgen] pub fn smoke()->u32{false}',False)]
    results=[]
    for track,body,expected in tests:
        text='```rust\n#![forbid(unsafe_code)]\n'+body+'\n```'
        result=grade({'track':track},text)
        if result['passed']!=expected:raise RuntimeError('Compiler control failed '+str(result))
        results.append([track,expected,result['reason']])
    print(json.dumps({'isolated_controls':results}),flush=True)

HELLO='V4_COMPILER_HELLO '


def handshake(mode):
    if mode not in ('--train','--smoke-only'):raise ValueError('Unknown mode')
    return dict(mode=mode,release=hashlib.sha256((ROOT/'toolchains/v4/release.json').read_bytes()).hexdigest(),
                challenge=secrets.token_hex(16))


def probe(mode):
    hello=handshake(mode)
    print(HELLO+json.dumps(hello),flush=True)
    if json.loads(input())!={'ready':digest(hello)}:
        raise RuntimeError('Compiler handshake failed')
    controls(request)
    from v4_rust_fixture import UPLOAD, SOURCE, mutants, fence
    task=json.loads(contracts())[UPLOAD]
    for code,expected in [(SOURCE,'cargo_test_ok'),(mutants()['early_release'],'upload_contract_failed')]:
        if request(task,fence(code))['reason']!=expected:
            raise RuntimeError('Behavioral control failed')
    print('Concurrent upload controls passed',flush=True)


def log(path):
    with open(path,'w') as f:
        for line in sys.stdin:
            if not line.startswith((PREFIX,HELLO)):
                print(line,file=f,end='',flush=True)
            print(line,end='',flush=True)


def relay(image,child,*,training=False):
    count=0
    ready=False
    for line in child.stdout:
        if line.startswith(HELLO):
            msg=json.loads(line[len(HELLO):])
            expected=handshake('--train' if training else '--smoke-only')
            challenge=msg.get('challenge','')
            if ready or not re.fullmatch('[a-f0-9]{32}',challenge) or msg!=dict(expected,challenge=challenge):
                raise RuntimeError('Wrong release or mode')
            ready=True
            print(json.dumps({'ready':digest(msg)}),file=child.stdin,flush=True)
            continue
        if not line.startswith(PREFIX):
            print(line,end='',flush=True)
            continue
        if not ready:raise RuntimeError('Missing handshake')
        count+=1
        if count>(16384 if training else 96):raise RuntimeError('Unexpected number of requests')
        result=evaluate(image,json.loads(line[len(PREFIX):]))
        print('Disposable compiler',count,result['reason'][:90],flush=True)
        print(json.dumps(result),file=child.stdin,flush=True)
    if child.wait()!=0:raise RuntimeError('Remote smoke failed')
    if not ready or count<14:raise RuntimeError('Incomplete grading replay')

if __name__=='__main__':
    if sys.argv[1:]==['build']:print(build())
    elif len(sys.argv)==3 and sys.argv[1]=='probe':probe(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='log':log(sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=='test':
        controls(lambda task,text:evaluate(sys.argv[2],payload(task,text)))
    else:raise SystemExit('Expected build, probe or test IMAGE_DIGEST')

