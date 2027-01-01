"""In-memory MLX LoRA probe. Never loads evaluation answers or saves a checkpoint."""
import sys,time,math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'evals/round6'))
from base6 import DATA, RECEIPT, read, rows, put, require, digest, filehash, sha
import sft
from experiment import model_details

OUT=ROOT/'reports/continuation/mini-update.json'
SEED=20270107


def selection():
    require(filehash(DATA/RECEIPT)=='ddaa42176efc4a6553918b2a4da88e710d298cc8923142f470602603a4829ca0','wrong corpus')
    train=rows(DATA/'sft_train.jsonl')
    valid=rows(DATA/'sft_valid.jsonl')
    def single(r):
        return (r['mode']=='instruct' and not r.get('tools') and not r.get('images')
                and [m['role'] for m in r['messages']]==['user','assistant']
                and all(isinstance(m['content'],str) for m in r['messages']))
    fit=[r for r in train if single(r)][-32:]
    check=[r for r in valid if single(r) and str(r.get('pillar')).startswith('independent_')]
    require(len(fit)==32 and len(check)==4 and len({r['id'] for r in fit+check})==36,'row selection')
    require(not {r['id'] for r in check}&set(read(DATA/'similarity.json')['after']['checkpoint_exclusions']),'related row')
    require(not {r['messages'][0]['content'] for r in check}&{r['messages'][0]['content'] for r in train if single(r)},'duplicate')
    return fit,check


def run():
    import mlx.core as mx
    import mlx.nn as nn
    import mlx.optimizers as optim
    from mlx.utils import tree_map,tree_flatten
    from mlx_lm.tuner.lora import LoRALinear
    from mlx_lm.models.base import create_attention_mask,create_ssm_mask
    import release6
    require(not OUT.exists(),'preserve prior probe')
    release6.verify()
    train,valid=selection()
    start=time.monotonic()
    model,tok,pins=model_details(ROOT/'exports/.v4round6/model')
    require(pins['snapshot']==sft.MODEL_REV,'base')
    model.freeze()
    model.eval()
    net=model.language_model
    layers=net.model.layers
    require(len(layers)==32 and not layers[-1].is_linear and net.lm_head.weight.dtype==mx.bfloat16,'architecture')
    last=layers[-1]
    mx.random.seed(SEED)
    for parent,names in [(last.self_attn,['q_proj','k_proj','v_proj','o_proj']),(last.mlp,['gate_proj','up_proj','down_proj'])]:
        for key in names:
            setattr(parent,key,LoRALinear.from_base(getattr(parent,key),r=64,scale=2.,dropout=0.))
    model.eval()
    params=tree_flatten(model.trainable_parameters())
    require(len(params)==14 and all('.layers.31.' in k and k.endswith(('lora_a','lora_b')) for k,_ in params),'unexpected gradient')
    print('Trainable tensors',len(params),flush=True)
    def encode(s):return tok.encode(s,add_special_tokens=False)
    def prep(r):
        s=tok.apply_chat_template(r['messages'],tokenize=False,enable_thinking=False,add_generation_prompt=False)
        ids=encode(s)
        labels=sft.build_assistant_labels(ids,encode('<|im_start|>assistant\n'),tok.convert_tokens_to_ids('<|im_end|>'),
                mask_empty_think_prefix_ids=encode('<think>\n\n</think>\n\n'))
        positions=[i for i,x in enumerate(labels) if x!=-100]
        require(len(ids)<=3072 and len(positions)>=4 and positions==list(range(positions[0],positions[-1]+1)),'label span')
        left=positions[0]
        right=positions[-1]+1
        require(ids[left:right]==encode(r['messages'][1]['content']+'<|im_end|>'),'unexpected template')
        # All layers before the final full-attention layer are frozen. Cache their output in memory.
        x=mx.array([ids[:right-1]])
        h=net.model.embed_tokens(x)
        fa=create_attention_mask(h,None)
        ssm=create_ssm_mask(h,None)
        for layer in layers[:-1]:h=layer(h,mask=ssm if layer.is_linear else fa)
        mx.eval(h)
        if r is train[0]:
            check=net.lm_head(net.model.norm(last(h,mask=fa)))
            require(bool(mx.array_equal(check,model(x)).item()),'cached forward mismatch')
        y=mx.array(ids[left:right])
        return h,y,digest(ids)
    cache={}
    for i,r in enumerate(train+valid):
        cache[r['id']]=prep(r)
        if (i+1)%4==0:print('Encoded',i+1,flush=True)
    def loss(layer,h,y):
        out=layer(h,mask=create_attention_mask(h,None))
        z=net.model.norm(out)[0,-y.size:]
        logits=net.lm_head(z).astype(mx.float32)
        return nn.losses.cross_entropy(logits,y,reduction='mean')
    def measure(batch):
        result={}
        for r in batch:
            h,y,ids=cache[r['id']]
            nll=loss(last,h,y).item()
            require(math.isfinite(nll) and nll>0,'nonfinite loss')
            result[r['id']]=dict(nll=nll,tokens=y.size,row=digest(r),sequence=ids)
        return result
    before=measure(train+valid)
    opt=optim.AdamW(learning_rate=2.5e-5,betas=[.9,.95],weight_decay=.05)
    grad_fn=nn.value_and_grad(last,loss)
    updates=[]
    for i in [0,16]:
        batch=train[i:i+16]
        weights=sft.compute_token_weights([cache[r['id']][1].size for r in batch],
                row_multipliers=[r.get('loss_weight',1.)*(1.35 if sft.row_auditor_verdict(r)=='PASS' else 1.) for r in batch])
        total=None
        for r,w in zip(batch,weights,strict=True):
            h,y,_=cache[r['id']]
            l,g=grad_fn(last,h,y)
            total=tree_map(lambda a:a*w,g) if total is None else tree_map(lambda a,b:a+b*w,total,g)
            mx.eval(total,l)
            require(math.isfinite(l.item()),'nonfinite training loss')
        clipped,norm=optim.clip_grad_norm(total,1.)
        opt.update(last,clipped)
        mx.eval(last.trainable_parameters(),opt.state)
        n=float(norm.item())
        require(math.isfinite(n) and n>0,'invalid gradients')
        updates.append(dict(rows=16,norm=n))
        print('Update',i//16+1,'gradient norm',n,flush=True)
    require(any(mx.any(v!=0).item() for k,v in tree_flatten(last.trainable_parameters()) if k.endswith('lora_b')),'no update')
    after=measure(train+valid)
    def report(group):
        def weighted(d):
            sub=[d[r['id']] for r in group]
            return sum(x['nll']*x['tokens'] for x in sub)/sum(x['tokens'] for x in sub)
        return dict(rows=len(group),before=weighted(before),after=weighted(after),
                    lower=sum(after[r['id']]['nll']<before[r['id']]['nll'] for r in group))
    result=dict(source=filehash(Path(__file__)),revision=pins['snapshot'],seed=SEED,checkpoint_saved=False,
                device=mx.device_info()['device_name'],peak=mx.get_peak_memory(),seconds=time.monotonic()-start,
                layer=31,rank=64,scale=2.,trainable_tensors=len(params),updates=updates,train=report(train),
                validation=report(valid),before=before,after=after)
    put(OUT,result)
    print(result['train'],result['validation'],flush=True)


if __name__=='__main__':
    if sys.argv[1:]==['--smoke-only']:run()
    else:print(list(map(len,selection())))
