"""Build a reproducible V4 successor from the immutable 5,215/1,881 release and verified deltas."""
from shared import *
import shutil
import tempfile
import v4_ready as ready
from v4_quality import verify_inputs

BANK='rlvr_v4_prompts.jsonl'
DELTA={'sft_train.jsonl':'sft_additions.jsonl','dpo_v4_train.jsonl':'dpo_additions.jsonl'}
COUNTS={'sft_train.jsonl':5246,'sft_valid.jsonl':547,'dpo_v4_train.jsonl':1897,BANK:192}


def merged():
    base=verify_inputs(PARENT,PARENT/BANK)
    proof=read(ADD/'verification.json')
    require(filehash(PARENT/RECEIPT)==proof['inputs'][str((PARENT/RECEIPT).relative_to(ROOT))],'parent changed')
    blobs={}
    for name,n in COUNTS.items():
        parent=(PARENT/name).read_bytes()
        expected=proof['variant']['counts'][name]
        raw=parent+((ADD/DELTA[name]).read_bytes() if name in DELTA else b'')
        require(sha(parent)==expected['parent'] and sha(raw)==expected['candidate'] and
                len(raw.splitlines())==expected['rows']==n,name+' proof mismatch')
        blobs[name]=raw
    return base,blobs


def receipt(base,blobs):
    doc=dict(base,schema='sakae-mini-v4-ready-7',parent=filehash(PARENT/RECEIPT),
        additions=dict(verification=filehash(ADD/'verification.json'),evidence=filehash(ROOT/'reports/round4/evidence.json'),
                       sft=31,dpo=16,files={k:filehash(ADD/k) for k in DELTA.values()}),
        dpo_pairs=1897,dpo_sha256=sha(blobs['dpo_v4_train.jsonl']),final_train_rows=5246,
        train_sha256=sha(blobs['sft_train.jsonl']))
    doc['post_audit_train']=dict(passed=True,sha256=doc['train_sha256'],base_audit=base['train_sha256'],
                                  additions=doc['additions']['verification'])
    return doc


def validate(folder):
    base,blobs=merged()
    cert=verify_inputs(folder,folder/BANK)
    require(cert==receipt(base,blobs),'release receipt differs')
    for k,b in blobs.items():require((folder/k).read_bytes()==b,k)
    sim,core=read(folder/'similarity.json'),read(folder/'core.json')
    stamp=filehash(folder/RECEIPT)
    require(stamp==core['receipt']==sim['receipt'] and core['similarity']==filehash(folder/'similarity.json'),'metadata binding')
    require(sim['training_prompts']==7335 and sim['frozen_checked']==382 and not sim['near_frozen_prompts']
            and not any(sim['prompt_edges'].values()) and sim['scrubbed_sft_edges']==0,'corpus overlap')
    require(sim['after']['checkpoint_exclusions']==read(PARENT/'similarity.json')['after']['checkpoint_exclusions'],
            'changed checkpoint panel')
    require(all(core['keep'][i]==r['id'] for i,r in enumerate(rows(folder/'sft_train.jsonl'))) and
            core['full']==dict(rows=5246,comparisons=5246*5245//2,edges=0) and len(core['keep'])==5246
            and not core['deferred'],'missing supervised additions or collisions')
    require(len(ready.manifest(folder))==275,'unexpected contents')


def build(folder):
    import subprocess
    subprocess.run([sys.executable,PREV/'evidence.py'],cwd=ROOT,check=True)
    base,blobs=merged()
    folder.mkdir()
    for k,b in blobs.items():(folder/k).write_bytes(b)
    shutil.copytree(PARENT/'vlm_images',folder/'vlm_images')
    ready.write(folder/RECEIPT,receipt(base,blobs))
    ready.analyze(folder)
    validate(folder)


if __name__=='__main__':
    if sys.argv[1]=='verify':validate(DATA)
    else:
        require(sys.argv[1] in ('publish','rebuild'),'mode')
        with tempfile.TemporaryDirectory(dir=DATA.parent,prefix='.v4-build-') as tmp:
            generated=Path(tmp)/'release'
            build(generated)
            if sys.argv[1]=='publish':
                if DATA.exists():raise FileExistsError(DATA)
                generated.rename(DATA)
            else:require(ready.manifest(generated)==ready.manifest(DATA),'nonreproducible release')
        print('Verified',COUNTS,'files',len(ready.manifest(DATA)))

