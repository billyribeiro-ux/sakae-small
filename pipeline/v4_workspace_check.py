"""Repository file audit. Never execute trainers or modify weights."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tomllib
from collections import Counter

ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'reports/workspace_files.json'
EXCLUDE={'.git','.div-check','.specialist','.v4ready','node_modules','.agents','.codex','.aws','skills','target','__pycache__',
         '.venv','.venv-v4','.svelte-kit','.pytest_cache','.ruff_cache'}


def audit(p):
    if p.is_symlink():
        if not p.exists():
            raise ValueError('broken symlink')
        return 'symlink'
    if p.suffix=='.py':
        compile(p.read_bytes(),str(p),'exec')
        return 'python syntax'
    if p.suffix in ['.sh','.cjs','.mjs']:
        command=['bash','-n'] if p.suffix=='.sh' else ['node','--check']
        subprocess.run([*command,p],check=True,timeout=20)
        return 'shell syntax' if p.suffix=='.sh' else 'node syntax'
    if p.suffix=='.json':
        json.loads(p.read_bytes())
        return 'json'
    if p.suffix=='.jsonl':
        with p.open('rb') as f:
            for line in f:
                json.loads(line)
        return 'jsonl'
    if p.suffix=='.toml' or p.name=='Cargo.lock':
        tomllib.loads(p.read_text())
        return 'toml'
    if p.suffix=='.png':
        from PIL import Image
        with Image.open(p) as image:
            image.load()
        return 'png decode'
    if p.suffix=='.safetensors':
        from safetensors import safe_open
        import numpy as np
        with safe_open(p,framework='np') as f:
            for k in f.keys():
                tensor=f.get_tensor(k)
                if not np.isfinite(tensor).all():
                    raise ValueError('nonfinite '+k)
        return 'tensor check'
    return 'hash'


def main():
    files={}
    checks=Counter()
    errors={}
    for base,dirs,names in os.walk(ROOT):
        dirs[:]=[d for d in dirs if d not in EXCLUDE and not d.startswith('.v4-build-')]
        for name in sorted(names):
            p=Path(base)/name
            if p==OUTPUT or name.startswith('.') or name=='SKILL.md':
                continue
            key=p.relative_to(ROOT).as_posix()
            try:
                check=audit(p)
                checks[check]+=1
                if not p.is_symlink():
                    with p.open('rb') as f:
                        files[key]=[check,hashlib.file_digest(f,'sha256').hexdigest()]
            except Exception as exc:
                errors[key]=str(exc)[:200]
    result={'count':sum(checks.values()),'checks':dict(checks),'errors':errors,'files':files}
    OUTPUT.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print(checks,len(errors),str(errors)[:600])
    return int(bool(errors))


if __name__=='__main__':
    raise SystemExit(main())
