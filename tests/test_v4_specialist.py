"""Local behavior tests. No model, network, paid endpoint or GPU required."""
from pathlib import Path
import collections,hashlib,json,random,sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'runtime'),str(ROOT/'pipeline'),str(ROOT/'evals')]
from v4_policy import separate_batches
from v4_diversity_gate import read,DATA
from v4_sft_core import choose,direct
from v4_review_head import snippet
from v4_local_pilot import subset
from v4_similarity import near
from review_checks import signals
from review_patch import canonical,check
from verified_loop import run_verified_generation,inspect_output
from v4_score_pilot import score
from stack_examples import augment, candidates

SIM=ROOT/'reports/v4_similarity.json'
CORE=ROOT/'reports/v4_sft_core.json'

def test_schedule(monkeypatch):
    monkeypatch.setenv('SAKAE_V4_SIMILARITY',str(SIM))
    profile=json.loads(SIM.read_text())['after']
    rows=read(DATA/'sft_train.jsonl')
    random.Random(20261214).shuffle(rows)
    ids={r['id'] for r in rows}
    for n in (61,len(rows),round(len(rows)*1.5)):
        plan,info=separate_batches(rows,profile,'sft',16,n,distinct_tail=CORE)
        assert len(plan)==n and not info['after'] and not info['tail_edges']
        if n>=len(rows):assert {r['id'] for r in plan[:len(rows)]}==ids
        if n>len(rows):
            assert info['original_tail_edges']==1623
            tail={r['id'] for r in plan[len(rows):]}
            assert len(tail)==2545 and tail<=set(json.loads(CORE.read_text())['keep'])
            assert not any(tail.intersection(v) for k,v in profile['training']['sft']['separate'].items() if k in tail)

def test_refuse_tampered_core(monkeypatch,tmp_path):
    monkeypatch.setenv('SAKAE_V4_SIMILARITY',str(SIM))
    profile=json.loads(SIM.read_text())['after']
    rows=read(DATA/'sft_train.jsonl')
    core=json.loads(CORE.read_text())
    doc=tmp_path/'index'
    for key,value in [('keep',core['keep'][:-1]),('similarity','edited'),('deferred',{})]:
        doc.write_text(json.dumps({**core,key:value}))
        with pytest.raises(ValueError):separate_batches(rows,profile,'sft',16,7636,distinct_tail=doc)

def test_direct_pairs_and_selection():
    rows=read(DATA/'sft_train.jsonl')[:12]
    rows.append(dict(rows[0],id='same'))
    graph=direct(rows)
    assert rows[0]['id'] in graph['same']
    keys=choose(graph,{k:{k} for k in graph})
    assert all(not graph[k]&keys for k in keys)
    assert all(graph[k]&keys for k in graph.keys()-keys)

def test_pilot_partition():
    rows=subset()
    assert collections.Counter(r['split'] for r in rows)==dict(train=48,valid=11)
    for field in ('prompt','target'):
        assert not list(near([r[field] for r in rows]))
    pilot=json.loads((ROOT/'reports/v4_local_pilot.json').read_text())
    assert pilot['partition']==[{k:r[k] for k in ('id','split','track')} for r in rows]
    assert pilot['selected_step']==min(pilot['curve'],key=lambda x:x['validation']['macro'])['step']

def test_review_features():
    assert snippet('Fix blocking bug\nFile: test\n\x60\x60\x60ts\nconst a=2\n\x60\x60\x60')=='const a=2'
    assert signals("fn f(){ let n = value.unwrap(); }")[0]['code']=='rust-panic'
    assert not signals("fn f(){ let n = value.unwrap_or_default(); }")
    assert signals('<script>let n = $state(1)</script><button>{n}</button>{#if true}')[0]['line']==1
    assert not signals('<script>let n = $state(1)</script><button>{n}</button>')

