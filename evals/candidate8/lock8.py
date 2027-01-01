"""Verify the candidate source, launch recipe, corpus metadata and rehearsal inputs before execution."""
import hashlib,json,sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
LOCK=HERE/'release.json'

def manifest():
    files=[ROOT/s for s in ('runpod_v4_candidate8.sh','tools/v4_candidate.py','tests/test_candidate8.py',
                 'sft.py','v4_policy.py','rlvr_grpo_v3.py','dpo_train_v4.py','pipeline/v4_host_smoke.py')]
    files.extend(f for f in HERE.iterdir() if f!=LOCK and f.suffix in {'.py','.json','.cjs','.html'})
    files.extend((HERE.parent/'candidate7').glob('*.py'))
    files.extend((ROOT/'data/sakae_mini_v4_candidate8').glob('*.json'))
    d=ROOT/'reports/candidate8'
    files.extend(d/n for n in ('tokens.json','overlap.json','runs.json','tiny.json','controls.json','drysft','drydpo','dryrl','production.log'))
    files.extend((d/'regress').glob('*.grade.json'))
    result={}
    for p in sorted(files):
        if not p.is_file() or p.resolve()!=p:raise ValueError('Missing or linked '+str(p))
        with p.open('rb') as f:result[str(p.relative_to(ROOT))]=hashlib.file_digest(f,'sha256').hexdigest()
    return result

def verify():
    if LOCK.resolve()!=LOCK:raise ValueError('Linked release')
    existing=json.loads(LOCK.read_bytes())
    active=manifest()
    if existing!=active:raise ValueError('Release drift '+str([k for k in existing.keys()|active.keys() if existing.get(k)!=active.get(k)]))
    print('Verified',len(existing),'release files')

if __name__=='__main__':
    if sys.argv[1:]==['seal']:
        with LOCK.open('x') as f:json.dump(manifest(),f,indent=2,sort_keys=True);f.write('\n')
    elif sys.argv[1:]:raise ValueError('Invalid mode')
    verify()
