"""Independent checks of the merged training view, negative controls and host rehearsal."""
import sys
import json
import subprocess
from pathlib import Path

import pytest
import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'runtime'),str(ROOT/'tests'),str(ROOT)]
import v4_ready as package
import v4_host_smoke as smoke
import stack_examples as examples
from test_v4_training import tiny
from grade_ship_auditor import validate_auditor_response
from v4_quality import apply_patch
from v4_workshop_gate import validate


def test_exact_fixtures_and_repairs():
    supervised,pairs,ledger=package.additions()
    assert len(ledger)==26 and len(supervised)==len(pairs)==52
    s={row['id']:row for row in supervised}
    d={row['id']:row for row in pairs}
    for unit in package.UNITS:
        key='ready_'+unit.name+'_'
        code=s[key+'implement']['messages'][-1]['content'].split('\n',1)[1].rsplit('\n',1)[0]
        assert code==unit.source
        assert len(set([code,unit.mutated(0),unit.mutated(1)]))==3
        review=s[key+'review']['messages']
        fix,clean=d[key+'fix'],d[key+'clean']
        assert json.loads(fix['rejected'])==json.loads(clean['chosen'])==package.PASS
        for prompt,text,expected in [(review[1]['content'],review[2]['content'],code),
             (fix['prompt_messages'][-1]['content'],fix['chosen'],code),
             (clean['prompt_messages'][-1]['content'],clean['rejected'],unit.mutated(0))]:
            obj=json.loads(text)
            assert not validate_auditor_response(obj)
            assert obj['verdict']=='FAIL' and obj['regression_test_patch'].strip()
            assert apply_patch(prompt,obj)==expected
        if unit in package.FRONT:
            row=s[key+'implement']
            from PIL import Image
            images=[m['image'] for m in row['messages'][1]['content'] if m['type']=='image']
            assert images==row['images']
            for path,width in zip(images,[390,1280],strict=True):
                with Image.open(package.OUT/'vlm_images'/path) as im:
                    assert im.size==(width,800)
                    im.verify()


@pytest.mark.parametrize('group',['web','engine','server','systems'])
def test_missing_and_misreported_control(group):
    for mode in ('deleted','mislabeled','unobserved'):
        evidence=package.load(package.CHECK)
        rows=evidence[group]['records']
        field='fault' if group=='web' else 'mutation'
        probe=next(r for r in rows if r[field])
        if mode=='deleted':
            rows.remove(probe)
        elif mode=='mislabeled':
            probe[field]='never_tested'
        else:
            probe[{'web':'failed','engine':'failures','systems':'failures','server':'defects'}[group]]=[]
        with pytest.raises(ValueError):
            validate(evidence)


def test_all_training_rows_and_splits():
    receipt,token=package.verify_material(package.OUT)
    assert receipt['dpo_pairs']==1881
    assert (receipt['final_train_rows'],receipt['final_valid_rows'])==(5215,547)
    assert set(token['host_probes'])=={'train','vision','dpo'}
    assert len(package.manifest(package.OUT))==275
    coverage=package.counts(package.OUT)
    assert coverage['dpo_prompt_forms']==coverage['dpo']['pair_forms']==1881
    assert coverage['clean_preferences']==86
    assert len(coverage['rlvr_by_track'])==6
    assert set(coverage['rlvr_by_track'].values())=={32}


@pytest.mark.parametrize('split,key,value',[
    ('train','filtered',1),('valid','min_labels',0),('train','images',322),
    ('dpo','pairs',1880),('train','max_length',24577),('dpo','max_length',20481)])
def test_bad_processor_record(split,key,value):
    token=package.load(package.TOKENS)
    token[split][key]=value
    with pytest.raises(ValueError):
        package.check_tokens(token,package.load(package.OUT/package.RECEIPT),token['receipt'])


@pytest.mark.parametrize('track,request_text,unit',[
    (examples.WEB,'A native View Transition between tabs with keyboard support and reduced motion','Passage'),
    (examples.WEB,'Scroll horizontally using Lenis, ScrollTrigger, GSAP and a single clock.','Ribbon'),
    (examples.WEB,'Use GSAP Flip to animate a contact sheet changing layout.','Contact'),
    (examples.GPU,'Three.js instanced mesh rotating Svelte 5 viewer with lighting and controls','Reef'),
    (examples.GPU,'Show a TSL material using three/webgpu in Svelte','Mineral'),
    (examples.GPU,'Svelte WebGL2 raymarching shader with context recovery, pause button and poster','Orbit'),
    (examples.GPU,'Release shared geometry and material maps once in Three.js, except borrowed resources','ownership'),
    (examples.DB,'SvelteKit POST with a Drizzle transaction, outbox and ETag','Publish'),
    (examples.DB,'A SvelteKit form action to validate a title and rename a draft','Title'),
    (examples.DB,'Use a cursor with GET and drizzle for private paginated results','Digest')])
def test_retrieval(track,request_text,unit):
    query=[dict(role='user',content=request_text)]
    key,messages=examples.augment(track,query,ready=True)
    assert key=='ready_'+unit+'_implement'
    assert messages[-1]==query[0] and 'desktop references' not in messages[0]['content']
    assert next(u for u in package.UNITS if u.name==unit).source in messages[1]['content']


