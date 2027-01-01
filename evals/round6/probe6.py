"""Exercise the four prospective pairs on a disposable reduced-vocabulary CPU adapter."""
from base6 import *
import preferences6
import math


def probe(base):
    import tempfile
    import tiny6
    import torch
    import dpo_train_v4 as dpo
    from transformers import AutoTokenizer
    from v4_policy import setup_policy
    from host6 import adapter_digest, step
    torch.manual_seed(20270101)
    torch.set_num_threads(3)
    preferences6.verify(base)
    tok=AutoTokenizer.from_pretrained(base/'model',local_files_only=True)
    data=read(preferences6.OUT/'verification.json')['encoding']
    examples=preferences6.rows4()
    model=tiny6.sft.attach_lora_and_verify(tiny6.tiny(),r=2,lora_alpha=4)
    with tempfile.TemporaryDirectory() as temp:
        model.save_pretrained(temp,selected_adapters=['default'])
        policy,params=setup_policy(tiny6.tiny(),temp,20261229)
        frozen=adapter_digest(policy,'reference')
        require(frozen==adapter_digest(model,'default')==adapter_digest(policy,'default'),'reload failure')
        opt=torch.optim.AdamW(params,lr=1.5e-5)
        records={}
        for example in examples:
            key=example['id']
            p,c,r=ids=dpo.encode_pair(tok,example,20480)
            require(digest(ids)==data[key]['tokens'],'changed inputs')
            folded=tuple([127 if n==tok.eos_token_id else n%122+1 for n in seq] for seq in ids)
            require(folded[1]!=folded[2],'folded pair collision')
            loss,_=dpo.backward_pair(policy,folded,.1,.1,1/len(examples))
            require(math.isfinite(loss) and loss>0,key)
            records[key]=dict(tokens=digest(ids),loss=loss,lengths=list(map(len,ids)))
        norm=step(params,opt)
        require(adapter_digest(policy,'reference')==frozen!=adapter_digest(policy,'default'),'adapter drift')
        require(not any(p.grad is not None or p.requires_grad for k,p in policy.named_parameters() if '.reference.' in k),'unfrozen reference')
    return dict(script=filehash(HERE/'probe6.py'),tiny_cpu=True,model_saved=False,active=False,
                changed=True,reference_frozen=True,norm=norm,records=records)


def verify(doc):
    data=read(preferences6.OUT/'verification.json')['encoding']
    require(doc['script']==filehash(HERE/'probe6.py') and not doc['model_saved'] and doc['tiny_cpu']
            and not doc['active'] and doc['reference_frozen'] and doc['changed'] and 0<doc['norm']<math.inf,'probe')
    require(set(doc['records'])==set(data) and len(data)==4,'probe coverage')
    for k,d in doc['records'].items():
        require(d['tokens']==data[k]['tokens'] and d['lengths']==[data[k][f] for f in ('prompt','chosen','rejected')]
                and 0<d['loss']<math.inf,k)


if __name__=='__main__':
    doc=probe(Path(sys.argv[1]))
    verify(doc)
    put(REPORT/'prospective-probe.json',doc)
    print('Verified',len(doc['records']),'losses and one disposable CPU update with a frozen reference')
