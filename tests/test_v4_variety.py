"""End-to-end invariants for the supervised replacement cohort."""
import collections
import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT)]
import v4_ready as pack
import v4_variety as var
from v4_policy import tag_validation,exposure_weights,separate_batches
from v4_similarity import targets,near

@pytest.fixture(scope='module')
def final():
    return pack.read(pack.OUT/'sft_train.jsonl')

@pytest.fixture(scope='module')
def parent_bytes():
    return pack.parent_corpus()[1]['sft_train.jsonl']

def test_byte_preservation_and_coverage(final,parent_bytes):
    old=pack.merged_bytes('sft_train.jsonl',pack.additions()[0])
    new=parent_bytes
    report=var.load(var.CERT)
    assert var.rebuild(old)==new
    changed=[(json.loads(a)['id'],json.loads(b)['id']) for a,b in
             zip(old.splitlines(),new.splitlines(),strict=True) if a!=b]
    assert len(changed)==1079
    assert len(report['lineage'])==1479 and sum(bool(z['former_degree']) for z in report['lineage'].values())==1475
    assert sum(r['action']=='retain' for r in report['lineage'].values())==400
    assert {a for a,b in changed}==(set(var.load(var.BASE)['deferred'])|var.EXTRA)
    assert all(report['lineage'][a]['new_id']==b for a,b in changed)
    assert len({r['id'] for r in final})==5215
    assert len({p for r in final for p in r.get('images',[])})==197

def test_all_new_prompts_and_noncanonical_forms(final,parent_bytes):
    refits=[r for r in map(json.loads,parent_bytes.splitlines()) if r['id'].startswith('refit_')]
    assert len(refits)==1079
    assert not var.scrubbed(final)
    assert not list(near([var.question(r) for r in refits]))
    answers=collections.Counter(var.key(targets(r)) for r in refits)
    assert len(answers)==1064
    assert [json.loads(target)['verdict'] for target,n in answers.items() if n>1]==['pass']
    assert max(answers.values())==16

def test_no_deferred_weight_or_panel_drift(final,monkeypatch):
    sim=pack.OUT/'similarity.json'
    state=var.load(sim)['after']
    monkeypatch.setenv('SAKAE_V4_SIMILARITY',str(sim))
    assert exposure_weights(state,'sft',final)=={}
    n=len(final)
    plan,layout=separate_batches(final,state,'sft',16,round(1.5*n),distinct_tail=pack.OUT/'core.json')
    assert plan==final+final[:round(1.5*n)-n]
    assert layout['core_rows']==5215 and layout['before']==layout['after']==layout['tail_edges']==0
    assert var.load(pack.OUT/'core.json')['full']==dict(rows=n,edges=0,comparisons=n*(n-1)//2)
    valid=pack.read(pack.OUT/'sft_valid.jsonl')
    before=var.load(var.GRAPH)['after']
    assert tag_validation(state,valid)==tag_validation(before,valid)
    assert len(set(state['checkpoint_exclusions'])-set(state['exclude_from_independent_panel']))==39
    assert set(state['eligible_clean_calibration'])-set(state['clean_calibration'])=={'v4bank_twin_pass_0041'}
    state['checkpoint_exclusions']=[]
    with pytest.raises(ValueError,match='frozen validation panel'):
        tag_validation(state,valid)

@pytest.mark.parametrize('tamper',['ledger','rust','render','test','query','shader'])
def test_corrupt_evidence_is_rejected(tamper):
    report=var.load(var.CERT)
    ledger=copy.deepcopy(report['lineage'])
    if tamper=='ledger':report['lineage'].popitem()
    if tamper=='rust':report['numeric']['metrics']['caught']-=1
    if tamper=='render':report['browser']['runs'][0]['frames'].pop()
    if tamper=='test':report['edits']['caught']-=1
    if tamper=='query':report['endpoint']['checks']-=1
    if tamper=='shader':report['shader']['results'].pop()
    with pytest.raises(ValueError):var.validate(report,ledger)

def test_edit_transcripts_replay(parent_bytes):
    rows=[r for r in map(json.loads,parent_bytes.splitlines()) if r.get('pillar')=='motion_repair']
    assert len(rows)==152
    for r in rows:
        m=r['messages']
        fs={}
        pending=None
        for turn in m[1:]:
            if turn['role']=='tool':
                assert turn['tool_call_id']==pending['id']
                if pending['id']=='inspect':fs[args['file_path']]=turn['content']
                elif pending['id']=='confirm':assert fs[args['file_path']]==turn['content']
                elif pending['id'] in ('before','after'):
                    assert turn['content']==('Exit code 1' if pending['id']=='before' else 'Exit code 0')
                pending=None
            elif turn.get('tool_calls'):
                assert pending is None
                pending,=turn['tool_calls']
                args=pending['function']['arguments']
                if pending['id']=='repair':
                    path=args['file_path']
                    assert fs[path].count(args['old_string'])==1
                    fs[path]=fs[path].replace(args['old_string'],args['new_string'])
                elif pending['id']=='test':
                    assert args['file_path'] not in fs
                    fs[args['file_path']]=args['content']
                elif pending['id'] in ('before','after'):
                    assert args['command'].startswith('node ') and args['command'][5:] in fs
        assert len(fs)==2

def test_repaint_and_reduced_motion():
    doc=pack.load(pack.REPORT/'v4_interaction_stability.json')
    pack.check_endpoints(doc)
    for field in ('end','frames','pixels'):
        bad=copy.deepcopy(doc)
        bad['results'][97]['instant'][field]='altered'
        with pytest.raises(ValueError):pack.check_endpoints(bad)

def test_trainer_rejects_older_weighted_profile(tmp_path):
    launcher=(ROOT/'runpod_v4_apex_pipeline.sh').read_text()
    guard=launcher.split('python3 - "$SFT_OUT_DIR" <<\'CHECK\'\n')[1].split('\nCHECK')[0]
    layout=dict(before=0,after=0,tail_edges=0,tail_outside_core=0,core_rows=5215)
    rec=dict(selection_rows=424,density_adjusted_rows=0,batch_conflicts=layout,skipped_rows=0,init_val_loss=1.,best_val_loss=.8)
    for delta in [{},{'density_adjusted_rows':1475},{'batch_conflicts':dict(layout,core_rows=4069)}]:
        (tmp_path/'SFT_RECEIPT.json').write_text(json.dumps(rec|delta))
        test=subprocess.run([sys.executable,'-',str(tmp_path)],input=guard,text=True,capture_output=True)
        assert (test.returncode==0)==(not delta),test.stderr

