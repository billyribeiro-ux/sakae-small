"""Local V3 Q6 last-block supervised pilot. Never writes to a deployed model.

Cache the frozen prefix once. Compute full response-only cross entropy in the
last decoder block. Compare checkpoints on validation only. Exclude all frozen
benchmark inputs and any benchmark-derived edits from training.
"""
import sys,random,json,re,time,math,collections,hashlib
from pathlib import Path
from v4_diversity_gate import DATA,BANK,read,ROOT,question
from v4_quality import verify_inputs,fingerprint
from v4_similarity import near
sys.path[:0]=[str(ROOT/'evals'),str(ROOT/'runtime')]
from v4_replay_mlx import start
from stack_context import contextualize
OUT=ROOT/'exports/v3_q6_stack_pilot'
PARAMS=dict(num_layers=1,fine_tune_type='lora',lora_parameters=dict(rank=16,scale=8.,dropout=0.,
    keys=['self_attn.q_proj','self_attn.v_proj','self_attn.o_proj','mlp.gate_proj','mlp.up_proj','mlp.down_proj']))

def kind(r):
    rid=r['id']
    if rid.startswith(('v4_motion_','v4_travel_','v4bank_motion_','v4_sv563_','v4_holdout_archive')):return 'motion_gsap_lenis'
    if rid.startswith(('v4_transaction_','v4_kit_route_','v4_sk37_','v4_gpu_drizzle_002','v4_gpu_drizzle_003','v4_holdout_range')):return 'drizzle_sk37'
    if rid.startswith(('v4_http_','v4_rust_','v4_holdout_rust_','v1_2','v2_u','v2_rs24','clean_v5_direct_rust','v19_rs','v17_v3rust')):return 'rust_2024'

def subset():
    verify_inputs(DATA,BANK)
    items=[]
    for split in ('train','valid'):
        for row in read(DATA/('sft_'+split+'.jsonl')):
            track=kind(row)
            if not track or row.get('images') or row.get('tools'):continue
            user=[m['content'] for m in row['messages'] if m['role']=='user']
            if len(user)!=1 or not isinstance(user[0],str) or len(user[0])>1600:continue
            txt=row['messages'][-1]['content']
            if not txt or not isinstance(txt,str):continue
            txt=txt.split('</think>')[-1]
            blocks=re.findall(r'\x60{3}(?:svelte|rust|ts|typescript|rs)\s*\n.*?\x60{3}',txt,re.S)
            if len(blocks)!=1 or len(blocks[0])>4400 or '"verdict"' in txt:continue
            if track=='rust_2024' and ('forbid(unsafe_code)' not in blocks[0] or not blocks[0].startswith(chr(96)*3+'rust')):continue
            items.append(dict(id=row['id'],track=track,split=split,prompt=user[0],target=blocks[0]))
    rng=random.Random(4816)
    pool=[]
    for split in ('train','valid'):
        for track in sorted(set(r['track'] for r in items)):
            group=[r for r in items if r['split']==split and r['track']==track]
            rng.shuffle(group)
            # Round-robin by source family to avoid the dominant template crowding out other APIs.
            buckets=collections.defaultdict(list)
            for r in group:buckets['_'.join(r['id'].split('_')[:2])].append(r)
            chosen=[]
            while any(buckets.values()):
                for b in buckets.values():
                    if b:chosen.append(b.pop())
            pool.extend(chosen[:(24 if split=='train' else 6)])
    blocked=set()
    for field in ['prompt','target']:
        for i,j,s in near([r[field] for r in pool]):
            if pool[i]['split']=='valid' and pool[j]['split']=='train':blocked.add(j)
            elif pool[i]['split']==pool[j]['split'] and i not in blocked and j not in blocked:blocked.add(i)
    result=[r for i,r in enumerate(pool) if i not in blocked]
    rng.shuffle(result)
    return result

def tokens(t,tok):
    msgs=contextualize(t['track'],[dict(role='user',content=t['prompt'])])
    prompt=tok.encode(tok.apply_chat_template(msgs,tokenize=False,enable_thinking=False,add_generation_prompt=True),add_special_tokens=False)
    answer=tok.encode(t['target'],add_special_tokens=False)+[tok.eos_token_id]
    if len(prompt)+len(answer)>3072:raise ValueError(t['id'])
    return prompt,answer

