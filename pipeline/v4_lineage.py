"""Independently inspect every unordered pair using direct set comparisons."""
from collections import Counter
import json,hashlib,tarfile
from v4_diversity_gate import visible,question,read,DATA,ROOT,fingerprint
from v4_similarity import grams

BASE=ROOT/'exports/v4_before_refinement.tar.gz'
PREVIOUS='129dcab9691daf043ce3acc773f9b224dbf633f9a5300ea7d1fbe2a4797be816'
def direct(rows):
    sets=[(grams(question(r)),grams(visible(r))) for r in rows]
    def close(a,b):
        if min(len(a),len(b))*5 < max(len(a),len(b))*4:return False
        shared=len(a.intersection(b))
        return shared/(len(a)+len(b)-shared)>=.80
    degrees=Counter()
    comparisons=0
    for i,(a,b) in enumerate(sets):
        for j in range(i):
            comparisons+=1
            p,q=sets[j]
            if close(a,p) and close(b,q):
                degrees[rows[i]['id']]+=1
                degrees[rows[j]['id']]+=1
    return dict(comparisons=comparisons,edges=sum(degrees.values())//2,flagged=len(degrees)),degrees

def lineage(current):
    with tarfile.open(BASE) as t:
        prefix='data/sakae_mini_v4_apex/'
        receipt=t.extractfile(prefix+'V4_APEX_CORPUS_RECEIPT.json').read()
        raw=t.extractfile(prefix+'dpo_v4_train.jsonl').read()
        past=json.load(t.extractfile('reports/v4_similarity.json'))
        if (hashlib.sha256(receipt).hexdigest()!=PREVIOUS or past['receipt']!=PREVIOUS or
            hashlib.sha256(raw).hexdigest()!=json.loads(receipt)['dpo_sha256']):
            raise ValueError('Invalid baseline for near-pair audit')
    original=list(map(json.loads,raw.splitlines()))
    prior,flagged=direct(original)
    if len(flagged)!=965 or dict(flagged)!=past['after']['training']['dpo']['neighbors']:
        raise ValueError('Direct comparison differs from archived similarity index')
    now,remaining=direct(current)
    if remaining:raise ValueError('Joint near-copy remains '+str(remaining.most_common(4)))
    old={r['id']:r for r in original}
    new={r['id']:r for r in current}
    def outcome(rid):
        if rid not in new:return 'retired'
        if new[rid]!=old[rid]:return 'reworked'
        return 'retained_without_neighbor'
    status={rid:outcome(rid) for rid in sorted(flagged)}
    return dict(old_receipt=PREVIOUS,previous=prior,current=now,flagged_outcomes=dict(Counter(status.values())),
                all_previous=dict(Counter(map(outcome,old))),added=len(new.keys()-old.keys()),by_id=status)

