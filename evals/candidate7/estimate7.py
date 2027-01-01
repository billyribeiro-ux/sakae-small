"""Scenario math. Only the receipts, rate snapshots, and tokenizer counts are measurements."""
import math
from integrate7 import OUT,ROOT,NEW,read,save,require,filehash

def prices():
    a=read(OUT/'sakae_mini_v3_google_clean.tokens.json')
    b=read(OUT/'sakae_mini_v4_candidate7.tokens.json')
    base=read(OUT/'timings.json')
    c=read(OUT/'quotes.json')
    measured=read(ROOT/'reports/round6/fresh.json')
    last=read(ROOT/'reports/continuation/pod3.json')['run']
    require(b['train']['hash']==filehash(NEW/'sft_train.jsonl') and b['dpo']['hash']==filehash(NEW/'dpo_v4_train.jsonl')
            and b['valid']['hash']==filehash(NEW/'sft_valid.jsonl'),'cost data drift')
    require(base['train_rows']==a['train']['rows'] and base['revision']==read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],'base mismatch')
    require(measured['device']==last['gpu']=='NVIDIA H100 NVL' and len(measured['decisions'])==38 and
            len(read(ROOT/'reports/v4_matched_manifest.json')['tasks'])==315,'baseline drift')
    disk=88*.10/730
    a100=c['secure_usd_hour']['NVIDIA A100-SXM4-80GB']+disk
    h100=c['secure_usd_hour']['NVIDIA H100 NVL']+disk
    # Keep initialization and validation overhead fixed in the first estimate.
    # The higher scenario uses full elapsed/token, then a margin for longer sequences.
    overhead=base['first_step_seconds']+5*(base['sft_seconds']-base['last_step_seconds'])
    train=(base['sft_seconds']-overhead)/a['train']['tokens']/3600
    all_time=base['sft_seconds']/a['train']['tokens']/3600
    rl=64*base['rl_seconds']/base['rl_updates']/3600
    check=measured['elapsed']/3600
    smoke=last['elapsed']/3600
    stages={}
    def add(name,rate,lo,hi):
        stages[name]=dict(gpu='A100 SXM' if rate==a100 else 'H100 NVL',hours=[lo,hi],usd=[rate*lo,rate*hi])
    add('disposable_cuda',h100,smoke,1.5*smoke)
    add('setup_reload_transfer',a100,.5,1.5)
    add('sft',a100,train*b['train']['tokens']+overhead/3600,1.35*all_time*b['train']['tokens'])
    add('dpo',a100,1.5*train*b['dpo']['tokens'],2.5*all_time*b['dpo']['tokens'])
    add('rlvr',a100,rl,rl*2)
    add('three_38_task_screens',h100,3*check,3*check*1.5)
    add('one_final_315_and_14_redteam',h100,329*check/38,329*check/38*1.5)
    def total(keys):
        return [round(sum(stages[k]['usd'][i] for k in keys),2) for i in (0,1)]
    total_cost=total(stages)
    return dict(stages=stages,cloud_including_evaluation=total_cost,
                cloud_if_all_inference_local=total(list(stages)[:5]),
                evaluation_only=total(list(stages)[5:]),planning_cap_usd=5*math.ceil(total_cost[1]*1.2/5),
                allocated_hours=[sum(x['hours'][i] for x in stages.values()) for i in (0,1)],
                unit='USD for one attempt, excluding prior charges and non-RunPod services',
                seconds_38=measured['elapsed'],seconds_smoke=last['elapsed'],disk_per_gpu_hour=disk)

if __name__=='__main__':
    result=prices()
    save(OUT/'estimate.json',result)
    print({k:v for k,v in result.items() if k!='stages'})
