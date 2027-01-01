"""Append verified visual data without changing any previously released bytes."""
import tempfile,shutil
from controls import verify
from overlap8 import check,prev
from lessons import *
import v4_ready as ready
from v4_quality import verify_inputs
from base6 import BANK,RECEIPT,rows,require,filehash,put
DATA=ROOT/'data/sakae_mini_v4_candidate8'
PARENT=prev.NEW
RAW=prev.RAW
SFT,DPO,VALID=prev.SFT,prev.DPO,prev.VALID
def evidence():
    need(verify()==read(REPORT/'controls.json'),'stale visual evidence')
    overlap=read(REPORT/'overlap.json')
    need(check()==overlap['inputs'] and len(overlap['scans'])==2 and
         max(overlap['history'],*(s['highest'] for s in overlap['scans']))<.8,'overlap proof')
    return dict(browser=stamp(REPORT/'controls.json'),overlap=stamp(REPORT/'overlap.json'))
def material():
    parent=verify_inputs(PARENT,PARENT/BANK)
    h=stamp(PARENT/RECEIPT)
    need(h=='5f6633469008ba98d155404e83c3412b85dd7b0693a84e44ac30cd12cadde3dc','parent changed')
    raw={k:(PARENT/k).read_bytes() for k in (SFT,DPO,VALID,BANK)}
    s,p=map(prev.encode,delta())
    raw[SFT]+=s;raw[DPO]+=p
    doc=dict(parent,schema='sakae-mini-v4-ready-10',parent=h,final_train_rows=5280,dpo_pairs=1920,
             train_sha256=sha(raw[SFT]),dpo_sha256=sha(raw[DPO]),additions=dict(sft=16,dpo=15,sft_sha256=sha(s),dpo_sha256=sha(p),verification=evidence()))
    doc['post_audit_train']=dict(passed=True,sha256=doc['train_sha256'],base_audit=parent['train_sha256'],additions=doc['additions']['verification']['browser'])
    return raw,doc
def validate(folder=DATA):
    prev.validate()
    raw,doc=material()
    need(doc==verify_inputs(folder,folder/BANK),'receipt')
    for k,n in [(SFT,5280),(DPO,1920),(VALID,547),(BANK,192)]:
        need((folder/k).read_bytes()==raw[k] and len(rows(folder/k))==n,k)
    sim,core=read(folder/'similarity.json'),read(folder/'core.json')
    need(stamp(folder/RECEIPT)==core['receipt']==sim['receipt'] and core['similarity']==stamp(folder/'similarity.json'),'unbound')
    need(sim['training_prompts']==7392 and sim['frozen_checked']==382 and not sim['near_frozen_prompts'] and
        not any(sim['prompt_edges'].values()) and sim['scrubbed_sft_edges']==0,'overlap')
    need(sim['after']['checkpoint_exclusions']==read(PARENT/'similarity.json')['after']['checkpoint_exclusions'],'selection')
    need(core['keep']==[r['id'] for r in rows(folder/SFT)] and core['full']==dict(rows=5280,comparisons=5280*5279//2,edges=0) and not core['deferred'],'core')
    need(len(ready.manifest(folder))==275,'extra file')
    print('Candidate 8 verified',stamp(folder/RECEIPT),flush=True)
def build():
    raw,doc=material()
    with tempfile.TemporaryDirectory(dir=DATA.parent,prefix='.build8-') as tmp:
        folder=Path(tmp)/'release'
        folder.mkdir()
        for k,b in raw.items():(folder/k).write_bytes(b)
        shutil.copytree(PARENT/'vlm_images',folder/'vlm_images')
        ready.write(folder/RECEIPT,doc)
        ready.analyze(folder)
        validate(folder)
        if not DATA.exists():folder.rename(DATA)
        else:need(ready.manifest(folder)==ready.manifest(DATA),'rebuild mismatch')
if __name__=='__main__':
    if sys.argv[1:]==['build']:build()
    else:validate()

