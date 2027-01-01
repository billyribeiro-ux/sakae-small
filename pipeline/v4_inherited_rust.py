"""Compile inherited standalone answers against the canonical manifests before inclusion."""
from collections import defaultdict
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'data/sakae_mini_v3_google_clean'
REPORT = ROOT / 'reports/v4_inherited_rust.json'


def fingerprint(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs():
    paths = [SOURCE / f'sft_{s}.jsonl' for s in ('train', 'valid')]
    for canon in ('rust_2024_canon','wasm32_canon'):
        paths.extend((ROOT / 'toolchains/v4' / canon).glob('Cargo.*'))
    return {str(p.relative_to(ROOT)): fingerprint(p) for p in paths}


def blocks():
    out = defaultdict(list)
    for split in ('train','valid'):
        for row in map(json.loads, (SOURCE / f'sft_{split}.jsonl').read_text().splitlines()):
            answers = [m for m in row['messages'] if m['role']=='assistant']
            for m in answers[int(row.get('skip_first_n_assistant_turns') or 0):]:
                for code in re.findall(r'```(?:rust|rs)\s*\n(.*?)```', str(m.get('content') or ''), re.I | re.S):
                    if code.strip():
                        out[code.strip()].append(row['id'])
    return out


def run():
    result = {'inputs': inputs(), 'rustc':subprocess.check_output(['rustc','--version'],text=True).strip(), 'checks':[]}
    groups = blocks()
    with tempfile.TemporaryDirectory() as td:
        for wasm in (False, True):
            name = 'wasm32_canon' if wasm else 'rust_2024_canon'
            src = ROOT / 'toolchains/v4' / name
            dst = Path(td) / name
            (dst / 'src').mkdir(parents=True)
            for f in ('Cargo.toml','Cargo.lock'):
                shutil.copyfile(src / f, dst / f)
            env = dict(os.environ, CARGO_TARGET_DIR=str(src / 'target'), CARGO_INCREMENTAL='0')
            cmd = ['cargo','check','--locked','--offline','--message-format=json']
            cmd += ['--target','wasm32-unknown-unknown','--lib'] if wasm else ['--tests']
            for code,ids in groups.items():
                if ('wasm_bindgen' in code) != wasm:
                    continue
                (dst / 'src/lib.rs').write_text(code+'\n')
                proc = subprocess.run(cmd, cwd=dst, env=env, text=True, capture_output=True, timeout=180)
                msgs = [json.loads(s) for s in proc.stdout.splitlines() if s.startswith('{')]
                errors = [m['message']['message'] for m in msgs if m.get('reason')=='compiler-message' and m['message']['level']=='error']
                if proc.returncode and not errors:
                    raise RuntimeError(proc.stderr[-1000:])
                result['checks'].append({'sha256':hashlib.sha256(code.encode()).hexdigest(), 'rows':ids,
                                         'wasm':wasm, 'passed':proc.returncode==0, 'errors':errors[:2]})
                if len(result['checks'])%50==0:
                    print(len(result['checks']),flush=True)
    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text(json.dumps(result, indent=2)+'\n')


def projects():
    data=json.loads(REPORT.read_text())
    failed={rid for row in data['checks'] if not row['passed'] for rid in row['rows']}
    data['projects']={}
    files=blocks()
    src=ROOT/'toolchains/v4/rust_2024_canon'
    for rid in sorted(failed):
        parts=[c for c,ids in files.items() if rid in ids]
        with tempfile.TemporaryDirectory() as td:
            dst=Path(td)
            (dst/'src').mkdir()
            for f in ('Cargo.toml','Cargo.lock'):
                shutil.copyfile(src/f,dst/f)
            for code in parts:
                match=re.match(r'// (src/[a-z_]+\.rs)\n',code)
                if not match or (dst/match[1]).exists():
                    break
                (dst/match[1]).write_text(code+'\n')
            else:
                env=dict(os.environ,CARGO_TARGET_DIR=str(src/'target'),CARGO_INCREMENTAL='0')
                p=subprocess.run(['cargo','check','--locked','--offline','--tests'],cwd=dst,env=env,
                                 capture_output=True,text=True,timeout=180)
                data['projects'][rid]={'passed':p.returncode==0,'parts':len(parts),
                                       'errors':p.stderr[-800:] if p.returncode else ''}
    REPORT.write_text(json.dumps(data, indent=2)+'\n')


def quarantined():
    data=json.loads(REPORT.read_text())
    digests = {hashlib.sha256(k.encode()).hexdigest():v for k,v in blocks().items()}
    if data['inputs'] != inputs() or {x['sha256']: x['rows'] for x in data['checks']} != digests:
        raise ValueError('Inherited inputs changed. Run pipeline/v4_inherited_rust.py again.')
    return {rid for row in data['checks'] if not row['passed'] for rid in row['rows'] if not data.get('projects',{}).get(rid,{}).get('passed')}


if __name__=='__main__':
    import sys
    if '--projects-only' not in sys.argv:
        run()
    projects()
    print('Quarantined rows',len(quarantined()))
