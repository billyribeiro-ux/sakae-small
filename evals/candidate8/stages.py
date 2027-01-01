"""Candidate 8 training recipes. The same arguments feed CPU dry runs and the CUDA process."""
from dataset8 import *
import os,subprocess
import policy8

DEST=ROOT/'exports/sakae_small_v1'
DIRS={k:DEST/('v4_candidate8_'+k+'_r64_adapter') for k in ('sft','dpo','rl')}
def stages(mode):
    return {'--train':('sft','dpo','rl'),'--train-sft':('sft',),'--train-dpo':('dpo',),'--train-rl':('rl',),'--smoke-only':()}[mode]
def recipes():
    return dict(sft=['sft.py','--data-dir',DATA,'--distinct-tail',DATA/'core.json','--unified-jsonl',DATA/SFT,
        '--image-root',DATA/'vlm_images','--verifier-dir',ROOT/'toolchains/v4/web','--output-dir',DIRS['sft'],
        '--lora-r',64,'--lora-alpha',128,'--epochs',1.5,'--lr',2.5e-5,'--gdn-lr-mult',1.0,
        '--grad-accum',16,'--weight-decay',.05,'--auditor-pass-weight',1.35,'--multiturn-weight',1.0,
        '--max-seq-len',24576,'--save-eval-checkpoints'],
        dpo=['dpo_train_v4.py','--sft-adapter',DIRS['sft'],'--dpo-jsonl',DATA/DPO,
        '--output-dir',DIRS['dpo'],'--beta',.1,'--anchor-nll-weight',.1,'--lr',1.5e-5,
        '--grad-accum',16,'--epochs',1.0,'--max-seq-len',20480],
        rl=['evals/candidate8/rl8.py','--data-dir',DATA,'--init-adapter',DIRS['dpo'],'--prompts-jsonl',DATA/BANK,
        '--output-dir',DIRS['rl'],'--group-size',8,'--max-steps',64,'--save-every',8,'--lr',2.5e-6,
        '--eps-low',.20,'--eps-high',.28,'--kl-beta',.04,'--max-kl-ema',.012])
def materialize(stage,processor=None):
    args=list(map(str,recipes()[stage]))
    if processor:
        args.append('--dry-run')
        if stage=='dpo':args+=['--tokenizer',str(processor)]
    return [sys.executable,'-u',*args]
def dry(processor):
    env=dict(os.environ,SAKAE_V4_SIMILARITY=str(DATA/'similarity.json'))
    for stage,expected in zip(DIRS,read(REPORT/'runs.json')['runs'],strict=True):
        raw=subprocess.check_output(materialize(stage,processor),cwd=ROOT,env=env)
        actual=json.loads(raw)
        if stage=='sft':
            need(Path(actual['image_root']).resolve()==DATA/'vlm_images','image directory')
            actual['image_root']=expected['image_root']
        need(actual==expected,(stage,'different dry run',list(k for k in actual if expected.get(k)!=actual[k])))
        print(stage,'production command dry run matches',flush=True)
def precheck(mode):
    chosen=stages(mode)
    for stage in chosen:
        folder=DIRS[stage]
        need(not folder.exists() and not folder.is_symlink() and folder.resolve()==folder,'output exists or linked')
    if chosen and chosen[0]!='sft':
        policy8.verify_parent(DIRS['sft' if chosen[0]=='dpo' else 'dpo'],chosen[0])
def train(mode):
    need(sys.platform=='linux' and os.environ.get('HF_HUB_OFFLINE')=='1' and os.environ.get('SAKAE_V4_SIMILARITY')==str(DATA/'similarity.json'),'launcher environment required')
    precheck(mode)
    policy8.smoke()
    for stage in stages(mode):
        folder=DIRS[stage]
        previous={'sft':None,'dpo':DIRS['sft'],'rl':DIRS['dpo']}[stage]
        if previous:policy8.verify_parent(previous,stage)
        need(not folder.exists() and folder.resolve()==folder,'output drift')
        subprocess.run(materialize(stage),cwd=ROOT,check=True)
        subprocess.run([sys.executable,HERE/'holdout8.py',folder],cwd=ROOT,check=True)
        policy8.record(stage,folder,previous)
        print('Verified',stage,folder,flush=True)
if __name__=='__main__':
    cmd,arg=sys.argv[1:]
    {'dry':dry,'check':precheck,'run':train}[cmd](arg)

