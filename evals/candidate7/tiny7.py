"""Test optimizer wiring on all real new labels with a tiny CPU network. No 9B training."""
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'pipeline'),str(ROOT/'tests')]
import torch
from transformers import AutoProcessor
import sft
import integrate7 as new
import host6 as smoke
from integrate7 import NEW as OUT
from base6 import ADD as VISUAL, rows as read_rows
from shared import ADD
from test_v4_training import tiny
from v4_ready import RECEIPT, fingerprint
import v4_kinetic as motion
import v4_practice as practice
import v4_repair_integration as repair


def rehearse(processor_path):
    torch.set_num_threads(2)
    processor=AutoProcessor.from_pretrained(processor_path,local_files_only=True,
        size={"shortest_edge":65536,"longest_edge":524288})
    tok=processor.tokenizer
    prefix=tok.encode("<|im_start|>assistant\n",add_special_tokens=False)
    raw=(OUT/'sft_train.jsonl').read_bytes()
    parent=repair.parent_bytes(raw)
    rows,delta=new.delta()
    if rows!=list(map(json.loads,raw.splitlines()[-12:])):
        raise ValueError('Actual training labels differ')
    model=sft.attach_lora_and_verify(tiny(),r=2,lora_alpha=4)
    model.config.use_cache=False
    params=[p for p in model.parameters() if p.requires_grad]
    opt=torch.optim.AdamW(params,lr=2.5e-5,weight_decay=.05,betas=(.9,.95))
    before=smoke.adapter_digest(model,'default')
    mapped={tok.convert_tokens_to_ids(name):target for name,target in [
        ("<|vision_start|>",126),("<|image_pad|>",124),("<|vision_end|>",125),("<|im_end|>",127)]}
    records={}
    def batches():
        for row in rows:
            b=sft.encode_row(row,processor,prefix,tok.eos_token_id,24576,OUT/'vlm_images')
            inputs=b['input_ids']
            mask=b['labels']!=-100
            if not mask.any() or not torch.equal(b['labels'][mask],inputs[mask]):
                raise ValueError('Bad target '+row['id'])
            # Keep all positions, target masks, vision patches and special IDs while
            # folding ordinary tokens into the tiny model's text vocabulary.
            small=inputs%122+1
            for key,value in mapped.items():small[inputs==key]=value
            b['input_ids']=small
            b['labels']=small.masked_fill(~mask,-100)
            records[row['id']]=dict(tokens=inputs.shape[-1],labels=int(mask.sum()),
                                    images=len(b.get('image_grid_thw',[])))
            yield b
    losses=[]
    for b in batches():
        loss=sft._chunked_causal_lm_loss(model,b,weight=1/len(rows),backward=True)
        losses.append(loss)
    outcomes=dict(losses=losses,norm=smoke.step(params,opt))
    if before==smoke.adapter_digest(model,'default') or len(records)!=12:
        raise ValueError('No update or incomplete exercise')
    import dpo_train_v4 as dpo
    from v4_policy import setup_policy
    from tempfile import TemporaryDirectory
    import math
    with TemporaryDirectory() as tmp:
        model.save_pretrained(tmp,selected_adapters=['default'])
        policy,trainable=setup_policy(tiny(),tmp,20261229)
        reference=smoke.adapter_digest(policy,'reference')
        if reference!=smoke.adapter_digest(model,'default') or reference!=smoke.adapter_digest(policy,'default'):
            raise ValueError('reference reload failed')
        tracker={}
        optim=torch.optim.AdamW(trainable,lr=1.5e-5)
        if len(delta)!=8 or read_rows(OUT/'dpo_v4_train.jsonl')[-8:]!=delta:raise ValueError('DPO suffix')
        for item in delta:
            ids=dpo.encode_pair(tok,item,20480)
            folded=tuple([mapped.get(n,n%122+1) for n in seq] for seq in ids)
            if folded[1]==folded[2]:raise ValueError('token alias')
            loss,_=dpo.backward_pair(policy,folded,.1,.1,1/len(delta))
            if not math.isfinite(loss):raise ValueError('invalid DPO loss')
            tracker[item['id']]=dict(lengths=list(map(len,ids)),loss=loss)
        norm=smoke.step(trainable,optim)
        if (smoke.adapter_digest(policy,'reference')!=reference or smoke.adapter_digest(policy,'default')==reference
                or any(p.grad is not None or p.requires_grad for k,p in policy.named_parameters() if '.reference.' in k)):
            raise ValueError('invalid reference after update')
    return dict(dpo=tracker,reference_frozen=True,norm=norm,script=fingerprint(Path(__file__)),receipt=fingerprint(OUT/RECEIPT),rows=records,batches=outcomes,
                kind='tiny CPU model with folded text vocabulary',saved_weights=False)


if __name__=='__main__':
    if len(sys.argv)!=3:
        raise SystemExit('usage: rehearse_v4_additions.py PROCESSOR_DIR NEW_REPORT')
    result=rehearse(Path(sys.argv[1]))
    with Path(sys.argv[2]).open('x') as f:
        json.dump(result,f,sort_keys=True,indent=2,allow_nan=False)
        f.write('\n')
    print(result['batches'])
