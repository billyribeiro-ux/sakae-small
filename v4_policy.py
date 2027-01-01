"""Common Qwen/PEFT policy operations for the two alignment stages."""
from __future__ import annotations


def select(model, name):
    # PEFT set_adapter normally switches requires_grad on as well.
    model.set_adapter(name, inference_mode=name != "default")


def setup_policy(base, adapter, seed):
    import torch
    from peft import PeftModel
    torch.manual_seed(seed)
    base.config.use_cache = False
    base.activation_checkpointing_enable(activation_checkpointing_kwargs={"use_reentrant": False})
    model = PeftModel.from_pretrained(base, str(adapter), adapter_name="default", is_trainable=True)
    model.load_adapter(str(adapter), adapter_name="reference", is_trainable=False)
    select(model, "default")
    params = {n:p for n,p in model.named_parameters() if p.requires_grad}
    if len(params) != 496 or any(".default." not in n or "lora_" not in n or
                                 "visual" in n or "mtp" in n for n in params):
        raise RuntimeError("Expected 496 language-only trainable default adapter tensors")
    if any(cfg.lora_dropout for cfg in model.peft_config.values()):
        raise RuntimeError("Deterministic reference scoring requires zero LoRA dropout")
    return model, list(params.values())


def completion_logps(model, prompt, completion):
    """Shift once. Project only answer states and checkpoint vocabulary-sized chunks."""
    import torch
    from torch.utils.checkpoint import checkpoint
    if not prompt or not completion:
        raise ValueError("Empty prompt or answer")
    ids = torch.tensor([prompt + completion], device=model.device)
    base = model.get_base_model()
    hidden = base.model(input_ids=ids, use_cache=False)[0][0,len(prompt)-1:-1]
    labels = ids[0,len(prompt):]

    def project(h, y):
        return -torch.nn.functional.cross_entropy(base.lm_head(h).float(), y, reduction="none")

    return torch.cat([checkpoint(project,h,y,use_reentrant=False) if torch.is_grad_enabled()
                      else project(h,y) for h,y in zip(hidden.split(256), labels.split(256))])


def probe(model,processor,data):
    """Evaluate a fixed panel plus all independent tasks without using benchmark answers."""
    from sft import load_jsonl, evaluate_valid_detailed, _stratified_valid_slice
    rows=tag_validation(diversity_profile(data),load_jsonl(data/'sft_valid.jsonl'))
    rows=[r for r in rows if r.get('_v4_split')!='related']
    hand=[r for r in rows if r['id'].startswith('v4_holdout_')]
    panel=hand+_stratified_valid_slice([r for r in rows if r not in hand],20)
    if len(hand)!=4 or len(panel)!=24:
        raise ValueError('Incomplete V4 validation panel')
    tok=processor.tokenizer
    prefix=tok.encode('<|im_start|>assistant\n',add_special_tokens=False)
    loss,domains=evaluate_valid_detailed(model,panel,processor,prefix,tok.eos_token_id,24576,data/'vlm_images')
    return {'mean_nll':loss,'domains':domains,'ids':[r['id'] for r in panel]}

def diversity_profile(data):
    """Only the V4 launcher opts in. Check that the profile refers to this corpus."""
    import hashlib,json,os
    from pathlib import Path
    path=os.environ.get("SAKAE_V4_SIMILARITY")
    if not path:
        return None
    if data is None:
        raise ValueError("Missing V4 corpus for similarity profile")
    doc=json.loads(Path(path).read_text())
    if doc["receipt"]!=hashlib.sha256((data/"V4_APEX_CORPUS_RECEIPT.json").read_bytes()).hexdigest():
        raise ValueError("Stale V4 similarity profile")
    return doc["after"]


def exposure_weights(profile,split,rows):
    """Temper repeated contracts only when both user text and implementation overlap."""
    if profile is None:
        return {}
    group=profile["training"][split]
    counts=group["neighbors"]
    ids={row["id"] for row in rows}
    if (not counts.keys()<=ids or len(ids)!=len(rows) or len(counts)!=group["shared_both"]
        or any(type(v) is not int or not 1<=v<len(rows) for v in counts.values())):
        raise ValueError("Unexpected V4 training neighborhood")
    return {key:1/(1+n)**0.5 for key,n in counts.items()}


