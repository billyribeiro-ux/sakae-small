"""Build a single self-contained evidence and code snapshot. Verify it outside this checkout."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT/'exports/sakae-mini-v4-candidate7.zip'
EXPECTED='6e7e21928810385fde0411a78b0dc4490ec0cb65e046a3dcb9c00d470e448f3c'
OUT=ROOT/'exports/sakae-mini-v4-candidate8.zip'


def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def additions():
    for name in ['V4_CANDIDATE8.md','tools/pack_candidate8.py','tests/test_candidate8.py','runpod_v4_candidate8.sh',
                 'reports/investigation7/billing.json']:
        yield ROOT/name
    for folder in ['data/sakae_mini_v4_candidate8','reports/candidate8','evals/candidate8','reports/investigation7/pilot']:
        for path in sorted((ROOT/folder).rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts and (path.name in {"drysft","drydpo","dryrl"} or path.suffix in {'.md','.py','.cjs','.html','.svelte','.json','.jsonl','.png','.jpg','.webp','.jpeg','.log','.safetensors'}):
                yield path


def build():
    require_new=OUT.with_suffix('.zip.sha256')
    if sha(OLD)!=EXPECTED or OUT.exists() or require_new.exists():
        raise ValueError('Original archive changed or new output already exists')
    with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
        target=Path(tmp)/OUT.name
        shutil.copyfile(OLD,target)
        target.chmod(0o600)
        with zipfile.ZipFile(target,'a',compression=zipfile.ZIP_DEFLATED,compresslevel=4) as z:
            for path in additions():
                name=str(path.relative_to(ROOT))
                if not path.is_file() or path.is_symlink() or path.resolve()!=path:
                    raise ValueError('Invalid input '+name)
                if name in z.NameToInfo:
                    if z.read(name)!=path.read_bytes():raise ValueError('Sealed content changed '+name)
                    continue
                z.write(path,name)
        dest=Path(tmp)/'restored'
        with zipfile.ZipFile(target) as z:
            names=z.namelist()
            if len(set(names))!=len(names) or any('..' in Path(n).parts or Path(n).is_absolute() for n in names):
                raise ValueError('Archive membership')
            z.extractall(dest)
        env=dict(os.environ,WORKSPACE=str(dest),PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',
                 PATH=str(Path(sys.executable).parent)+os.pathsep+os.environ['PATH'])
        for k in ['PYTHONPATH','DATA_DIR','RL_PROMPTS_JSONL']:env.pop(k,None)
        for path in additions():
            if sha(dest/path.relative_to(ROOT))!=sha(path):raise ValueError('Changed during restore '+str(path))
        for command in [['bash','runpod_v4_candidate8.sh','--verify-only'],
                        [sys.executable,'evals/candidate8/display8.py']]:
            subprocess.run(command,cwd=dest,env=env,check=True)
        checksum=sha(target)
        os.link(target,OUT)
        with require_new.open('x') as f:print(checksum,OUT.name,sep='  ',file=f)
        print('Restored and verified',len(names),OUT.stat().st_size,checksum,flush=True)


if __name__=='__main__':build()
