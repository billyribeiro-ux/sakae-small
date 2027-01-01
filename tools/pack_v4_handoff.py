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
OLD=ROOT/'exports/sakae-mini-v4-round6-recovery.zip'
EXPECTED='68f5e3f3907b127edc7fec68a205877f55040640604f37889e4b5cf36ac68930'
OUT=ROOT/'exports/sakae-mini-v4-handoff.zip'


def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def additions():
    for name in ['V4_HANDOFF.md','tools/pack_v4_handoff.py','tools/round6_smoke.py','tools/round6_remote.sh',
                 'tools/round6_transport.py','tools/round6_bootstrap.py','tools/v4_candidate.py',
                 'tools/v4_recovery_check.py','tests/test_round6_policy.py','runtime/v4_candidate/guide.py',
                 'runtime/v4_candidate/permit.py','tests/test_permit_advisory.py']:
        yield ROOT/name
    for d in ['evals/assisted6','reports/assisted6','reports/examples6','reports/rust-prefix','reports/rust-replication','reports/visual-probe','reports/continuation']:
        for f in sorted((ROOT/d).rglob('*')):
            if f.is_file() and f.suffix in {'.py','.log','.md','.json','.png'}:yield f
    for run in ['.v4-smoke6','.v4-smoke6-transport','.v4-smoke6-bootstrap']:
        for item in ['attempt.json','hardware.json','bundle.json']:yield ROOT/'exports'/run/item
    for pattern in ['fresh/*.answer.json','diagnostics/round6/*.json']:
        yield from sorted((ROOT/'exports/.v4round6').glob(pattern))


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
        for script in ['evals/round5/evidence5.py','tools/v4_recovery_check.py']:
            subprocess.run([sys.executable,script],cwd=dest,env=env,check=True)
        checksum=sha(target)
        os.link(target,OUT)
        with require_new.open('x') as f:print(checksum,OUT.name,sep='  ',file=f)
        print('Restored and verified',len(names),OUT.stat().st_size,checksum,flush=True)


if __name__=='__main__':build()