def tag_validation(profile,rows):
    """Score all rows and keep the checkpoint metric separate from related examples."""
    if profile is None:
        return rows
    related=set(profile["exclude_from_independent_panel"])
    clean=set(profile["clean_calibration"])
    ids={r["id"] for r in rows}
    if (not clean<=related<=ids or len(ids)!=len(rows) or len(ids-related)!=profile["valid_without_nearby"]):
        raise ValueError("Incomplete validation cohorts")
    fixed=set(profile.get("checkpoint_exclusions",related))
    if not related<=fixed<=ids:
        raise ValueError("New overlap in frozen validation panel")
    related=fixed
    return [dict(r,_v4_split="clean" if r["id"] in clean else "related" if r["id"] in related else "distinct") for r in rows]



def separate_batches(rows, profile, split, width, total=None, *, distinct_tail=None):
    """Repair the shuffled order without changing exposure or epoch membership."""
    if profile is None:
        if distinct_tail is not None:
            raise ValueError('A distinct SFT tail requires the locked similarity profile')
        return rows, None
    if width<1 or not rows:raise ValueError('Empty schedule')
    adjacency={row['id']:set() for row in rows}
    if len(adjacency)!=len(rows):raise ValueError('Duplicate id')
    for key,partners in profile['training'][split]['separate'].items():
        for partner in partners:
            if key==partner or key not in adjacency or partner not in adjacency:raise ValueError('Invalid batch neighbors')
            adjacency[key].add(partner)
            adjacency[partner].add(key)
    size=len(rows)
    planned=[rows[i%size] for i in range(size if total is None else total)]
    tail_stats={}
    if distinct_tail is not None:
        import json, hashlib, os
        from pathlib import Path
        if split!='sft' or not planned:
            raise ValueError('Tail selection requires a nonempty SFT schedule')
        doc=json.loads(Path(distinct_tail).read_text())
        lock=Path(os.environ['SAKAE_V4_SIMILARITY']).read_bytes()
        if (hashlib.sha256(lock).hexdigest()!=doc['similarity'] or doc['receipt']!=json.loads(lock)['receipt']
                or profile!=json.loads(lock)['after']):
            raise ValueError('Stale SFT core')
        core=set(doc['keep'])
        if (len(core)!=len(doc['keep']) or len(core)!=doc['core']['rows'] or not core<=adjacency.keys()
            or any(adjacency[k]&core for k in core) or set(doc['deferred'])!=adjacency.keys()-core
            or any(set(v)!=adjacency[k]&core or not v for k,v in doc['deferred'].items())):
            raise ValueError('Inconsistent SFT core membership')
        extra=len(planned)%size
        def edges(group):
            ids={r['id'] for r in group}
            return sum(len(adjacency[k]&ids) for k in ids)//2
        # Preserve every complete epoch. Favor mutually distinct examples only in the partial repeat.
        tail=sorted(rows,key=lambda r:r['id'] not in core)[:extra]
        tail_stats=dict(tail_rows=extra,original_tail_edges=edges(rows[:extra]),tail_edges=edges(tail),
                        core_rows=len(core),tail_outside_core=max(0,extra-len(core)))
        if extra:planned[-extra:]=tail
    def peers(i):
        start=i//width*width
        return [j for j in range(start,min(start+width,len(planned))) if j!=i]
    def incompat(i,j):
        return planned[j]['id'] in adjacency[planned[i]['id']]
    def count():
        return sum(incompat(i,j) for i in range(len(planned)) for j in peers(i) if i>j)
    before=count()
    for i in range(len(planned)):
        group=peers(i)
        if not any(incompat(i,k) for k in group):continue
        start=i//size*size
        n=min(size,len(planned)-start)
        for offset in range(n):
            j=start+(i+width+offset)%n
            if i//width==j//width:continue
            if any(incompat(j,k) for k in group) or any(incompat(i,k) for k in peers(j)):continue
            planned[i],planned[j]=planned[j],planned[i]
            break
    after=count()
    return planned, dict(exposures=len(planned),width=width,before=before,after=after,**tail_stats)