def main():
    import mlx.core as mx,mlx.nn as nn,mlx.optimizers as optim
    from mlx.utils import tree_flatten
    from mlx_lm.models.base import create_ssm_mask,create_attention_mask
    from mlx_lm.tuner.utils import linear_to_lora_layers,load_adapters
    cases=subset()
    print(collections.Counter((r['split'],r['track']) for r in cases),flush=True)
    mx.random.seed(4816)
    model,tok=start(6)
    model.freeze()
    model.eval()
    lm=model.language_model
    core=lm.model
    if len(core.layers)!=32 or core.layers[-1].is_linear:raise RuntimeError('Wrong Q6 architecture')
    def prefix(ids):
        h=core.embed_tokens(mx.array([ids]))
        am=create_attention_mask(h,None)
        sm=create_ssm_mask(h,None)
        for layer in core.layers[:-1]:
            h=layer(h,mask=sm if layer.is_linear else am,cache=None)
        return mx.stop_gradient(h)
    def project(h):
        return (core.embed_tokens.as_linear(h) if lm.args.tie_word_embeddings else lm.lm_head(h))
    def hidden(layer,h):
        return core.norm(layer(h,mask=create_attention_mask(h,None),cache=None))
    dataset=[]
    began=time.monotonic()
    for i,r in enumerate(cases):
        p,a=tokens(r,tok)
        x=(p+a)[:-1]
        h=prefix(x)
        mx.eval(h)
        if i==0:
            reference=model(mx.array([x]))[:,-1,:]
            check=project(hidden(core.layers[-1],h))[:,-1,:]
            err=mx.max(mx.abs(reference-check)).item()
            if err>.001:raise RuntimeError('Inconsistent cached states '+str(err))
        dataset.append((r,h,len(p)-1,mx.array(a)))
        if i%10==0:print('cached',i,len(x),round(time.monotonic()-began,2),flush=True)
    linear_to_lora_layers(model,1,PARAMS['lora_parameters'])
    layer=core.layers[-1]
    params=dict(tree_flatten(model.trainable_parameters()))
    if len(params)!=12 or any('layers.31.' not in k or not k.endswith(('lora_a','lora_b')) for k in params):
        raise ValueError(list(params))
    train=[d for d in dataset if d[0]['split']=='train']
    valid=[d for d in dataset if d[0]['split']=='valid']
    assert train and valid and {d[0]['track'] for d in valid}=={d[0]['track'] for d in train}
    def loss_fn(layer,h,start,labels):
        z=hidden(layer,h)[0,start:,:]
        if z.shape[0]!=len(labels):raise ValueError('Label alignment')
        logits=project(z)
        return nn.losses.cross_entropy(logits.astype(mx.float32),labels,reduction='mean')
    def validation():
        metrics=collections.defaultdict(list)
        for r,h,at,y in valid:
            value=loss_fn(layer,h,at,y).item()
            if not math.isfinite(value):raise ValueError(r['id'])
            metrics[r['track']].append(value)
        scores={k:sum(a)/len(a) for k,a in metrics.items()}
        scores['macro']=sum(scores.values())/len(scores)
        return scores
    OUT.mkdir(exist_ok=True)
    if any(OUT.iterdir()):raise FileExistsError(OUT)
    (OUT/'adapter_config.json').write_text(json.dumps(PARAMS,indent=2)+'\n')
    opt=optim.AdamW(learning_rate=1.5e-4,weight_decay=.01)
    loss_grad=nn.value_and_grad(layer,loss_fn)
    baseline=validation()
    best=baseline['macro']
    best_step=0
    path=OUT/'adapters.safetensors'
    print('baseline',baseline,flush=True)
    metrics=[]
    step=0
    rng=random.Random(4816)
    for epoch in range(2):
        rng.shuffle(train)
        for r,h,at,y in train:
            loss,grad=loss_grad(layer,h,at,y)
            grad,norm=optim.clip_grad_norm(grad,1.)
            mx.eval(loss,norm)
            if not math.isfinite(loss.item()+norm.item()):raise ValueError(r['id'])
            opt.update(layer,grad)
            mx.eval(layer.trainable_parameters(),opt.state)
            step+=1
            if step%12==0 or step%len(train)==0:
                scores=validation()
                metrics.append(dict(step=step,validation=scores))
                print(step,round(loss.item(),4),round(norm.item(),3),scores,flush=True)
                if scores['macro']<best:
                    best=scores['macro']
                    best_step=step
                    mx.save_safetensors(str(path),dict(tree_flatten(model.trainable_parameters())))
    if best_step:
        adapter=mx.load(str(path))
        model.load_weights(list(adapter.items()),strict=False)
        if abs(validation()['macro']-best)>.0001:raise ValueError('Reload drift')
    report=dict(base='sakae-mini',receipt=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json'),steps=step,
        trainable=sum(x.size for x in params.values()),initial=baseline,curve=metrics,selected_step=best_step,
        archive=fingerprint(path) if best_step else None,peak_GiB=mx.get_peak_memory()/2**30,
        elapsed_s=time.monotonic()-began,partition=[{k:r[k] for k in ['id','split','track']} for r in cases],
        inputs={str(f.relative_to(ROOT)):fingerprint(f) for f in [Path(__file__).resolve(),ROOT/'runtime/stack_context.py',ROOT/'reports/v4_live_hashes.json']})
    (ROOT/'reports/v4_local_pilot.json').write_text(json.dumps(report,indent=2)+'\n')
    print('selected',best_step,best,flush=True)

if __name__=='__main__':main()