def test_launcher_rejects_ambiguous_modes():
    for args in (['--smok-only'],['--verify-only','--train']):
        assert subprocess.run(['bash',str(ROOT/'runpod_v4_apex_pipeline.sh'),*args]).returncode==2


def test_no_unisolated_host_run(monkeypatch):
    monkeypatch.delenv('SAKAE_RUST_SANDBOX',raising=False)
    with pytest.raises(RuntimeError, match='isolated'):
        smoke.run(package.OUT, package.BANK,64,128)


def test_disposable_checkpoint_and_multimodal(tmp_path):
    from sft import attach_lora_and_verify
    base=tiny()
    base.config.use_cache=False
    base.activation_checkpointing_enable(activation_checkpointing_kwargs={'use_reentrant':False})
    config=base.config.vision_config
    model=attach_lora_and_verify(base,r=2,lora_alpha=4)
    train={'input_ids':torch.tensor([[1,2,3,4,127]]),'labels':torch.tensor([[-100,-100,-100,4,127]])}
    n=config.spatial_merge_size
    vision=dict(input_ids=torch.tensor([[1,126,124,6,7,127]]),
        labels=torch.tensor([[-100,-100,-100,-100,7,127]]),
        image_grid_thw=torch.tensor([[1,n,n]]),mm_token_type_ids=torch.tensor([[0,0,1,0,0,0]]),
        pixel_values=torch.randn(n*n,config.in_channels*config.temporal_patch_size*config.patch_size**2))
    stats={}
    expected=smoke.trial_sft(model,[('train',train),('vision',vision)],tmp_path,stats)
    policy=smoke.trial_dpo(tiny(), tmp_path, expected, ([1,2,3],[4,5,127],[6,7,127]), stats)
    assert smoke.adapter_digest(policy,'reference')==expected
    assert all(stats[k]['norm']>0 for k in ['train','vision','preference'])
    with pytest.raises(RuntimeError, match='reference'):
        smoke.trial_dpo(tiny(),tmp_path,'mismatch',([1],[2],[3]),{})



def test_context_leak_rejected():
    import v4_remount
    record=package.load(v4_remount.OUT)
    v4_remount.validate(record)
    reef=[x for x in record['records'] if x['name']=='Reef' and x['mode']=='normal']
    assert len(reef)==5 and all(r['contextReleased']==1 for r in reef)
    initial=package.load(package.REPORT/'v4_remount_initial.json')['records']
    before=next(r for r in initial if r['name']=='Reef' and r['iteration']==4)
    assert before['outstanding']['Texture']==20 and before['outstanding']['Framebuffer']==15
    reef[-1]['outstanding']['Framebuffer']=1
    with pytest.raises(ValueError):
        v4_remount.validate(record)


def test_preference_stage_guard(tmp_path):
    source=(ROOT/'runpod_v4_apex_pipeline.sh').read_text()
    check=source.split('python3 - "$DPO_OUT_DIR" "$DPO_TRAIN_JSONL" <<\'CHECK\'\n')[1].split('\nCHECK')[0]
    panel=dict(ids=list(range(24)),mean_nll=.6)
    pairs=package.OUT/'dpo_v4_train.jsonl'
    steps=(len(pairs.read_bytes().splitlines())+15)//16
    assert steps==118 and len(pairs.read_bytes().splitlines())%16==9
    receipt=dict(steps_completed=steps,dpo_sha256=package.fingerprint(pairs),density_adjusted_pairs=0,
         skipped_overlong=0,sft_probe=panel,dpo_probe=panel,batch_conflicts={'after':0},
         intermediate_probes=[dict(panel,step=i) for i in range(8,steps+1,8)])
    for delta in ({},{'steps_completed':steps-1},{'dpo_sha256':'stale'},{'skipped_overlong':1},
                  {'dpo_probe':dict(panel,mean_nll=float('nan'))},{'intermediate_probes':[]}):
        (tmp_path/'DPO_V4_RECEIPT.json').write_text(json.dumps(receipt|delta))
        p=subprocess.run([sys.executable,'-',str(tmp_path),str(pairs)],input=check,text=True,capture_output=True)
        assert (p.returncode==0)==(not delta),p.stderr


def test_group_rehearsal_uses_eight_and_masks_eos(tmp_path,monkeypatch):
    from sft import attach_lora_and_verify
    model=attach_lora_and_verify(tiny(),r=2,lora_alpha=4)
    class Tokenizer:
        eos_token_id=127
        def apply_chat_template(self,msgs,**kwargs):return msgs[-1]['content']
        def encode(self,text,**kwargs):return [1,2,3]
        def decode(self,seq,**kwargs):
            assert seq==[4,5]
            return 'no source block'
    def generate(**kw):
        assert kw['input_ids'].shape==(8,3) and kw['max_new_tokens']==2048
        return torch.tensor([[1,2,3,4,5,127,127]]*8)
    monkeypatch.setattr(model,'generate',generate)
    stats={}
    smoke.trial_rollout(model,Tokenizer(),package.read(package.BANK),stats)
    assert len(stats['generation']['rewards'])==8 and not stats['generation']['nonconstant']

