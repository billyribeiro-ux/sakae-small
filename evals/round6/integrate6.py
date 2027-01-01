"""Build a reproducible V4 successor from the immutable 5,246/1,897 release and verified deltas."""
from base6 import *
import shutil
import tempfile
import v4_ready as ready
from v4_quality import verify_inputs

COUNTS={'sft_train.jsonl':5252,'sft_valid.jsonl':547,'dpo_v4_train.jsonl':1897,BANK:192}


def merged():
    from studies5 import samples
    base=verify_inputs(PARENT,PARENT/BANK)
    proof=read(ADD/'verification.json')
    require(proof['parent']==filehash(PARENT/RECEIPT) and proof['file']==filehash(ADD/'sft_additions.jsonl')
            and len(proof['checks'])==6 and rows(ADD/'sft_additions.jsonl')==samples(),'invalid study proof')
    blobs={k:(PARENT/k).read_bytes() for k in COUNTS}
    blobs['sft_train.jsonl']+=(ADD/'sft_additions.jsonl').read_bytes()
    for name,n in COUNTS.items():require(len(blobs[name].splitlines())==n,name)
    return base,blobs


def receipt(base,blobs):
    doc=dict(base,schema='sakae-mini-v4-ready-8',parent=filehash(PARENT/RECEIPT),
        additions=dict(verification=filehash(ADD/'verification.json'),evidence=filehash(OLD/'evidence.json'),
                       sft=6,dpo=0,files={'sft_additions.jsonl':filehash(ADD/'sft_additions.jsonl')}),
        final_train_rows=5252,train_sha256=sha(blobs['sft_train.jsonl']))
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
    require(sim['training_prompts']==7341 and sim['frozen_checked']==382 and not sim['near_frozen_prompts']
            and not any(sim['prompt_edges'].values()) and sim['scrubbed_sft_edges']==0,'corpus overlap')
    require(sim['after']['checkpoint_exclusions']==read(PARENT/'similarity.json')['after']['checkpoint_exclusions'],
            'changed checkpoint panel')
    require(all(core['keep'][i]==r['id'] for i,r in enumerate(rows(folder/'sft_train.jsonl'))) and
            core['full']==dict(rows=5252,comparisons=5252*5251//2,edges=0) and len(core['keep'])==5252
            and not core['deferred'],'missing supervised additions or collisions')
    require(len(ready.manifest(folder))==275,'unexpected contents')


def build(folder):
    import subprocess
    subprocess.run([sys.executable,PREV/'evidence5.py'],cwd=ROOT,check=True)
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

