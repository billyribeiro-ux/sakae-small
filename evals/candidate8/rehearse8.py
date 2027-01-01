"""Trainer dry runs and reproducible schedules for the integrated V4 release."""
from dataset8 import DATA,REPORT,validate,RAW,delta
from base6 import ROOT,BANK,RECEIPT,rows,read,put,require,filehash,sys,Path
import os
import random
import math
import subprocess
from v4_ready import check_tokens
from v4_policy import separate_batches


def verify_runs(records):
    validate(DATA)
    receipt=read(DATA/RECEIPT)
    stamp=filehash(DATA/RECEIPT)
    token=read(REPORT/'tokens.json')
    check_tokens(token,receipt,stamp)
    require(records['receipt']==stamp and records['tokens']==filehash(REPORT/'tokens.json'),'stale rehearsal')
    s,d,r=records['runs']
    require(all(x['dry_run_ok'] is True for x in (s,d,r)),'trainer dry run')
    require((s['train_rows'],s['valid_rows'],s['density_adjusted_rows'],s['selection_rows'],s['vlm_images_resolved'])
            ==(5280,547,0,424,340) and not s['filtered_contaminated_rust_rows'] and
            not s['filtered_poisoned_reactivity_rows'],'SFT dry run coverage')
    require(d['sha256']==receipt['dpo_sha256'] and d['num_pairs']==d['tokenized_pairs']==receipt['dpo_pairs']==1920
            and d['bad_pairs']==d['density_adjusted_pairs']==0 and d['max_length']==token['dpo']['max_length']
            and d['config']['max_seq_len']==20480,'DPO coverage')
    require(r['bank_sha256']==receipt['rlvr_sha256'] and r['num_prompts']==192 and not r['frozen_bench_leaks']
            and r['browser_grounded_audits']==r['numeric_witnesses']==32 and len(set(r['first_6_scheduled_tracks']))==6,
            'RLVR coverage')
    before=os.environ.get('SAKAE_V4_SIMILARITY')
    try:
        os.environ['SAKAE_V4_SIMILARITY']=str(DATA/'similarity.json')
        profile=read(DATA/'similarity.json')['after']
        for split,file,run,seed in [('sft','sft_train.jsonl',s,20261214),('dpo','dpo_v4_train.jsonl',d,20261229)]:
            group=rows(DATA/file)
            random.Random(seed).shuffle(group)
            core=DATA/'core.json' if split=='sft' else None
            exposures=round(len(group)*1.5) if core else len(group)
            plan,layout=separate_batches(group,profile,split,16,exposures,distinct_tail=core)
            require(layout==run['batch_conflicts'] and exposures%16==0 and not layout['after'] and not layout.get('tail_edges')
                    and not layout.get('tail_outside_core') and {x['id'] for x in plan[:len(group)]}==
                    {x['id'] for x in group},split+' actual schedule')
    finally:
        if before is None:os.environ.pop('SAKAE_V4_SIMILARITY',None)
        else:os.environ['SAKAE_V4_SIMILARITY']=before


def verify_tiny():
    d=read(REPORT/'tiny.json')
    expected,pairs=delta()
    require(d['script']==filehash(Path(__file__).with_name('tiny8.py')) and d['receipt']==filehash(DATA/RECEIPT)
            and not d['saved_weights'] and d['reference_frozen'] and 0<d['norm']<math.inf,'CPU rehearsal')
    require(set(d['rows'])=={r['id'] for r in expected} and
            len(d['batches']['losses'])==len(expected) and all(0<x<math.inf for x in d['batches']['losses']) and
            0<d['batches']['norm']<math.inf and all(0<x['labels']<=x['tokens'] for x in d['rows'].values()),'SFT batches')
    require(set(d['dpo'])=={p['id'] for p in pairs} and all(0<x['loss']<math.inf and min(x['lengths'])>0
            for x in d['dpo'].values()),'DPO batches')


def rehearse(base):
    model=RAW/'model'
    from v4_token_audit import main
    main(model,DATA,REPORT/'tokens.json')
    env=dict(os.environ,SAKAE_V4_SIMILARITY=str(DATA/'similarity.json'))
    for name,args in [('sft',['sft.py','--data-dir',DATA,'--distinct-tail',DATA/'core.json','--epochs','1.5',
                              '--unified-jsonl',DATA/'sft_train.jsonl','--image-root',DATA/'vlm_images','--grad-accum','16']),
                      ('dpo',['dpo_train_v4.py','--tokenizer',model,'--sft-adapter',base/'unused-sft',
                              '--dpo-jsonl',DATA/'dpo_v4_train.jsonl']),
                      ('rl',['rlvr_grpo_v3.py','--data-dir',DATA,'--group-size','8','--max-steps','64',
                             '--init-adapter',base/'unused-dpo','--prompts-jsonl',DATA/BANK])]:
        with (base/('dry'+name)).open('w') as out:
            subprocess.run([sys.executable,*args,'--dry-run','--output-dir',base/('unused-'+name)],cwd=ROOT,
                env=env,stdout=out,check=True)


if __name__=='__main__':
    base=REPORT
    if '--rerun' in sys.argv:rehearse(base)
    records=dict(receipt=filehash(DATA/RECEIPT),tokens=filehash(REPORT/'tokens.json'),
            runs=[read(base/('dry'+k)) for k in ('sft','dpo','rl')])
    records['runs'][0]['image_root']=str((DATA/'vlm_images').relative_to(ROOT))
    verify_runs(records)
    target=REPORT/'runs.json'
    if not target.exists():put(target,records)
    require(records==read(target),'rerun drift')
    verify_tiny()
    print('Verified SFT, DPO and RLVR schedules')

