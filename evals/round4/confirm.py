"""Validate the staged addendum and the exact merged bytes without importing trainer dependencies."""
from experiment import *
from candidate import ADD, PARENT, chunks, pair_checks, previous_checks
from extra import supplement
from likelihood import aggregate


def verify_variant(base):
    proof=read(ADD/'verification.json')
    require(all(proof[k] is False for k in ['eligible_for_training','integrated','model_updated']),'release state')
    for k,v in proof['inputs'].items():require(sha((ROOT/k).read_bytes())==v,k)
    prior,earlier=previous_checks()
    additional,latest=supplement(base)
    require(rows(ADD/'sft_additions.jsonl')==prior+additional,'SFT lineage')
    require(set(proof['sft_checks'])==set(earlier)|set(latest),'SFT topics')
    for k,v in (earlier|latest).items():
        item=proof['sft_checks'][k]
        require(v.items()<=item.items() and 0<item['supervised_tokens']<item['sequence_length']<=24576,k)
    checked=pair_checks(base)
    diagnostic=read(RESULTS/'likelihood.json')
    require(proof['revision']==diagnostic['revision'] and set(checked)==set(proof['dpo_checks'])==set(diagnostic['items']),'DPO lineage')
    for k,v in checked.items():
        item=proof['dpo_checks'][k]
        scoring=diagnostic['items'][k]
        require(v.items()<=item.items() and min(item['token_counts'])>0 and
                item['token_counts'][0]+max(item['token_counts'][1:])<=24576 and
                scoring['encoded']==item['encoded'] and scoring['expected']==v['accept'],k)
        for m in ('mean','total','decision'):
            require(scoring[m]==scoring['chosen'][m]-scoring['rejected'][m],k+' preference')
    require(diagnostic['positive_margins']==aggregate(diagnostic['items']),'score summary')
    additions=chunks(base)
    for filename,data in additions.items():
        src=ADD/('sft_additions.jsonl' if filename.startswith('sft') else 'dpo_additions.jsonl')
        require(data==src.read_bytes(),filename+' changed')
    variant=proof['variant']
    for k,v in variant['counts'].items():
        raw=(PARENT/k).read_bytes()
        merged=raw+additions.get(k,b'')
        require(v==dict(parent=sha(raw),candidate=sha(merged),rows=len(merged.splitlines())),k+' merged content')
    baseline=read(PARENT/'similarity.json')['after']
    stats=variant['similarity']
    require(set(stats['exclude_from_independent_panel'])==set(baseline['exclude_from_independent_panel']),'validation drift')
    require(not any(v['shared_both'] for v in stats['training'].values()),'joint neighbors')
    require(variant['dpo']['dry_run_ok'] and variant['dpo']['sha256']==variant['counts']['dpo_v4_train.jsonl']['candidate'],'DPO bytes')
    return proof


if __name__=='__main__':
    proof=verify_variant(Path(sys.argv[1]))
    print('Verified',len(proof['sft_checks']),len(proof['dpo_checks']),'with controls and unchanged validation exclusions')
