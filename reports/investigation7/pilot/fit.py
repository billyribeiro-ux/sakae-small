"""Diagnostic adapter for visual code, MLX only. Preserves the sealed corpus and production weights."""
from sample import *
import random,math
import sft

def install(model):
    import mlx.core as mx
    from mlx_lm.tuner.lora import LoRALinear
    from mlx.utils import tree_flatten
    config=read(HERE/'plan.json')['train']
    model.freeze()
    model.eval()
    last=model.language_model.model.layers[config['last_block']]
    require(not last.is_linear,'wrong layer')
    mx.random.seed(SEED)
    for parent,keys in [(last.self_attn,['q_proj','k_proj','v_proj','o_proj']),(last.mlp,['gate_proj','up_proj','down_proj'])]:
        for k in keys:setattr(parent,k,LoRALinear.from_base(getattr(parent,k),r=config['rank'],scale=config['scale'],dropout=0.))
    model.eval()
    names=tree_flatten(model.trainable_parameters())
    require(len(names)==14 and all('.layers.31.' in k and k.endswith(('lora_a','lora_b')) for k,_ in names),'trainable tensors')
    return last

def run():
    import mlx.core as mx
    import mlx.nn as nn
    import mlx.optimizers as optim
    from mlx.utils import tree_map,tree_flatten
    from mlx_lm.models.base import create_attention_mask,create_ssm_mask
    spec=plan()
    config=spec['train']
    require(spec==read(HERE/'plan.json') and not (HERE/'pilot.safetensors').exists(),'plan drift or checkpoint exists')
    train=[r for r in rows(NEW/'sft_train.jsonl') if r['id'] in spec['training_ids']]
    require(len(train)==12 and all(r['mode']=='instruct' and len(r['messages'])==2 for r in train),'training set')
    start=time.monotonic()
    model,tok,pins=model_details(MODEL)
    require(pins['snapshot']==spec['model']==sft.MODEL_REV,'revision')
    mx.set_cache_limit(1024**3)
    last=install(model)
    net=model.language_model
    layers=net.model.layers
    def encode(s):return tok.encode(s,add_special_tokens=False)
    cache={}
    for i,r in enumerate(train):
        text=tok.apply_chat_template(r['messages'],tokenize=False,enable_thinking=False,add_generation_prompt=False)
        ids=encode(text)
        labels=sft.build_assistant_labels(ids,encode('<|im_start|>assistant\n'),tok.convert_tokens_to_ids('<|im_end|>'),
                         mask_empty_think_prefix_ids=encode('<think>\n\n</think>\n\n'))
        pos=[j for j,v in enumerate(labels) if v!=-100]
        require(pos==list(range(pos[0],pos[-1]+1)) and len(pos)>=4,'mask')
        left=pos[0]
        right=pos[-1]+1
        require(ids[left:right]==encode(r['messages'][1]['content']+'<|im_end|>'),'supervised tokens')
        x=mx.array([ids[:right-1]])
        h=net.model.embed_tokens(x)
        fa=create_attention_mask(h,None)
        ssm=create_ssm_mask(h,None)
        for layer in layers[:-1]:h=layer(h,mask=ssm if layer.is_linear else fa)
        mx.eval(h)
        if i==0:
            logits=net.lm_head(net.model.norm(last(h,mask=fa)))
            require(mx.array_equal(logits,model(x)).item(),'cached hidden states disagree')
            del logits
        cache[r['id']]=(h,mx.array(ids[left:right]))
        print('Encoded',r['id'],len(ids),len(pos),flush=True)
    def loss(block,h,y):
        out=block(h,mask=create_attention_mask(h,None))
        logits=net.lm_head(net.model.norm(out)[0,-y.size:]).astype(mx.float32)
        return nn.losses.cross_entropy(logits,y,reduction='mean')
    def measure():
        table={k:dict(nll=loss(last,h,y).item(),labels=y.size) for k,(h,y) in cache.items()}
        return dict(rows=table,weighted=sum(r['nll']*r['labels'] for r in table.values())/sum(r['labels'] for r in table.values()))
    before=measure()
    print('Training NLL',before['weighted'],flush=True)
    opt=optim.AdamW(learning_rate=config['lr'],betas=[.9,.95],weight_decay=.05)
    grad=nn.value_and_grad(last,loss)
    updates=[]
    rng=random.Random(SEED)
    order=list(cache)
    batch=config['batch']
    for epoch in range(config['epochs']):
        rng.shuffle(order)
        for i in range(0,len(train),batch):
            group=order[i:i+batch]
            weights=sft.compute_token_weights([cache[k][1].size for k in group])
            total=None
            for key,w in zip(group,weights,strict=True):
                l,g=grad(last,*cache[key])
                total=tree_map(lambda a:a*w,g) if total is None else tree_map(lambda a,b:a+b*w,total,g)
                mx.eval(total,l)
                require(math.isfinite(l.item()),'loss')
            clipped,norm=optim.clip_grad_norm(total,1.)
            opt.update(last,clipped)
            mx.eval(last.trainable_parameters(),opt.state)
            require(0<norm.item()<math.inf,'gradient')
            updates.append(dict(group=group,norm=norm.item()))
            print('Update',len(updates),norm.item(),flush=True)
    after=measure()
    weights=dict(tree_flatten(model.trainable_parameters()))
    require(all(mx.all(mx.isfinite(v)).item() for v in weights.values()),'adapter')
    out=HERE/'pilot.safetensors'
    mx.save_safetensors(str(out),weights)
    result=dict(plan=digest(spec),script=filehash(Path(__file__)),training=digest(train),adapter=filehash(out),
        params=sum(v.size for v in weights.values()),tensors=len(weights),train_before=before,train_after=after,updates=updates,
        seconds=time.monotonic()-start,peak_bytes=mx.get_peak_memory(),device=mx.device_info()['device_name'])
    put(HERE/'fit.json',result)
    print('Training NLL',after['weighted'],'parameters',result['params'],flush=True)

if __name__=='__main__':run()
