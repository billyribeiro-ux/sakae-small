"""Verify smoke, receipts and trained checkpoints against the locked Candidate 8 release."""
import math,subprocess,json,os
from dataset8 import *
from base6 import panel
import base6
sys.path.insert(0,str(ROOT/'tools'))
from v4_candidate import request_packet,validate_events,REVISION
RELEASE=HERE/'release.json'
HOST_LOG=ROOT/'exports/v4_candidate8_host_smoke.log'
RECEIPTS={'sft':'SFT_RECEIPT.json','dpo':'DPO_V4_RECEIPT.json','rl':'RLVR_V3_RECEIPT.json'}
def preflight(**kwargs):
    subprocess.run(['bash','runpod_v4_candidate8.sh','--verify-only'],cwd=ROOT,check=True)
def positive(n):
    return type(n) in (int,float) and math.isfinite(n) and n>0


def check_smoke(stats):
    """Check the exact rehearsal, including the original independent Rust and optimizer tests."""
    from v4_host_smoke import acceptance,behavior_passed
    probes=read(REPORT/'tokens.json')['host_probes']
    require(isinstance(stats,dict),'smoke format')
    require(stats['revision']==REVISION and stats['receipt']==filehash(DATA/RECEIPT)
            and stats['bank']==filehash(DATA/BANK) and (stats['rank'],stats['alpha'])==(64,128)
            and stats['probes']==probes and stats['temporary_adapter_removed'] is True,'smoke identity')
    for k in ['train','vision']:
        require(stats[k]['tokens']==probes[k]['length'],'smoke lengths')
    for r in [stats['train'],stats['vision'],stats['preference'],*stats['additional_sft']]:
        require(positive(r['loss']) and positive(r['norm']),'smoke optimizer')
    require([b['rows'] for b in stats['additional_sft']]==[16,16,12,12,16,16,15,6,12,16] and len(stats['additional_dpo'])==16
            and positive(stats['additional_dpo_norm']) and all(positive(v['loss']) for v in stats['additional_dpo'].values()),
            'smoke coverage')
    for name,count in [('new_dpo',8),('studio_dpo',16)]:
        require(len(stats[name])==count and positive(stats[name+'_norm']) and
                all(positive(x['loss']) for x in stats[name].values()),'new preferences')
    older=prev.delta()[1]
    from shared import ADD
    require(set(stats['additional_dpo'])=={x['id'] for x in rows(ADD/'dpo_additions.jsonl')},'preference coverage')
    require(set(stats['new_dpo'])=={r['id'] for r in older} and
            set(stats['studio_dpo'])=={r['id'] for r in [older[0],*delta()[1]]},'missing preferences')
    attempts={r['kind']:r for r in stats['attempts']}
    require(len(attempts)==len(stats['attempts']) and set(attempts)<=
            {'build','revision','bug_fix','bug_revision','shared_repair'},'duplicate or unexpected groups')
    actual={key:acceptance(attempts[key],attempts.get(retry))
            for key,retry in [('build','revision'),('bug_fix','bug_revision')]}
    require(actual==stats['acceptance'] and behavior_passed(actual) and stats['behavior_passed'] is True,
            'require 8/8 in both Rust exercises within one feedback turn')
    require(stats['positive_update_group'] is True and stats['reference_verified'] is True
            and stats['passed'] is True and len(stats['rl_updates'])==2,'unverified RL update')
    group=attempts[stats['update_source']]
    require(group==stats['generation'] and group['kind'] in ('build','bug_fix','shared_repair')
            and len(group['passed'])==len(group['rewards'])==8 and any(group['passed'])
            and all(math.isfinite(x) for x in group['rewards']) and len(set(group['rewards']))>1,'unusable reward group')
    for step in stats['rl_updates']:
        require(positive(step['norm']) and math.isfinite(step['loss']) and math.isfinite(step['kl'])
                and math.isfinite(step['kl_ema']) and 0<=step['kl_ema']<=.012,'invalid RL update')
    return actual


def verify_sft(r):
    cfg=dict(schema='sakae-small-sft-receipt-v5',training_mode='lora',base_model='Qwen/Qwen3.5-9B',
             base_revision=REVISION,lora_r=64,lora_alpha=128,lora_modules=248,lora_tensors=496,
             visual_lora_tensors=0,mtp_lora_tensors=0,total_train_rows=5280,opt_steps=495,epochs=1.5,
             max_seq_len=24576,selection_rows=424,density_adjusted_rows=0,skipped_rows=0,
             peak_lr=2.5e-5,resume_adapter=None)
    require(all(r[k]==v for k,v in cfg.items()),'wrong training run or incomplete SFT')
    require(r['batch_conflicts']==read(REPORT/'runs.json')['runs'][0]['batch_conflicts'],'SFT batch drift')
    require(all(positive(r[k]) for k in ('best_val_loss','init_val_loss','final_val_loss'))
            and r['best_val_loss']<r['init_val_loss'] and 0<r['saved_best_step']<=r['opt_steps'],'no validation gain')



