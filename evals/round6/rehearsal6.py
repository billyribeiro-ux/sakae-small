"""Trainer dry runs and reproducible schedules for the integrated V4 release."""
from base6 import *
from shared import ADD as DELTA5
from integrate6 import validate,BANK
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
            ==(5252,547,0,424,340) and not s['filtered_contaminated_rust_rows'] and
            not s['filtered_poisoned_reactivity_rows'],'SFT dry run coverage')
    require(d['sha256']==receipt['dpo_sha256'] and d['num_pairs']==d['tokenized_pairs']==receipt['dpo_pairs']==1897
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
            require(layout==run['batch_conflicts'] and not layout['after'] and not layout.get('tail_edges')
                    and not layout.get('tail_outside_core') and {x['id'] for x in plan[:len(group)]}==
                    {x['id'] for x in group},split+' actual schedule')
    finally:
        if before is None:os.environ.pop('SAKAE_V4_SIMILARITY',None)
        else:os.environ['SAKAE_V4_SIMILARITY']=before


def verify_tiny():
    d=read(REPORT/'tiny.json')
    expected=rows(DATA/'sft_train.jsonl')[-109:]
    require(d['script']==filehash(HERE/'tiny6.py') and d['receipt']==filehash(DATA/RECEIPT)
            and not d['saved_weights'] and d['reference_frozen'] and 0<d['norm']<math.inf,'CPU rehearsal')
    require(set(d['rows'])=={r['id'] for r in expected} and
            [b['rows'] for b in d['batches']]==[16,16,12,12,16,16,15,6] and
            all(0<b[k]<math.inf for b in d['batches'] for k in ('loss','norm')),'SFT batches')
    proof=read(DELTA5/'verification.json')
    for item in expected[-37:-6]:
        x=d['rows'][item['id']]
        first=proof['sft_checks'][item['topic']]
        require((x['tokens'],x['labels'])==(first['sequence_length'],first['supervised_tokens']),item['id'])
    for k,r in read(ADD/'verification.json')['encoding'].items():
        entry=d['rows'][k]
        require(entry['tokens']==r['tokens'] and entry['labels']==r['supervised'],k)
    require(set(d['dpo'])=={r['id'] for r in rows(DELTA5/'dpo_additions.jsonl')},'DPO cases')
    for k,p in proof['dpo_checks'].items():
        item=d['dpo']['v4_review_'+k]
        require(item['lengths']==p['token_counts'] and math.isfinite(item['loss']),k)


def rehearse(base):
    model=base/'model'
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
    base=Path(sys.argv[1])
    if '--rerun' in sys.argv:rehearse(base)
    records=dict(receipt=filehash(DATA/RECEIPT),tokens=filehash(REPORT/'tokens.json'),
            runs=[read(base/('dry'+k)) for k in ('sft','dpo','rl')])
    records['runs'][0]['image_root']=str((DATA/'vlm_images').relative_to(ROOT))
    verify_runs(records)
    target=REPORT/'runs.json'
    if not target.exists():put(target,records)
    require(records==read(target),'rerun drift')
    if '--tiny' in sys.argv:verify_tiny()
    print('Verified SFT, DPO and RLVR schedules')

