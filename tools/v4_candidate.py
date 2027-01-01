"""Post-training V4 policy. Historical release6 and all benchmark inputs remain immutable."""
import argparse
import math
from pathlib import Path
import os
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'evals/round6'))
from base6 import DATA, BANK, HERE, RECEIPT, REPORT, digest, filehash, panel, put, read, require, rows, sha
import release6

MANIFEST='f226fd2eeb87c65cb8c60fc8966aea1562df46590272efcac4cb764bd6a59996'
REVISION='c202236235762e1c871ad0ccb60c8ee5ba337b9a'
OUT=ROOT/'exports/sakae_small_v1/v4_candidate6_sft'
HOST_LOG=ROOT/'exports/v4_round6_host_smoke.log'


def preflight(*,archive=True):
    require(filehash(release6.CURRENT)==MANIFEST,'wrong Round 6 release')
    env=dict(os.environ,WORKSPACE=str(ROOT),DATA_DIR=str(DATA),RL_PROMPTS_JSONL=str(DATA/BANK))
    subprocess.run(['bash',str(release6.LAUNCHER),'--verify-only'],cwd=ROOT,env=env,check=True)
    if archive:
        import evidence6
        evidence6.verify()
    base=read(REPORT/'fresh.json')
    return dict(release=MANIFEST,receipt=filehash(DATA/RECEIPT),base_passed=base['total']['passed'],
                base_is_diagnostic=True,trained_target=38)


def positive(n):
    return type(n) in (int,float) and math.isfinite(n) and n>0


def check_smoke(stats):
    """Check the exact rehearsal, including the original independent Rust and optimizer tests."""
    from v4_host_smoke import acceptance,behavior_passed
    probes=read(REPORT/'tokens.json')['host_probes']
    require(stats['revision']==REVISION and stats['receipt']==filehash(DATA/RECEIPT)
            and stats['bank']==filehash(DATA/BANK) and (stats['rank'],stats['alpha'])==(64,128)
            and stats['probes']==probes and stats['temporary_adapter_removed'] is True,'smoke identity')
    for k in ['train','vision']:
        require(stats[k]['tokens']==probes[k]['length'],'smoke lengths')
    for r in [stats['train'],stats['vision'],stats['preference'],*stats['additional_sft']]:
        require(positive(r['loss']) and positive(r['norm']),'smoke optimizer')
    require(sum(b['rows'] for b in stats['additional_sft'])==109 and len(stats['additional_dpo'])==16
            and positive(stats['additional_dpo_norm']) and all(positive(v['loss']) for v in stats['additional_dpo'].values()),
            'smoke coverage')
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
                and math.isfinite(step['kl_ema']) and step['kl_ema']<=.012,'invalid RL update')
    return actual


def verify_sft(r):
    cfg=dict(schema='sakae-small-sft-receipt-v5',training_mode='lora',base_model='Qwen/Qwen3.5-9B',
             base_revision=REVISION,lora_r=64,lora_alpha=128,lora_modules=248,lora_tensors=496,
             visual_lora_tensors=0,mtp_lora_tensors=0,total_train_rows=5252,opt_steps=493,epochs=1.5,
             max_seq_len=24576,selection_rows=424,density_adjusted_rows=0,skipped_rows=0,
             peak_lr=2.5e-5,resume_adapter=None)
    require(all(r[k]==v for k,v in cfg.items()),'wrong training run or incomplete SFT')
    require(r['batch_conflicts']==read(REPORT/'runs.json')['runs'][0]['batch_conflicts'],'SFT batch drift')
    require(all(positive(r[k]) for k in ('best_val_loss','init_val_loss','final_val_loss'))
            and r['best_val_loss']<r['init_val_loss'] and 0<r['saved_best_step']<=r['opt_steps'],'no validation gain')


def identity(folder):
    names=('SFT_RECEIPT.json','adapter_model.safetensors','adapter_config.json','smoke.json')
    for name in names:
        p=folder/name
        require(p.is_file() and p.stat().st_size>0 and p.resolve()==p.absolute(),'missing or linked '+name)
    verify_sft(read(folder/names[0]))
    check_smoke(read(folder/'smoke.json'))
    cfg=read(folder/'adapter_config.json')
    require(cfg['r']==64 and cfg['lora_alpha']==128 and cfg['peft_type']=='LORA','wrong adapter')
    return dict(stage='sft',model=REVISION,release=MANIFEST,corpus=filehash(DATA/RECEIPT),
                script=filehash(Path(__file__)),artifacts={name:filehash(folder/name) for name in names})


