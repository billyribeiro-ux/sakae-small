"""Verify the sealed pattern stage, including code behind tool and review protocols."""
import collections
import json
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'evals'),str(ROOT)]
import v4_patterns as patterns
import v4_ready as ready
from v4_quality import apply_patch
from v4_patterns_fragments import PRINTS
from v4_patterns_kernels import cases

@pytest.fixture(scope='module')
def historical():
    return ready.pattern_corpus()[1]

@pytest.fixture(scope='module')
def published(historical):
    return patterns.read_rows(historical)

def test_measured_outputs_and_tools(published):
    cert=patterns.load(patterns.CERT)
    patterns.validate(cert)
    actual,pairs=patterns.graph(published)
    assert not pairs
    assert actual==cert['after']
    decoded=patterns.decoded(published)
    assert decoded==cert['decoded']['after']
    assert not sum(v['pairs'] for v in decoded.values())
    assert sum(patterns.clean(patterns.targets(r)) for r in published)==649

def test_selection_and_bytes(published,historical):
    cert=patterns.load(patterns.CERT)
    _,blobs,_=ready.parent_corpus()
    assert patterns.hashes(blobs)==cert['parent']
    assert patterns.hashes(historical)==cert['material']
    assert blobs['sft_valid.jsonl']==(ready.OUT/'sft_valid.jsonl').read_bytes()
    assert len(set(x['id'] for x in published))==7024
    assert (ready.OUT/ready.RECEIPT).is_file()
    for f in patterns.FILES:
        changed=0
        for a,b in zip(blobs[f].splitlines(),historical[f].splitlines(),strict=True):
            old=json.loads(a)
            rid=old['id']
            if rid not in cert['recipes']:
                assert a==b
                continue
            changed+=1
            assert a!=b
            new=json.loads(b)
            assert new['id']=='pattern_'+patterns.digest(rid)[:20]
            assert old.get('images')==new.get('images')
            assert old.get('category')==new.get('category')
            assert patterns.targets(old)!=patterns.targets(new) or old['rejected']!=new['rejected']
        assert changed==cert['changed'][f]

def test_no_new_prompt_peers(published):
    hits=list(patterns.near([patterns.question(r) for r in published]))
    assert all(not published[i]['id'].startswith(('refit_','pattern_')) for a,b,_ in hits for i in (a,b))

@pytest.mark.parametrize('kind',['ts','db','gallery','gpu','native','decoded'])
def test_gate_fails_on_missing_checks(kind):
    cert=patterns.load(patterns.CERT)
    check=cert['checks']
    if kind=='ts':check[kind]['probes']-=1
    if kind=='db':check[kind]['writes']['races']-=1
    if kind=='gallery':check[kind]['runs'][12]['frames'].reverse()
    if kind=='gpu':check[kind][1]['detected']-=1
    if kind=='native':check[kind]['wasm']['caught']-=1
    if kind=='decoded':cert[kind]['after']['desired']['pairs']=1
    with pytest.raises(ValueError):patterns.validate(cert)


@pytest.mark.parametrize('active',[True,False])
def test_actual_edits_and_release_reviews(published,active):
    if active:
        import v4_arch as arch
        published=patterns.read_rows({k:(ready.OUT/k).read_bytes() for k in patterns.FILES})
        styles=patterns.load(arch.BOOK)['choices']['ts']
    recipes=patterns.load(patterns.CERT)['recipes']
    lookup={x['id']:x for x in published}
    modules={c['name']:c for family in ('layout','spatial','service') for c in cases(family)}
    count=collections.Counter()
    for rid,rec in recipes.items():
        row=lookup['pattern_'+patterns.digest(rid)[:20]]
        if rec['kind']=='context':
            source=PRINTS[rid[len('v4_replay_'):]]
            context,_,actions=row['messages']
            snapshot=context['content']
            assert '--- '+source['path']+' ---\n' in snapshot
            for call in actions['tool_calls']:
                p=call['function']['arguments']
                assert p['file_path']==source['path']
                assert snapshot.count(p['old_string'])==1
                snapshot=snapshot.replace(p['old_string'],p['new_string'])
                count['edit']+=1
            assert '--- '+source['path']+' ---\n'+source['good'] in snapshot
            count['replay']+=1
        if 'name' not in rec:continue
        c=modules[rec['name']]
        if active:c=arch.kernels.change(c,styles[row['id']])
        count[rec['mode']]+=1
        if rec['mode']=='review':
            obj=json.loads(patterns.targets(row))
            assert obj['verdict']==rec['label']
            assert not patterns.validate_auditor_response(obj)
            if rec['label']=='FAIL':
                assert apply_patch(patterns.question(row),obj)==c['good']
        elif rec['mode']=='tool':
            turns=row['messages']
            edit,=[x['function']['arguments'] for m in turns for x in m.get('tool_calls',[]) if x['id']=='fix']
            assert edit==dict(file_path=c['path'],old_string=c['bad'],new_string=c['good'])
            for j,m in enumerate(turns):
                if m['role']=='tool':
                    action,=turns[j-1]['tool_calls']
                    assert action['id']==m['tool_call_id']
                    if action['id'] in ('red','green'):
                        assert m['content']=='Exit code '+('1' if action['id']=='red' else '0')
        elif rec['mode']=='xml':
            assert c['good'] in row['chosen'] and c['bad'] in row['rejected']
    assert count==dict(tool=432,ts=117,review=642,xml=249,replay=152,edit=353)

