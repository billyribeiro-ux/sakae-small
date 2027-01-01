"""Count scheduled tokens with the pinned processor. Use local weights only."""
from pathlib import Path
import sys,random,os
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'round6'))
from base6 import *
from v4_policy import separate_batches
import sft, torch
from dpo_train_v4 import encode_pair
from transformers import AutoProcessor

def count(folder):
    torch.set_num_threads(2)
    proc=AutoProcessor.from_pretrained(ROOT/'exports/.v4round6/model',size={"shortest_edge":65536,"longest_edge":524288},local_files_only=True)
    tok=proc.tokenizer
    prefix=tok.encode("<|im_start|>assistant\n",add_special_tokens=False)
    out={}
    for split in ['train','valid']:
        path=folder/f'sft_{split}.jsonl'
        batch=rows(path)
        lengths={}
        for r in batch:
            seq=sft.encode_row(r,proc,prefix,tok.eos_token_id,32768,folder/'vlm_images')
            if seq is None:raise ValueError(r['id'])
            lengths[r['id']]=int(seq['input_ids'].shape[-1])
        if split=='train' and (folder/'core.json').exists():
            os.environ["SAKAE_V4_SIMILARITY"]=str(folder/"similarity.json")
            random.Random(20261214).shuffle(batch)
            batch,_=separate_batches(batch,read(folder/'similarity.json')['after'],'sft',16,round(1.5*len(batch)),distinct_tail=folder/'core.json')
        sizes=[lengths[r['id']] for r in batch]
        out[split]=dict(hash=filehash(path),rows=len(lengths),exposures=len(batch),tokens=sum(sizes),peak=max(sizes))
        print(split,out[split],flush=True)
    dpo=folder/'dpo_v4_train.jsonl'
    if dpo.exists():
        sizes=[len(p)*2+len(a)+len(b) for p,a,b in (encode_pair(tok,r,20480) for r in rows(dpo))]
        out['dpo']=dict(hash=filehash(dpo),pairs=len(sizes),tokens=sum(sizes))
    return out

if __name__=='__main__':
    src=ROOT/'data'/sys.argv[1]
    save(ROOT/'reports/candidate7'/(src.name+'.tokens.json'),count(src))
