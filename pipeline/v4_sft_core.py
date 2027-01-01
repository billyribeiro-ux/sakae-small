"""Build a reversible SFT subset for a matched reduced-repetition ablation."""
from pathlib import Path
from collections import Counter, defaultdict
import json, hashlib
from v4_quality import ROOT, fingerprint, verify_inputs
from v4_diversity_gate import question, DATA, BANK, read
from v4_similarity import grams, targets

DEST=ROOT/'reports/v4_sft_core.json'
SIM=ROOT/'reports/v4_similarity.json'

def direct(rows):
    """Visit each unordered pair independently of the published prefix index."""
    sets=[(grams(question(r)),grams(targets(r))) for r in rows]
    graph={r['id']:set() for r in rows}
    if len(graph)!=len(rows):raise ValueError("Duplicate ID")
    sizes=[(len(a),len(b)) for a,b in sets]
    for i,(x,y) in enumerate(sets):
        a,b=sizes[i]
        for j in range(i):
            c,d=sizes[j]
            if (5*c<4*a or 4*c>5*a or 5*d<4*b or 4*d>5*b):continue
            p,q=sets[j]
            if 9*len(x & p) < 4*(a+c):continue
            if 9*len(y & q) < 4*(b+d):continue
            l,r=rows[i]['id'],rows[j]['id']
            graph[l].add(r)
            graph[r].add(l)
    return graph

def features(row,images):
    out={'mode:'+row['mode']}
    for key in ('pillar','domain'):
        if row.get(key):out.add(key+':'+row[key])
    if row.get('tools'):out.add('tools')
    for m in row['messages']:
        if isinstance(m.get('content'),list):
            for c in m['content']:
                if c.get('type')=='image':out.add('image:'+images[c.get('image') or c['path']])
    return out

def choose(graph,attrs):
    # Respect source coverage first. Use minimum remaining degree to keep sparse examples.
    ids=set(graph)
    selected={k for k in ids if not graph[k]}
    seen=Counter(f for k in selected for f in attrs[k])
    ids-=selected
    while ids:
        def order(k):
            return (-sum(seen[f]==0 for f in attrs[k]),len(graph[k]&ids),len(graph[k]),k)
        x=min(ids,key=order)
        selected.add(x)
        seen.update(attrs[x])
        ids.remove(x)
        ids-=graph[x]
    return selected

def build():
    verify_inputs(DATA,BANK)
    rows=read(DATA/'sft_train.jsonl')
    profile=json.loads(SIM.read_text())
    info=profile['after']['training']['sft']
    receipt=DATA/'V4_APEX_CORPUS_RECEIPT.json'
    if profile['receipt']!=fingerprint(receipt):raise ValueError('Stale neighborhood file')
    images=json.loads(receipt.read_text())['images']
    graph=direct(rows)
    expected={k:set() for k in graph}
    for a,targets_ in info['separate'].items():
        for b in targets_:
            expected[a].add(b)
            expected[b].add(a)
    if graph!=expected:raise ValueError('Direct scan differs from indexed results')
    attrs={r['id']:features(r,images) for r in rows}
    core=choose(graph,attrs)
    if any(graph[k]&core for k in core):raise ValueError('Residual near-copy in core')
    omitted={k:sorted(graph[k]&core) for k in sorted(set(graph)-core)}
    if not all(omitted.values()):raise ValueError('Nonmaximal selection')
    def coverage(keys):
        counts=Counter(f for k in keys for f in attrs[k])
        return dict(rows=len(keys),comparisons=len(keys)*(len(keys)-1)//2,
            flagged=sum(bool(graph[k]&keys) for k in keys),edges=sum(len(graph[k]&keys) for k in keys)//2,
            distinct_images=sum(f.startswith('image:') for f in counts),image_rows=sum(any(f.startswith('image:') for f in attrs[k]) for k in keys),
            groups={k:counts[k] for k in sorted(counts) if not k.startswith('image:')})
    report=dict(receipt=fingerprint(receipt),similarity=fingerprint(SIM),
            method='Both visible answer and user request at least 0.80 five-token Jaccard. Original corpus unchanged.',
            full=coverage(set(graph)),core=coverage(core),
            keep=[r['id'] for r in rows if r['id'] in core],deferred=omitted)
    DEST.write_text(json.dumps(report,indent=2)+'\n')
    for name in ('full','core'):
        print(name,{k:v for k,v in report[name].items() if k!='groups'})
    print('Missing labels',sorted(report['full']['groups'].keys()-report['core']['groups'].keys()))
if __name__=='__main__':build()
