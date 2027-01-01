"""Conservative, deterministic near-copy audit of visible targets, independent of metadata."""
import json,re,tarfile
from collections import Counter,defaultdict
from v4_diversity_gate import DATA,BANK,BEFORE,read,visible,question,key
from v4_quality import ROOT,fingerprint,verify_inputs

def targets(row):
    if 'chosen' in row:return visible(row)
    text=[]
    for m in [m for m in row['messages'] if m['role']=='assistant'][int(row.get('skip_first_n_assistant_turns') or 0):]:
        text.append((m.get('content') or '').split('</think>')[-1])
        for call in m.get('tool_calls',[]):
            text.append(json.dumps(call['function'],sort_keys=True))
    return '\n'.join(text)

def grams(s):
    tokens=re.findall(r'\w+|[^\w\s]',key(s))
    return set(zip(*(tokens[i:] for i in range(5)))) if len(tokens)>=5 else {tuple(tokens)}

def near(text):
    # Set Jaccard >= 4/5 forces both sets to share at least 4/5 of each
    # member's shingles. Their rarest common token must be in both prefixes.
    ids={}
    rows=[{ids.setdefault(g,len(ids)) for g in grams(s)} for s in text]
    del ids
    freq=Counter(t for group in rows for t in group)
    postings=defaultdict(list)
    for i,group in enumerate(rows):
        possible=set()
        for g in sorted(group,key=lambda t:(freq[t],t))[:len(group)//5+1]:
            possible.update(postings[g])
            postings[g].append(i)
        for j in sorted(possible):
            other=rows[j]
            a,b=len(group),len(other)
            if 5*min(a,b)<4*max(a,b):continue
            h=len(group & other)
            if 5*h>=4*(a+b-h):yield i,j,h/(a+b-h)

def profile(train,valid,dpo,bank):
    groups=[train,valid,dpo]
    rows=train+valid+dpo
    which=[s for s,g in zip(['sft','valid','dpo'],groups) for _ in g]
    hits=defaultdict(set)
    closest={}
    responses=defaultdict(set)
    degree=Counter()
    # Avoid joint peers inside an SFT step. In DPO also spread single-sided
    # neighbors (prompts or visible answers) over independent updates.
    conflicts={'sft':set(),'dpo':set()}
    for i,j,s in near([targets(r) for r in rows]):
        a,b=which[i],which[j]
        hits[a+'_to_'+b].add(i)
        hits[b+'_to_'+a].add(j)
        if a==b and a in ('sft','dpo'):
            if a=='dpo':conflicts[a].add((i,j))
            responses[i].add(j)
        if a!=b and 'valid' in (a,b):
            v,t=(i,j) if a=='valid' else (j,i)
            closest[v]=max(closest.get(v,(0,0)),(s,t))
    prompts=defaultdict(set)
    for i,j,s in near([question(r) for r in rows+bank]):
        a=which[i] if i<len(rows) else 'rlvr'
        b=which[j] if j<len(rows) else 'rlvr'
        if a==b=='dpo':conflicts[a].add((i,j))
        if j in responses.get(i,()):
            conflicts[a].add((i,j))
            degree[i]+=1
            degree[j]+=1
        prompts[a+'_to_'+b].add(i)
        prompts[b+'_to_'+a].add(j)
    nearby=hits['valid_to_sft']|hits['valid_to_dpo']|prompts['valid_to_sft']|prompts['valid_to_dpo']|prompts['valid_to_rlvr']
    # The canonical PASS schema has an identical target even on unrelated clean
    # reviews. Report those hits, but retain clean prompts without nearby inputs.
    calibration={i for i in nearby if '"verdict":"PASS"' in targets(rows[i]).replace(' ','')
                 and all(i not in prompts['valid_to_'+k] for k in ['sft','dpo','rlvr'])}
    weights={}
    for split in ['sft','dpo']:
        group={rows[i]['id']:n for i,n in degree.items() if which[i]==split}
        adjacency=defaultdict(list)
        for i,j in sorted(conflicts[split]):adjacency[rows[i]['id']].append(rows[j]['id'])
        weights[split]=dict(separate=dict(adjacency),shared_both=len(group),max_neighbors=max(group.values(),default=0),neighbors=group)
    return dict(training=weights,clean_calibration=sorted(rows[i]['id'] for i in calibration),
                visible={k:len(v) for k,v in sorted(hits.items())},prompts={k:len(v) for k,v in sorted(prompts.items())},
                valid_nearby=len(nearby),valid_without_nearby=len(valid)-len(nearby),
                exclude_from_independent_panel=sorted(rows[i]['id'] for i in nearby),
                closest_answers=[dict(valid=rows[i]['id'],train=rows[t]['id'],fraction=round(s,4)) for i,(s,t) in sorted(closest.items())])

def main():
    verify_inputs(DATA,BANK)
    dest=ROOT/'reports/v4_similarity.json'
    paths=[DATA/'sft_train.jsonl',DATA/'sft_valid.jsonl',DATA/'dpo_v4_train.jsonl',BANK]
    if BEFORE.exists():
        with tarfile.open(BEFORE) as archive:
            before=profile(*(list(map(json.loads,archive.extractfile(str(p.relative_to(ROOT))))) for p in paths))
    else:
        before=json.loads(dest.read_text())['before']
    for group in before['training'].values():group.pop('separate',None)
    train,valid,dpo,rl=map(read,paths)
    after=profile(train,valid,dpo,rl)
    frozen=[r for name in ['sakae_bench_200_v1','sakae_stack_100_v4','v4_visual_holdouts','v4_transfer_holdouts','ship_auditor_bench_v2_2026']
            for r in read(ROOT/f'evals/benchmarks/{name}.jsonl')]
    all_rows=train+dpo+rl+frozen
    border=len(all_rows)-len(frozen)
    after['near_frozen_prompts']=[dict(heldout=all_rows[i].get('id',i),train=all_rows[j]['id'],fraction=round(ratio,5))
        for i,j,ratio in near([question(r) for r in all_rows]) if i>=border>j]
    if after['training']['dpo']['shared_both'] or after['near_frozen_prompts']:
        raise ValueError('Near-copy regression or held-out contamination')
    from v4_lineage import lineage,BASE,PREVIOUS
    digest=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json')
    if BASE.is_file():transition=lineage(dpo)
    else:
        saved=json.loads(dest.read_text())
        transition=saved['transition']
        if saved['receipt']!=digest or transition['old_receipt']!=PREVIOUS:
            raise ValueError('Provide the prior archive to recalculate lineage')
    print({k:v for k,v in transition.items() if k!='by_id'},flush=True)
    result=dict(transition=transition,receipt=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json'),
        method='Counts of rows with a neighbor at Jaccard >=0.80 on sets of five consecutive tokens. Case and whitespace folded, digit runs collapsed. Answers exclude reasoning. Same-set counts exclude the row itself. Similarity can arise from shared framework scaffolding. Training neighbor counts require both prompt and visible target to meet the threshold. This measure cannot establish task independence.',
        before=before,after=after)
    for item in [before,after]:
        print({k:v for k,v in item.items() if type(v)!=list and k!='training'},flush=True)
    dest.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