def verify_dpo(r):
    require(r['dpo_sha256']==stamp(DATA/DPO) and r['steps_completed']==120 and not r['skipped_overlong']
            and r['density_adjusted_pairs']==0 and r['batch_conflicts']==read(REPORT/'runs.json')['runs'][1]['batch_conflicts'],'DPO coverage')
    probes=r['intermediate_probes']
    require([p['step'] for p in probes]==list(range(8,121,8)),'DPO cadence')
    ids=r['sft_probe']['ids']
    require(len(set(ids))==len(ids)==24 and all(p['ids']==ids and positive(p['mean_nll'])
        for p in probes+[r['sft_probe'],r['dpo_probe']]),'probe drift')
    require(r['dpo_probe']['mean_nll']<=r['sft_probe']['mean_nll'],'DPO regression')
def verify_rl(r):
    from collections import Counter
    tracks={x['track'] for x in rows(DATA/BANK)}
    hist=r['history']
    require(r['status']=='complete' and r['steps_completed']==len(hist)==64 and
            r['updates']==Counter(h['track'] for h in hist) and set(r['updates'])==tracks,'RL coverage')
    require(0<=r['final_kl_ema']<=.012 and r['final_kl_ema']==round(hist[-1]['kl_ema'],4) and all(h['step']==i and positive(h['grad_norm']) and
            math.isfinite(h['mean_reward']) and math.isfinite(h['kl']) and 0<=h['kl_ema']<=.012
            and (i%8 or positive(h['probe']['mean_nll'])) for i,h in enumerate(hist,1)),'invalid RL update')

def identity(folder,stage=None):
    if stage is None:stage=read(folder/'candidate.json')['stage']
    receipt=RECEIPTS[stage]
    names=[receipt,'adapter_model.safetensors','adapter_config.json','smoke.json','validation8.json']
    for name in names:
        p=folder/name
        require(p.is_file() and p.stat().st_size>0 and p.resolve()==p.absolute(),'missing or linked '+name)
    if stage!='sft':
        names.append('parent8.json')
        parent=read(folder/'parent8.json')
        require(not (folder/'parent8.json').is_symlink() and parent['stage']=={'rl':'dpo','dpo':'sft'}[stage]
                and parent['corpus']==stamp(DATA/RECEIPT) and parent['release']==stamp(RELEASE),'parent')
    r=read(folder/receipt)
    dict(sft=verify_sft,dpo=verify_dpo,rl=verify_rl)[stage](r)
    check_smoke(read(folder/'smoke.json'))
    cfg=read(folder/'adapter_config.json')
    require(cfg['r']==64 and cfg['lora_alpha']==128 and cfg['peft_type']=='LORA','adapter config')
    val=read(folder/'validation8.json')
    require(val['corpus']==stamp(DATA/RECEIPT) and val['adapter']==stamp(folder/names[1])
         and val['rows']==547 and val['selection']==424 and positive(val['score'])
         and all(positive(v) for v in val['domains'].values())
         and all('cohort/'+k in val['domains'] for k in ('clean','distinct','related','all')),'validation')
    if stage=='sft':require(val['score']<r['init_val_loss'],'selected adapter regression')
    return dict(stage=stage,model=REVISION,release=stamp(RELEASE),corpus=stamp(DATA/RECEIPT),
                artifacts={name:stamp(folder/name) for name in names})
def smoke():
    result,=[json.loads(s.removeprefix('V4_SMOKE_RESULT ')) for s in HOST_LOG.read_text().splitlines()
             if s.startswith('V4_SMOKE_RESULT ')]
    check_smoke(result)
    return result
def record(stage,folder,parent=None):
    put(folder/'smoke.json',smoke())
    if parent:
        verify_parent(parent,stage)
        require(stamp(parent/'adapter_model.safetensors')!=stamp(folder/'adapter_model.safetensors'),'no weight update')
        field='sft_adapter' if stage=='dpo' else 'init_adapter'
        require(Path(read(folder/RECEIPTS[stage])[field])==parent,'wrong parent')
        if stage=='dpo':
            require(read(folder/'validation8.json')['score']<=read(parent/'validation8.json')['score'],'full DPO regression')
        put(folder/'parent8.json',read(parent/'candidate.json'))
    put(folder/'candidate.json',identity(folder,stage))