def test_examples_from_train_only(tmp_path):
    msg=[dict(role='user',content='Animate a draggable Svelte grid with gsap Flip.getState')]
    key,messages=augment('motion_gsap_lenis',msg)
    assert len(messages)==3 and messages[-1]==msg[0] and len(msg)==1
    row=next(r for r in read(DATA/'sft_train.jsonl') if r['id']==key)
    assert messages[-2]['content'] in row['messages'][-1]['content']
    assert augment('ship_auditor',msg)==(None,msg)
    bad=tmp_path/'bad'
    bad.write_text('edited')
    with pytest.raises(ValueError):list(candidates(bad,dict(train_sha256='lock')))

def test_no_grader_answers_in_repairs():
    task=dict(track='drizzle_sk37',prompt='Type a number.',required_substrings=['hidden_oracle'])
    calls=[]
    def model(messages,temp,think,limit):
        calls.append(messages)
        body="const a:number='bad'" if len(calls)==1 else 'const a:number=2'
        return '\x60\x60\x60ts\n'+body+'\n\x60\x60\x60'
    res=run_verified_generation(task,model,direct=True)
    assert res['repaired'] and 'TS2322' in calls[1][-1]['content']
    assert 'hidden_oracle' not in str(calls)

def test_no_shipment_approval_from_format():
    response=dict(verdict='PASS',escalation_reason=None,findings=[],patches=[],regression_test_patch=None)
    for expected in ('PASS','FAIL'):
        res=run_verified_generation(dict(track='ship_auditor',prompt='diff',expected_verdict=expected),
            lambda *a:json.dumps(response))
        assert not res['passed'] and res['attempts']==1 and res['final_reason']=='review_requires_independent_verification'
    assert check(json.dumps(dict(response,verdict=[])),'diff')['issues']

def test_patch_conflicts_and_new_typescript_errors():
    old='const a = 1'
    prompt='File: \x60src/a.ts\x60\n\x60\x60\x60ts\n'+old+'\n\x60\x60\x60'
    p=dict(file='src/a.ts',search=old,replacement='const a = missing()')
    obj=dict(verdict='FAIL',escalation_reason=None,findings=[dict(title='wrong')],patches=[p],regression_test_patch=None)
    review=check(json.dumps(obj),prompt)
    assert review['converted'] and review['requires_review'] and 'missing' in str(review['issues'])
    p['replacement']='const a = 2'
    assert not check(json.dumps(obj),prompt)['issues']
    assert check(json.dumps(obj),prompt.replace(old,old+'\n'+old))['issues']==['ambiguous_search']
    assert check(json.dumps(dict(obj,patches=[p,p])),prompt)['issues']==['overlapping_edits']
    with pytest.raises(ValueError):canonical(dict(obj,patches=[dict(p,replace='x')]))

def test_unverified_rust_and_incomplete_panels(monkeypatch):
    monkeypatch.delenv('SAKAE_RUST_SANDBOX',raising=False)
    assert inspect_output('anything',dict(track='rust_2024'))['reason']=='requires_isolated_cargo'
    with pytest.raises(ValueError):score('motion_gsap_lenis',[],{})

def test_motion_suggestion_narrow_and_idempotent():
    from motion_guard import propose
    source="""\x60\x60\x60svelte
<script lang="ts">
  import gsap from 'gsap'
  let box = $state<HTMLDivElement | null>(null)
  $effect(() => {
    if (!box) return
    const group = gsap.context(() => {
      gsap.from('h2', {y: 12, duration: 0.25})
    }, box)
    return () => group.revert()
  })
</script>
<div bind:this={box}><h2>Daily readings</h2></div>
\x60\x60\x60"""
    result=propose(source)
    assert 'prefers-reduced-motion: no-preference' in result and 'motionMedia.revert()' in result
    assert propose(result)==result
    for item in [source.replace('gsap.from','gsap.to'),source.replace('group.revert','group.kill'),
                 source.replace('gsap.from','updateState(); gsap.from')]:
        assert propose(item)==item
    replay=run_verified_generation(dict(track='motion_gsap_lenis',prompt='Test'),lambda *a:source,motion_guard=True)
    assert replay['trace'][0]['motion_edit'] and replay['passed'] and replay['final_output']==result

