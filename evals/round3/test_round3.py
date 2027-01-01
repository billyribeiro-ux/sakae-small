"""Offline checks for the locked panel and the quarantined, verified examples."""
from collections import Counter
from pathlib import Path
import json
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from decode import HERE,ROOT,encode,final_text,sha
from lock import schedule,DATA
from v4_firstpass_gate import TRACKS
from stage import SOURCE,CANDIDATE,RUST,ART,SERVICE,additional
from score_round import metrics,read,lines,DEST


def test_digest_and_protocol():
    lock=read(HERE/'lock.json')
    for path,digest in lock['files'].items():assert sha((ROOT/path).read_bytes())==digest
    assert lock['overlap']['highest']<.80 and lock['overlap']['earlier_max']<.80
    assert lock['cap']==12288
    assert lock['selection']['choice']==max(lock['selection']['pilots'],key=lambda name:lock['selection']['pilots'][name]['wins'])


def test_distinct_complete_inputs():
    tasks=lines(HERE/'briefs.jsonl')
    assert len({r['id'] for r in tasks})==len({r['prompt'] for r in tasks})==len(tasks)==38
    assert {r['id'] for r in tasks}==set(read(HERE/'private.json'))
    assert Counter(r['track'] for r in tasks[:32])==TRACKS
    assert Counter(r['track'] for r in tasks[32:])==dict(review=2,svelte=1,layout=1,motion=1,**{'3d':1})
    assert Counter(t['id'] for group in schedule(tasks) for t in group)==Counter(t['id'] for t in tasks)
    for t in tasks:assert set(t)=={'id','track','prompt'}|({'tools'} if t['track']=='agent' else set())


def test_decode_without_extra_context():
    class Spy:
        def apply_chat_template(self, turns, **kwargs):
            assert turns==[dict(role='user',content='public request')]
            assert kwargs==dict(enable_thinking=True,add_generation_prompt=True,tokenize=False)
            return 'prefix<think>\n'
        def encode(self,text,add_special_tokens):
            assert not add_special_tokens
            return [1,2]
    task=dict(id='one',track='rust_build',prompt='public request')
    assert encode(Spy(),task)==[1,2]
    with pytest.raises(ValueError):encode(Spy(),task|dict(good='should never be seen'))


def test_unfinished_output_is_not_a_submission():
    assert final_text('unfinished')==''
    assert final_text('hidden</think>\n\nanswer\n')=='\n\nanswer\n'


def test_project_not_masked_by_primary_score():
    tasks=lines(HERE/'briefs.jsonl')
    grades={t['id']:dict(grade=dict(passed=i<32)) for i,t in enumerate(tasks)}
    assert metrics(tasks[:32],grades)['percent']==100
    assert metrics(tasks[32:],grades)['percent']==0
    assert metrics(tasks,grades)['percent']<100
    del grades[tasks[-1]['id']]
    with pytest.raises(KeyError):metrics(tasks,grades)


def test_earlier_repair_coverage_and_lineage():
    repair=read(DEST/'repairs.json')
    assert repair['coverage']=={'blind':26,'stack':6,'edge':1}
    cases=repair['cases']
    assert len(cases)==33
    for row in cases.values():
        assert not row['before']['passed'] and row['after']['passed']
        assert sha((ROOT/row['file']).read_bytes())==row['after']['sha256']
        assert row['before']['sha256']!=row['after']['sha256']


def test_candidates_are_separate_and_complete():
    path=CANDIDATE/'practice.jsonl'
    rows=lines(path)
    proof=read(CANDIDATE/'verification.json')
    assert proof['sha256']==sha(path.read_bytes())
    assert proof['builder']==sha((HERE/'stage.py').read_bytes())
    assert proof['integrated'] is proof['model_updated'] is proof['eligible_for_training'] is False
    assert set(proof['checks'])==set(RUST)|set(ART)|set(SERVICE)
    assert max(proof['max_jaccard'].values())<.80
    assert additional(rows).items()<=proof['max_jaccard'].items()
    assert len({r['id'] for r in rows})==len(rows)==18
    assert not {r['id'] for r in rows}&{r['id'] for r in lines(DATA/'sft_train.jsonl')}
    for key,v in proof['checks'].items():
        assert 1<v['supervised_tokens']<=v['sequence_length']<24576
        if key in ART:
            assert v['positive']['frames']>0 and v['negative']['frames']>0
        assert v['positive']['reason'] in {'cargo_test','native_test_and_wasm_export','behavior_verified'}
        assert v['negative']['reason']!=v['positive']['reason']



def test_unseen_gate_includes_project():
    scores=read(DEST/'scores.json')
    tasks=lines(HERE/'briefs.jsonl')
    assert scores['attempts']==1 and scores['controls']==76
    assert scores['training_started'] is False
    assert scores['panel']==sha((HERE/'lock.json').read_bytes())
    assert {r['id'] for r in tasks}==set(scores['outcomes'])
    for part,ntasks in [('primary',32),('project',6),('total',38)]:
        row=scores[part]
        assert row['total']==ntasks==sum(v[1] for v in row['tracks'].values())
        assert row['passed']==sum(v[0] for v in row['tracks'].values())
    assert scores['total']['passed']==scores['primary']['passed']+scores['project']['passed']
    assert scores['passed_threshold'] is (scores['total']['passed']==38)


def test_current_failures_have_distinct_reference_work():
    scores=read(DEST/'scores.json')
    revised=read(DEST/'revised-fixtures.json')
    assert revised['rescored'] is False
    corrected={p.stem for p in (DEST/'regressions').iterdir()}
    assert corrected.isdisjoint(revised['cases'])
    failed={k for k,v in scores['outcomes'].items() if v not in ('behavior_verified','native_test_and_wasm_export','correct_action','cargo_test')}
    assert corrected|set(revised['cases'])==failed
    for v in revised['cases'].values():
        assert v['positive']['passed'] and not v['negative']['passed']



def test_candidate_targets_exclude_new_regression_sources():
    from v4_similarity import grams,targets,question
    examples=lines(CANDIDATE/'practice.jsonl')
    checks=[grams(p.read_text()) for p in (DEST/'regressions').iterdir() if p.is_file()]
    values=[grams(f(r)) for f in (question,targets) for r in examples]
    assert len(checks)==29
    assert max(len(a&b)/len(a|b) for a in values for b in checks if a or b)<.8