def train_sft():
    """A separate explicit operation on an already authorized Linux host. Never rents a GPU."""
    import json
    require(os.environ.get('SAKAE_SMOKE_RELAY','0')=='0','legacy relay is for smoke testing only')
    require(sys.platform=='linux' and not OUT.exists() and not HOST_LOG.exists(),'fresh Linux workspace required')
    preflight(archive=False)
    env=dict(os.environ,WORKSPACE=str(ROOT),DATA_DIR=str(DATA),RL_PROMPTS_JSONL=str(DATA/BANK),
             LORA_R='64',LORA_ALPHA='128',EPOCHS='1.5',RL_STEPS='64',PYTHONDONTWRITEBYTECODE='1')
    # The historical launcher executes all hardware gates and then exits in smoke mode.
    subprocess.run(['bash',str(release6.LAUNCHER),'--smoke-only'],cwd=ROOT,env=env,check=True)
    result,=[json.loads(s.removeprefix('V4_SMOKE_RESULT ')) for s in HOST_LOG.read_text().splitlines()
             if s.startswith('V4_SMOKE_RESULT ')]
    check_smoke(result)
    require(not OUT.exists(),'refuse existing candidate')
    env.update(HF_HOME=env.get('HF_HOME','/workspace/hf_cache'),HF_HUB_OFFLINE='1',
               VERIFIER_DIR=str(ROOT/'toolchains/v4/web'),SAKAE_V4_SIMILARITY=str(DATA/'similarity.json'),
               TRITON_DEFAULT_FP_FUSION='1',PYTORCH_ALLOC_CONF='expandable_segments:True',TOKENIZERS_PARALLELISM='false')
    env['KERNELS_CACHE']=env['HF_HUB_CACHE']=env['HF_HOME']+'/hub'
    env['PATH']=str(ROOT/'.venv-v4/bin')+os.pathsep+env['PATH']
    subprocess.run(['python3','-u','sft.py','--data-dir',str(DATA),'--distinct-tail',str(DATA/'core.json'),
                    '--unified-jsonl',str(DATA/'sft_train.jsonl'),'--image-root',str(DATA/'vlm_images'),
                    '--verifier-dir',env['VERIFIER_DIR'],'--output-dir',str(OUT),'--lora-r','64','--lora-alpha','128',
                    '--epochs','1.5','--lr','2.5e-5','--gdn-lr-mult','1.0','--grad-accum','16','--weight-decay','.05',
                    '--auditor-pass-weight','1.35','--multiturn-weight','1.0','--max-seq-len','24576',
                    '--save-eval-checkpoints'],env=env,cwd=ROOT,check=True)
    put(OUT/'smoke.json',result)
    put(OUT/'candidate.json',identity(OUT))
    print('SFT finished. Evaluate before making any decision about DPO or RL.')


def request_packet():
    # Use exactly the same public token IDs, seed, sampling parameters and budget as the 12/38 baseline.
    import json,zipfile
    from decode6 import settings
    with zipfile.ZipFile(ROOT/'exports/v4-round6-local-evidence.zip') as z:
        packet=json.loads(z.read('requests.json'))[0]
    ref=read(REPORT/'prompts.json')['fresh']
    require(packet['settings']==settings('fresh') and digest(packet)==ref['packet']
            and list(map(digest,packet['inputs']))==ref['hashes'] and len(packet['inputs'])==38,'wrong protocol')
    return packet


def validate_events(events,packet):
    prompts=packet['inputs']
    require(events[0]['event']=='start' and events[0]['packet']==digest(packet)
            and events[-1]['event']=='done' and events[-1]['count']==38,'incomplete panel')
    by_index={}
    for e in events[1:-1]:
        if e['event']=='progress':continue
        i=e['index']
        require(e['event']=='answer' and type(i) is int and 0<=i<38 and i not in by_index
                and e['prompt']==digest(prompts[i]) and type(e['tokens']) is int
                and 0<=e['tokens']<=packet['settings']['cap'] and e['finish'] in ('stop','length')
                and isinstance(e['text'],str),'invalid or duplicate trial')
        by_index[i]=e
    require(len(by_index)==38,'missing task')
    return [by_index[i] for i in range(38)]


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
    oracle=read(HERE/'private.json')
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
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest='mode',required=True)
    modes.add_parser('audit')
    modes.add_parser('train-sft',help='only after separate full training authorization')
    for name in ('generate','grade'):modes.add_parser(name).add_argument('folder',type=Path)
    args=parser.parse_args()
    if args.mode=='audit':print(preflight())
    elif args.mode=='train-sft':train_sft()
    elif args.mode=='generate':generate(args.folder)
    else:grade(args.folder)
