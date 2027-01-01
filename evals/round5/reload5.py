"""Exercise the host DPO path on disposable CPU weights including reload before the RL stage."""
from shared import *
import host5
import tempfile


def verify(doc):
    expected=read(REPORT/'tiny.json')['dpo']
    require(doc['driver']==filehash(HERE/'host5.py') and doc['receipt']==filehash(DATA/RECEIPT) and
            doc['reload'] is True and doc['reference'] is True and doc['norm']>0 and
            set(doc['pairs'])==set(expected) and
            all(item['lengths']==expected[k]['lengths'] for k,item in doc['pairs'].items()),'DPO reload coverage')


def run(base):
    from tiny5 import tiny,torch,sft,AutoProcessor
    tok=AutoProcessor.from_pretrained(base/'model',local_files_only=True).tokenizer
    torch.manual_seed(20270103)
    cases=rows(ADD/'dpo_additions.jsonl')
    require(cases==rows(DATA/'dpo_v4_train.jsonl')[-16:],'DPO tail mismatch')
    def encode(item):
        triple=host5.dpo.encode_pair(tok,item,20480)
        return tuple([n%122+1 for n in seq] for seq in triple)
    with tempfile.TemporaryDirectory() as tmp:
        initial=Path(tmp)/'initial'
        saved=Path(tmp)/'aligned'
        model=sft.attach_lora_and_verify(tiny(),r=2,lora_alpha=4)
        model.save_pretrained(initial,selected_adapters=['default'])
        expected=host5.adapter_digest(model,'default')
        stats={}
        # Retain the legacy single-pair trial, then exercise the added batch.
        probe=read(REPORT/'tokens.json')['host_probes']['dpo']
        first=host5.find(DATA/'dpo_v4_train.jsonl',probe)
        policy=host5.trial_dpo(tiny(),initial,expected,encode(first),stats)
        params=[p for p in policy.parameters() if p.requires_grad]
        pairs,norm=host5.preference_delta(policy,params,{r['id']:encode(r) for r in cases},expected)
        policy.save_pretrained(saved,selected_adapters=['default'])
        aligned=host5.adapter_digest(policy,'default')
        restored,_=host5.setup_policy(tiny(),saved,20261229)
        require(aligned==host5.adapter_digest(restored,'default')==host5.adapter_digest(restored,'reference')
                and expected==host5.adapter_digest(policy,'reference')!=aligned,'DPO checkpoint drift')
        doc=dict(receipt=filehash(DATA/RECEIPT),driver=filehash(HERE/'host5.py'),kind='disposable CPU network',
                 pairs=pairs,norm=norm,reload=True,reference=True,probe=stats['preference'])
    verify(doc)
    put(REPORT/'reload.json',doc)
    print('PASS',len(pairs),norm)


if __name__=='__main__':run(Path(sys.argv[1]))
