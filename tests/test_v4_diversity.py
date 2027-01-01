"""Regression tests for the actual V4 package and regenerated targets."""
import json
import sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pipeline'))
import v4_diversity_gate as audit
from v4_quality import answer_blocks, apply_patch, normalized, fingerprint
from v4_diversity import PASS, audit_cases, motion_pairs, preferences, fence
from v4_studio import studies
from build_v4_apex_corpus import IDE_TOOLS
from v4_preflight import verify,DATA,BANK

def test_actual_pair_counts_and_equivalent_answers():
    pairs=audit.read(DATA/'dpo_v4_train.jsonl')
    assert pairs==preferences(IDE_TOOLS)
    metrics=audit.stats(pairs)
    assert metrics['pairs']==metrics['pair_forms']==1829
    assert metrics['visible_forms']>=1770 and metrics['token_shapes']>=1512
    assert metrics['chosen_forms']>=1770
    # A path or justification cannot turn a duplicated implementation into a new shape.
    before=next(motion_pairs(IDE_TOOLS))
    altered={**before,'chosen':before['chosen'].replace('src/lib/frame.ts','other.ts').replace(
             '<think>','<think>extra text')}
    assert audit.structure(before)==audit.structure(altered)
    assert normalized('row 100')==normalized('row 777')
    clean=[p for p in pairs if p['chosen']==json.dumps(PASS)]
    assert len(clean)==60
    assert len({audit.key(audit.question(p)) for p in clean})==60

def test_shared_code_detected_across_all_turns():
    def case(n):
        return dict(messages=[dict(role='assistant',content=fence('rust',f'pub fn f{n}() {{}}')),
                              dict(role='user',content='next'),dict(role='assistant',content='done')])
    assert answer_blocks(case(2))
    assert answer_blocks(case(2))==answer_blocks(case(37))

def test_auditor_fails_closed_on_wrong_line_or_repeated_patch():
    _,q,_,fail,_,good,_,_=next(audit_cases())
    obj=json.loads(fail)
    assert apply_patch(q,obj)==good
    patch=obj['patches'][0]
    with pytest.raises(ValueError):
        apply_patch(q.replace(patch['search'],patch['search']+'\n'+patch['search']),obj)
    obj['findings'][0]['line']=1
    with pytest.raises(ValueError):apply_patch(q,obj)

def test_held_out_print_tasks_and_replay_edits():
    rows=audit.read(DATA/'sft_train.jsonl')
    pairs=audit.read(DATA/'dpo_v4_train.jsonl')
    bank=audit.read(BANK)
    programs={s['key']:s for s in studies()}
    for row in bank:
        if row['track']!='ship_auditor':continue
        scene=int(row['id'].split('_')[-1])-1
        ref=programs[f'{scene}_14']
        assert ref['good' if row['expected_verdict']=='PASS' else 'bad'] in audit.question(row)
        assert all(ref['good'] not in p['chosen'] for p in pairs)
    tasks=[r for r in rows if r['id'].startswith('v4_replay_')]
    edits=[r['messages'][-1]['tool_calls'][0]['function']['arguments'] for r in tasks]
    assert len({normalized(a['old_string']+'\n'+a['new_string']) for a in edits})==160

def test_mined_diagnostics_and_final_evidence():
    index=json.loads((ROOT/'pipeline/v4_mined_index.json').read_text())
    assert len(index)==len({item['source'] for item in index.values()})==480
    assert verify(DATA,BANK)==fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json')

def test_dry_run_rejects_malformed_scroll_response(tmp_path):
    from dpo_train_v4 import validate_dpo_dataset
    from v4_scroll import examples
    rows=[pair for row,pair,curve in examples()]
    assert len(rows)==32
    path=tmp_path/'preferences.jsonl'
    def save():
        path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
        return validate_dpo_dataset(path)
    assert save()['dry_run_ok']
    for i,side in enumerate(('chosen','rejected')):
        rows[i][side]=rows[i][side].split('</think>')[-1]
    result=save()
    assert not result['dry_run_ok'] and result['bad_pairs']==2


def test_similarity_index_is_exact_at_threshold():
    from v4_similarity import grams,near
    rows=["a b c d e f g h","a b c d e f g h i","i h g f e d c b a","a b c d","a b c d","x 1 y","x 3 y"]
    sets=list(map(grams,rows))
    expected={(i,j) for i,s in enumerate(sets) for j,t in enumerate(sets[:i])
              if len(s&t)/len(s|t)>=.8}
    assert expected=={(i,j) for i,j,score in near(rows)}
    assert (1,0) in expected

def test_batch_weight_and_exposure(monkeypatch):
    import v4_policy
    from dpo_train_v4 import batch_scales
    monkeypatch.setenv("SAKAE_V4_SIMILARITY",str(ROOT/'reports/v4_similarity.json'))
    profile=v4_policy.diversity_profile(DATA)
    for split,file,count in [('sft','sft_train',1475),('dpo','dpo_v4_train',0)]:
        rows=audit.read(DATA/(file+'.jsonl'))
        weights=v4_policy.exposure_weights(profile,split,rows)
        assert len(weights)==count
        assert all(0<w<1 for w in weights.values())
        batches=list(batch_scales(rows,weights,16))
        assert len(batches)==len(rows)
        for i in range(0,len(rows),16):
            assert sum(w for _,w in batches[i:i+16])==pytest.approx(1)
    marked=v4_policy.tag_validation(profile,audit.read(DATA/'sft_valid.jsonl'))
    assert sum(r['_v4_split']=='distinct' for r in marked)==394
    assert sum(r['_v4_split']=='clean' for r in marked)==30
    assert all(r['_v4_split']=='distinct' for r in marked if r['id'].startswith('v4_holdout_'))
    with pytest.raises(ValueError):v4_policy.tag_validation(profile,marked[:-1])

def test_selection_scores_all_and_isolates_nearby(monkeypatch):
    import sft,torch
    model=torch.nn.Linear(1,1)
    rows=[{'_v4_split':name} for name in ['related','clean','distinct']]
    values=iter([9.,2.,1.])
    monkeypatch.setattr(sft,'encode_row',lambda *args:{})
    monkeypatch.setattr(sft,'_chunked_causal_lm_loss',lambda *a,**kw:next(values))
    score,metrics=sft.evaluate_valid_detailed(model,rows,None,[],0,1,None)
    assert score==1.5 and metrics['cohort/all']==4 and metrics['cohort/related']==9
    assert model.training

