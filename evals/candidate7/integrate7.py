"""Append only verified visual examples. Rebuild the full similarity and schedule metadata."""
import tempfile,shutil,json,sys
import visual7 as v
from base6 import ROOT,DATA,BANK,RECEIPT,rows,read,save,sha,digest,filehash,require
import preferences6 as prev
from v4_quality import verify_inputs
from v4_similarity import grams,targets,question
import v4_ready as ready

NEW=DATA.parent/'sakae_mini_v4_candidate7'
OUT=ROOT/'reports/candidate7'
RAW=ROOT/'exports/.v4round6'
SFT='sft_train.jsonl'
DPO='dpo_v4_train.jsonl'
VALID='sft_valid.jsonl'

def delta():
    lessons=[v.material(k)[0] for k in v.keys()]
    learn=[r for r in lessons if 'messages' in r]
    prefer=prev.rows4()+[r for r in lessons if 'chosen' in r]
    require((len(learn),len(prefer))==(12,8),'coverage')
    return learn,prefer

def screen():
    from seal6 import older
    older.DATA=DATA
    learn,prefer=delta()
    inputs=[dict(id=r['id']+tag,prompt=fn(r)) for r in learn+prefer
            for tag,fn in [('_question',question),('_visible',targets)]]
    # Also screen the rejected side against the entire prior corpus. The chosen
    # sibling is intentionally close, so compare rejected sides in a separate run.
    bad=[dict(id=r['id']+'_rejected',prompt=r['rejected'].split('</think>')[-1]) for r in prefer]
    scans=[older.audit(inputs),older.audit(bad)]
    panels=[t['prompt'] for study in ('firstpass','blind','stackprobe','round3','round4','round5','round6')
                for t in rows(ROOT/'evals'/study/'briefs.jsonl')]
    for d in ('round5/repairs','round6/repairs','round6/followup'):
        panels.extend(p.read_text() for p in (ROOT/'evals'/d).iterdir() if p.is_file())
    candidates=[grams(r['prompt']) for r in inputs+bad]
    high=max(len(a&b)/len(a|b) for a in map(grams,panels) for b in candidates)
    require(high<.8 and all(s['highest']<.8 for s in scans),'near duplicate')
    report=dict(scans=scans,prior_max=high,prior_count=len(panels),inputs=digest(inputs+bad),parent=filehash(DATA/RECEIPT))
    save(OUT/'overlap.json',report)
    print('overlap',high,[s['highest'] for s in scans],flush=True)

def check():
    prev.verify(RAW)
    learn,prefer=delta()
    screen_doc=read(OUT/'overlap.json')
    inputs=[dict(id=r['id']+tag,prompt=fn(r)) for r in learn+prefer
            for tag,fn in [('_question',question),('_visible',targets)]]
    inputs.extend(dict(id=r['id']+'_rejected',prompt=r['rejected'].split('</think>')[-1]) for r in prefer)
    require(screen_doc['parent']==filehash(DATA/RECEIPT) and screen_doc['inputs']==digest(inputs)
            and screen_doc['prior_max']<.8 and len(screen_doc['scans'])==2 and
            all(s['highest']<.8 for s in screen_doc['scans']),'overlap proof')
    return dict(parent=filehash(DATA/RECEIPT),earlier=filehash(prev.OUT/'verification.json'),screen=filehash(OUT/'overlap.json'),
                browser={k:v.check(k,False) for k in v.keys()},sft=digest(learn),dpo=digest(prefer))

def encode(group):
    return ''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in group).encode()

def build_inputs():
    base=verify_inputs(DATA,DATA/BANK)
    require(filehash(DATA/RECEIPT)=='ddaa42176efc4a6553918b2a4da88e710d298cc8923142f470602603a4829ca0','parent changed')
    blobs={k:(DATA/k).read_bytes() for k in (SFT,DPO,VALID,BANK)}
    learn,prefer=delta()
    blobs[SFT]+=encode(learn)
    blobs[DPO]+=encode(prefer)
    doc=dict(base,schema='sakae-mini-v4-ready-9',parent=filehash(DATA/RECEIPT),
             additions=dict(sft=len(learn),dpo=len(prefer),verification=filehash(OUT/'verification.json'),
                            sft_sha256=sha(encode(learn)),dpo_sha256=sha(encode(prefer))),
             final_train_rows=5264,train_sha256=sha(blobs[SFT]),dpo_pairs=1905,dpo_sha256=sha(blobs[DPO]))
    doc['post_audit_train']=dict(passed=True,sha256=doc['train_sha256'],base_audit=base['train_sha256'],
                                  additions=doc['additions']['verification'])
    return blobs,doc

def validate(folder=NEW):
    require(check()==read(OUT/'verification.json'),'visual evidence mismatch')
    blobs,doc=build_inputs()
    require(doc==verify_inputs(folder,folder/BANK),'receipt changed')
    for k,n in [(SFT,5264),(DPO,1905),(VALID,547),(BANK,192)]:
        require((folder/k).read_bytes()==blobs[k] and len(rows(folder/k))==n,k)
    sim,core=read(folder/'similarity.json'),read(folder/'core.json')
    require(filehash(folder/RECEIPT)==core['receipt']==sim['receipt'] and core['similarity']==filehash(folder/'similarity.json'),'unbound')
    require(sim['training_prompts']==7361 and sim['frozen_checked']==382 and not sim['near_frozen_prompts']
        and not any(sim['prompt_edges'].values()) and sim['scrubbed_sft_edges']==0,'corpus overlap')
    require(sim['after']['checkpoint_exclusions']==read(DATA/'similarity.json')['after']['checkpoint_exclusions'],'selection panel changed')
    require(core['keep']==[r['id'] for r in rows(folder/SFT)] and
            core['full']==dict(rows=5264,comparisons=5264*5263//2,edges=0) and not core['deferred'],'core collision')
    require(len(ready.manifest(folder))==275,'extra files')
    print('Verified visual successor',filehash(folder/RECEIPT),flush=True)

def build():
    evidence=check()
    if not (OUT/'verification.json').exists():save(OUT/'verification.json',evidence)
    require(read(OUT/'verification.json')==evidence,'changed proof')
    blobs,doc=build_inputs()
    with tempfile.TemporaryDirectory(dir=NEW.parent,prefix='.build7-') as tmp:
        folder=v.Path(tmp)/'release'
        folder.mkdir()
        for k,b in blobs.items():(folder/k).write_bytes(b)
        shutil.copytree(DATA/'vlm_images',folder/'vlm_images')
        ready.write(folder/RECEIPT,doc)
        ready.analyze(folder)
        validate(folder)
        if not NEW.exists():folder.rename(NEW)
        else:require(ready.manifest(folder)==ready.manifest(NEW),'rebuild differs')
if __name__=='__main__':
    {'screen':screen,'build':build,'verify':validate}[sys.argv[1]]()