def verify_parent(folder,next_stage):
    stage={'dpo':'sft','rl':'dpo'}[next_stage]
    require(identity(folder,stage)==read(folder/'candidate.json'),'upstream checkpoint drift')

def generate(folder):
    preflight(archive=False)
    from peft import PeftModel
    import torch,gpu6
    from transformers import AutoModelForImageTextToText,AutoTokenizer
    from v4_gpu_cache import verify
    candidate=identity(folder)
    require(candidate==read(folder/'candidate.json'),'adapter drift')
    require('H100' in torch.cuda.get_device_name() and torch.cuda.is_bf16_supported(including_emulation=False),'H100 BF16 required')
    hub=Path(os.environ['HF_HUB_CACHE'])
    for repo in read(ROOT/'reports/v4_gpu_cache.json'):verify(hub,repo)
    path=hub/'models--Qwen--Qwen3.5-9B'/'snapshots'/REVISION
    packet=request_packet()
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True)
    base=AutoModelForImageTextToText.from_pretrained(path,device_map={'':'cuda:0'},local_files_only=True,
        dtype=torch.bfloat16,attn_implementation='sdpa')
    model=PeftModel.from_pretrained(base,str(folder),is_trainable=False,local_files_only=True).eval()
    require(model.active_adapter=='default' and not any(p.requires_grad for p in model.parameters()),'adapter inactive')
    events=[]
    # Reserve the run before decoding. Partial and duplicate runs cannot be graded.
    put(folder/'attempt.json',dict(candidate=digest(candidate),packet=digest(packet)))
    gpu6.send=lambda **event:events.append(event)
    gpu6.run(model,tok,packet)
    validate_events(events,packet)
    require(identity(folder)==candidate,'candidate changed during inference')
    put(folder/'responses.json',dict(candidate=digest(candidate),packet=digest(packet),events=events))


def summarize(trials):
    tasks=panel('fresh')
    require(len(trials)==38 and [r['id'] for r in trials]==[t['id'] for t in tasks]
            and all(type(r['passed']) is bool for r in trials),'incomplete or reordered trials')
    primary=sum(r['passed'] for r in trials[:32])
    project=sum(r['passed'] for r in trials[32:])
    return dict(primary=primary,project=project,total=primary+project,
                trained_panel_passed=primary==32 and project==6,known_panel=True,serving_authorized=False)


def grade(folder):
    import score6
    preflight()
    candidate=identity(folder)
    require(candidate==read(folder/'candidate.json'),'wrong adapter')
    packet=request_packet()
    attempt=dict(candidate=digest(candidate),packet=digest(packet))
    responses=read(folder/'responses.json')
    require(attempt==read(folder/'attempt.json') and responses==dict(attempt,events=responses['events']),'wrong run')
    answers=validate_events(responses['events'],packet)
    oracle=read(base6.HERE/'private.json')
    folder_out=folder/'graded'
    folder_out.mkdir(exist_ok=False)
    trials=[]
    for t,e in zip(panel('fresh'),answers,strict=True):
        k=t['id']
        g=score6.judge(t,e['text'],oracle[k],folder_out,True)
        expected=dict(agent='correct_action',rust_build='cargo_test',rust_repair='cargo_test',
                      wasm32='native_test_and_wasm_export').get(t['track'],'behavior_verified')
        require(g['passed'] is (g['reason']==expected),k+' verdict')
        if expected=='behavior_verified' and g['passed']:
            count=1 if t['track'] in ('ts_repair','shipping','review') else 3 if t['track']=='3d' else 9
            require(len(g['runs'])==count and not g['warnings'] and
                    all(not (r['network'] or r['errors'] or r['issues']) for r in g['runs']),k+' behavior')
        for r in g.get('runs',[]):score6.checks.verify_frames(r['frames'],folder_out/'frames')
        put(folder_out/(k+'.json'),g)
        trials.append(dict(id=k,answer=digest(e),grade=digest(g),passed=g['passed']))
    result=summarize(trials)
    put(folder_out/'panel.json',dict(attempt,result=result,responses=digest(responses),trials=trials))
    print(result)
    require(result['trained_panel_passed'],'trained checkpoint below 38/38')



if __name__=='__main__':
    cmd,*args=sys.argv[1:]
    if cmd=='smoke':smoke()
    elif cmd=='record':record(args[0],*(Path(x) for x in args[1:]))
    elif cmd=='parent':verify_parent(Path(args[0]),args[1])
    elif cmd in ('grade','generate'):globals()[cmd](Path(args[0]).resolve())
    else:raise SystemExit('Expected smoke, parent, record, generate or grade')
