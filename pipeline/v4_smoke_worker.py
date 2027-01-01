"""One generated submission per offline Docker sandbox. No mounts from the trainer."""
import json
import os
import shutil
import sys
from pathlib import Path


def require_isolation():
    if sys.platform != 'linux' or os.getuid() != 65534 or not Path('/.dockerenv').exists():
        raise RuntimeError('Expected unprivileged Docker worker')
    active = {p.parent.name for p in Path('/sys/class/net').glob('*/flags') if int(p.read_text(),16) & 1}
    status = dict(line.split(':',1) for line in Path('/proc/self/status').read_text().splitlines() if ':' in line)
    if (active-{'lo'} or not os.statvfs('/').f_flag & os.ST_RDONLY or int(status['CapEff'],16)
            or int(status['NoNewPrivs'])!=1 or int(status['Seccomp'])!=2
            or Path('/var/run/docker.sock').exists() or Path('/workspace').exists()
            or any(name in os.environ for name in ('HF_TOKEN','AWS_SECRET_ACCESS_KEY','RUNPOD_API_KEY','SSH_AUTH_SOCK'))):
        raise RuntimeError('Worker isolation check failed')


def main():
    require_isolation()
    import sakae_stack_100_grader as grader
    data = json.load(sys.stdin)
    kind = data['track']
    if kind not in ('rust_2024','wasm32'):
        raise ValueError('Unsupported compiler')
    task = {'track':kind,'required_substrings':[]}
    if data['task_id']:
        task=json.loads(Path('/grader/contracts.json').read_text())[data['task_id']]
    if task['track'] != kind or data['required'] != task['required_substrings']:
        raise ValueError('Worker contract mismatch')
    if data.get('bug_fix'):
        from v4_rust_repair import UPLOAD
        if task.get('id')!=UPLOAD:raise ValueError('Unknown repair contract')
        task['bug_fix']=True
    canon=Path('/tmp')/(kind+'_canon')
    shutil.copytree(Path('/opt')/canon.name,canon)
    if kind=='wasm32':
        r=grader.b200.grade_wasm32_task(data['text'],task,wasm_canon=canon)
        if data['task_id'] and r['passed']:
            import v4_numerics
            grader.b200.WASM_CANON=canon
            r=v4_numerics.grade_worker(data['text'],task,r)
    else:
        r=grader.grade_rust2024_dense(data['text'],task,rust_canon=canon)
    result={k:r[k] for k in ('reward','passed','reason')}
    result['diagnostics']=r.get('diagnostics',[])
    print(json.dumps(result,allow_nan=False))


if __name__=='__main__':
    main()
