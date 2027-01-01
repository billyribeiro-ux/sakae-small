"""Exercise the real processor, including every image and both sides of each preference."""
from pathlib import Path
import json
import sys
from copy import deepcopy
from v4_quality import fingerprint, ROOT, verify_inputs

sys.path[:0]=[str(ROOT),str(ROOT/'evals')]
from dpo_train_v4 import encode_pair
from rlvr_grpo_v3 import rollout_prompt
from sft import encode_row,filter_warning_svelte_rows,filter_contaminated_rust_rows,filter_poisoned_reactivity_rows
import run_20k_qwen_stress_replay as stress


def render(tok,messages,tools=None,think=True):
    messages=deepcopy(messages)
    for m in messages:
        for call in m.get('tool_calls',[]):
            f=call['function']
            if isinstance(f['arguments'],str):
                f['arguments']=json.loads(f['arguments'])
    text=tok.apply_chat_template(messages,tools=tools,enable_thinking=think,tokenize=False,add_generation_prompt=True)
    return len(tok.encode(text,add_special_tokens=False))


def main(path, data=None, report=None):
    from transformers import AutoProcessor
    import torch
    torch.set_num_threads(2)
    data=data or ROOT/'data/sakae_mini_v4_apex'
    bank=data/'rlvr_v4_prompts.jsonl'
    if not bank.exists():bank=data.parent/'rlvr_v3_prompts.jsonl'
    verify_inputs(data,bank)
    processor=AutoProcessor.from_pretrained(path,size={"shortest_edge":65536,"longest_edge":524288},local_files_only=True)
    tok=processor.tokenizer
    prefix=tok.encode("<|im_start|>assistant\n",add_special_tokens=False)
    result={'receipt':fingerprint(data/'V4_APEX_CORPUS_RECEIPT.json'),'tokenizer':fingerprint(Path(path)/'tokenizer.json')}
    longest={}
    for split in ['train','valid']:
        lengths=[]
        labels=[]
        image_grids=0
        rows=list(map(json.loads,(data/f'sft_{split}.jsonl').read_text().splitlines()))
        rows,sv=filter_warning_svelte_rows(rows,ROOT/'toolchains/v4/web')
        rows,rs=filter_contaminated_rust_rows(rows)
        rows,react=filter_poisoned_reactivity_rows(rows)
        if sv or rs or react:raise ValueError((split,sv,rs,react))
        for r in rows:
            batch=encode_row(r,processor,prefix,tok.eos_token_id,24576,data/'vlm_images')
            if batch is None:
                raise RuntimeError(r['id'])
            lengths.append(batch['input_ids'].shape[-1])
            if split=='train':
                for kind in (['train','vision'] if 'pixel_values' in batch else ['train']):
                    if lengths[-1]>longest.get(kind,{}).get('length',0):
                        longest[kind]=dict(id=r['id'],length=lengths[-1])
            labels.append(int((batch['labels']!=-100).sum()))
            if 'pixel_values' in batch:
                if 'mm_token_type_ids' not in batch or not torch.equal(
                    batch['mm_token_type_ids']==1,batch['input_ids']==tok.convert_tokens_to_ids('<|image_pad|>')):
                    raise ValueError('Multimodal position labels missing or incorrect '+r['id'])
                if (batch['labels'][batch['mm_token_type_ids']==1]!=-100).any():
                    raise ValueError('Unexpected supervised pixels '+r['id'])
                image_grids+=len(batch['image_grid_thw'])
                if not torch.isfinite(batch['pixel_values']).all():
                    raise ValueError(r['id'])
        result[split]=dict(rows=len(lengths),filtered=sv+rs+react,images=image_grids,max_length=max(lengths),min_labels=min(labels),
                           above_20k=sum(x>=20000 for x in lengths))
        print(split,result[split],flush=True)
    if sum(result[s]['images'] for s in ['train','valid'])!=(340 if report else 314):
        raise ValueError('Missing images')
    pairs=[len(p)+max(len(c),len(r)) for p,c,r in
           (encode_pair(tok,json.loads(line),20480) for line in (data/'dpo_v4_train.jsonl').read_text().splitlines())]
    result['dpo']=dict(pairs=len(pairs),max_length=max(pairs))
    if report:
        peak=(data/'dpo_v4_train.jsonl').read_text().splitlines()[pairs.index(max(pairs))]
        longest['dpo']=dict(id=json.loads(peak)['id'],length=max(pairs))
        result['host_probes']=longest
        result['image_positions_verified']=result['train']['images']+result['valid']['images']
    for key,file in [('rlvr',bank),('stack',ROOT/'evals/benchmarks/sakae_stack_100_v4.jsonl'),
                     ('bench',ROOT/'evals/benchmarks/sakae_bench_200_v1.jsonl'),
                     ('visual',ROOT/'evals/benchmarks/v4_visual_holdouts.jsonl'),
                     ('transfer',ROOT/'evals/benchmarks/v4_transfer_holdouts.jsonl')]:
        lengths=[len(rollout_prompt(tok,r,2048)) if key=='rlvr' and report else render(tok,r.get('messages') or [{'role':'user','content':r['prompt']}],r.get('tools'),r.get('enable_thinking',True))
                 for r in map(json.loads,file.read_text().splitlines())]
        result[key]=dict(count=len(lengths),max_length=max(lengths))
    result['stress']={key:render(tok,msgs,stress.TOOLS) for key,msgs in stress.TESTS}
    print(result)
    if min(result['stress'].values())<20000:
        raise ValueError('Stress replay below 20K')
    (report or ROOT/'reports/v4_token_audit.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    if sys.argv[2:]==['--ready']:
        main(sys.argv[1], ROOT/'data/sakae_mini_v4_ready', ROOT/'reports/v4_ready_tokens.json')
    elif len(sys.argv)==2:
        main(sys.argv[1])
    else:
        raise SystemExit('usage: v4_token_audit.py PROCESSOR_DIR [--ready]')
