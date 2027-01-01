"""Offline audit. Use the pinned Python 3.13 environment with the recovered Qwen processor."""
from pathlib import Path
import json, os, random, sys, math, hashlib
import collections
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'pipeline'),str(ROOT/'evals')]
import torch,sft,v4_policy
from dpo_train_v4 import encode_pair
from transformers import AutoProcessor
from v4_similarity import targets
torch.set_num_threads(2)
read=lambda f: json.loads(f.read_bytes())
rows=lambda f: [json.loads(x) for x in f.read_bytes().splitlines()]
model=ROOT/'exports/.v4round6/model'
proc=AutoProcessor.from_pretrained(model,size={'shortest_edge':65536,'longest_edge':524288},local_files_only=True)
tok=proc.tokenizer
prefix=tok.encode('<|im_start|>assistant\n',add_special_tokens=False)

def profile(folder,v4):
    original=rows(folder/'sft_train.jsonl')
    cached=read(HERE.parent/'candidate7'/(folder.name+'.tokens.json'))
    receipt=read(folder/('V4_APEX_CORPUS_RECEIPT.json' if v4 else 'V3_GOOGLE_CLEAN_RECEIPT.json'))
    assert hashlib.sha256((folder/'sft_train.jsonl').read_bytes()).hexdigest()==receipt['train_sha256']==cached['train']['hash']
    train=list(original)
    random.Random(20261214).shuffle(train)
    if v4:
        os.environ['SAKAE_V4_SIMILARITY']=str(folder/'similarity.json')
        stats=v4_policy.diversity_profile(folder)
        assert not v4_policy.exposure_weights(stats,'sft',train)
        train,layout=v4_policy.separate_batches(train,stats,'sft',16,round(len(train)*1.5),distinct_tail=folder/'core.json')
        assert layout==read(HERE.parent/'candidate7/runs.json')['runs'][0]['batch_conflicts']
    lookup={}
    valid=rows(folder/'sft_valid.jsonl')
    for row in original+valid:
        batch=sft.encode_row(row,proc,prefix,tok.eos_token_id,24576 if v4 else 32768,folder/'vlm_images')
        assert batch is not None
        n=int(batch['input_ids'].shape[-1])
        labels=int((batch['labels'][:,1:]!=-100).sum().item())
        assert labels>0
        mult=float(row.get('loss_weight',1.) or 1.)
        if str(row.get('mode','think'))!='think' and sft.row_auditor_verdict(row)=='PASS':
            mult*=1.35 if v4 else 1.55
        lookup[id(row)]=(n,labels,mult)
    w=[]
    for i in range(0,len(train),16):
        batch=[lookup[id(x)] for x in train[i:i+16]]
        w+=sft.compute_token_weights([a[1] for a in batch],row_multipliers=[a[2] for a in batch])
    def info(group):
        lens=[lookup[id(r)] for r in group]
        return dict(exposures=len(group),tokens=sum(s[0] for s in lens),supervised=sum(s[1] for s in lens),
                    peak=max(s[0] for s in lens),sum_squared_lengths=sum(s[0]**2 for s in lens))
    out=dict(original=info(original),scheduled=info(train),validation=info(valid),updates=math.ceil(len(train)/16))
    assert out['scheduled']['tokens']==cached['train']['tokens'] and out['validation']['tokens']==cached['valid']['tokens']
    for tag,pred in [('long_20k',lambda row:lookup[id(row)][0]>=20000),
                     ('new_supervised',lambda row:row['id'].startswith('craft7_')),
                     ('html_fences',lambda row:'```html' in targets(row)),
                     ('instruct',lambda row:row.get('mode')=='instruct')]:
        group=[(r,weight) for r,weight in zip(train,w,strict=True) if pred(r)]
        if group:
            data=info([r for r,_ in group])
            out[tag]=dict(data,unique=len({r['id'] for r,_ in group}),
                         token_share=data['tokens']/out['scheduled']['tokens'],
                         label_share=data['supervised']/out['scheduled']['supervised'],
                         step_weight_share=sum(z for _,z in group)/sum(w))
    if v4:
        pairs=rows(folder/'dpo_v4_train.jsonl')
        assert hashlib.sha256((folder/'dpo_v4_train.jsonl').read_bytes()).hexdigest()==receipt['dpo_sha256']
        groups={}
        for row in pairs:
            p,a,b=encode_pair(tok,row,20480)
            key=row['category']
            dst=groups.setdefault(key,collections.Counter())
            dst.update(dict(pairs=1,tokens=2*len(p)+len(a)+len(b),repeated_prompt=2*len(p),answer_tokens=len(a)+len(b)))
        assert sum(x['tokens'] for x in groups.values())==cached['dpo']['tokens']
        out['dpo']=groups
        random.Random(20261229).shuffle(pairs)
        arranged,layout=v4_policy.separate_batches(pairs,stats,'dpo',16)
        out['dpo_order']=dict(layout=layout,final_pair_id=arranged[-1]['id'],final_pair_category=arranged[-1]['category'],
            visual_batches=[i//16+1 for i,r in enumerate(arranged) if r['category']=='visual_interaction'])
    print(folder.name,out['scheduled'],out.get('long_20k'),flush=True)
    return out
out={name:profile(ROOT/'data'/name,name.endswith('candidate7')) for name in ('sakae_mini_v3_google_clean','sakae_mini_v4_candidate7')}
(HERE/'workload.json').write_text(json.dumps(out,indent=2)+'\n')
