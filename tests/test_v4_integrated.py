"""Independent release checks for repair provenance, motion controls and the smoke batch."""
import json
from pathlib import Path
import shutil
import sys

import pytest
import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT),str(ROOT/'tests')]
import v4_repair_integration as repair
import v4_kinetic as motion
import v4_ready as ready
import v4_host_smoke as smoke
from test_v4_training import tiny


def test_accepted_edits_are_the_training_targets():
    raw=(ready.OUT/'sft_train.jsonl').read_bytes()
    parent=repair.parent_bytes(raw)
    additions=list(map(json.loads,raw[len(parent):].splitlines()))
    rows,proof=repair.build(parent)
    assert proof==ready.load(ready.OUT/ready.RECEIPT)['rust_repair']
    assert additions==rows+motion.rows()+ready.practice.verified()[0] and len(rows)==44
    staged=ready.read(repair.REPLAY/'cases.jsonl')
    for row,case in zip(rows,staged,strict=True):
        patch=json.loads(row['messages'][-1]['content'])
        restored=repair.restore(case['defective'],patch)
        assert restored==repair.restore(case['defective'],case['patch'])
        assert repair.digest(restored.encode())==case['corrected_sha256']
        assert row['id']==case['id'] and row['topic']==case['kind']
    assert set(proof['codes'])>=repair.OBSERVED
    assert len(set(proof['source_by_id'].values()))==44
    assert len(proof['families'])==22
    assert not {r['id'] for r in additions}&{r['id'] for r in ready.read(ready.OUT/'sft_valid.jsonl')}


@pytest.mark.parametrize('name',['receipt.json','cases.jsonl','candidate_patches.jsonl','cargo.json'])
def test_stale_replay_rejected(tmp_path,name):
    path=tmp_path/'replay'
    shutil.copytree(repair.REPLAY,path)
    with (path/name).open('ab') as f:f.write(b' ')
    with pytest.raises(ValueError,match='Rust repair evidence'):
        repair.build(repair.parent_bytes((ready.OUT/'sft_train.jsonl').read_bytes()),path)


def test_ambiguous_and_noop_provenance_rejected():
    with pytest.raises(ValueError,match='ambiguous'):
        repair.restore('aa',dict(search='a',replace='b'))
    with pytest.raises(ValueError,match='wrong parent'):
        repair.parent_bytes(b'not a release')


@pytest.mark.parametrize('kind',['missing','execution','frame','accessibility','damping','mutant','context'])
def test_motion_controls_fail_closed(kind):
    proof=ready.load(motion.PROOF)
    result=proof['results']
    lamp=next(x for x in result if x.get('restored'))
    if kind=='missing':result.pop()
    if kind=='execution':lamp['errors']=['page error']
    if kind=='frame':lamp['last']=lamp['first']
    if kind=='accessibility':lamp['violations']=[['color-contrast']]
    if kind=='damping':lamp['frames']=1
    if kind=='mutant':next(x for x in result if x['fault'])['failed']=[]
    if kind=='context':lamp['restored']=False
    with pytest.raises(ValueError,match='Motion evidence'):
        motion.validate(proof)


def test_each_motion_patch_restores_rendered_source():
    cases=dict(motion.variants())
    from PIL import Image
    for row in motion.rows():
        _,name,kind=row['id'].split('_')
        if kind=='concept':continue
        text=row['messages'][-1]['content']
        if kind=='component':
            assert text.split('\n',1)[1].rsplit('\n',1)[0]==cases[name]
            assert len(row['images'])==4
            for path,width in zip(row['images'],[390,1280,1280,1280],strict=True):
                with Image.open(ready.OUT/'vlm_images'/path) as image:
                    assert image.size==(width,800)
                    image.verify()
        else:
            patch=json.loads(text)
            assert repair.restore(cases[name+'_'+kind],patch)==cases[name]


def test_additional_batches_tiny_optimizer():
    import sft
    model=sft.attach_lora_and_verify(tiny(),r=2,lora_alpha=4)
    params=[p for p in model.parameters() if p.requires_grad]
    opt=torch.optim.AdamW(params,lr=2.5e-5)
    batch={'input_ids':torch.tensor([[1,2,3,4,127]]),'labels':torch.tensor([[-100,-100,-100,4,127]])}
    before=smoke.adapter_digest(model,'default')
    rows=smoke.exercise_additions(model,opt,params,iter([batch]*72))
    assert [r['rows'] for r in rows]==[16,16,12,12,16]
    assert sum(x['labels'] for x in rows)==144 and all(x['norm']>0 for x in rows)
    assert smoke.adapter_digest(model,'default')!=before
    with pytest.raises(RuntimeError,match='Incomplete'):
        smoke.exercise_additions(model,opt,params,[])



def test_test_failure_location_has_no_user_output():
    import v4_rust_repair as rr
    text=("thread 'one' panicked at src/answer_"+'a'*64+".rs:15:6:\n"
          "left: private-value\nright: secret\n"
          "thread 'hidden' panicked at src/answer_"+'a'*64+".rs:78:1:\n"
          "test result: FAILED. 0 passed; 2 failed\n")
    notes=rr.diagnostics("error: test failed, to rerun pass `--lib`",text,22)
    assert len(notes)==1 and "L15:6" in notes[0]
    assert all(value not in str(notes) for value in ['private','secret','78:1','answer_','--lib'])
    assert "15:6" not in str(rr.diagnostics("",text,3))


def test_local_revision_keeps_original_issue_and_diagnostic():
    import v4_rust_fixture as fixture
    import v4_local_smoke as local
    from types import SimpleNamespace
    task=fixture.bug_task(next(t for t in ready.read(ready.BANK) if t['id']==fixture.UPLOAD))
    calls=[]
    def render(msg,**kw):
        calls.append(msg[-1]['content'])
        return 'ok'
    tok=SimpleNamespace(apply_chat_template=render,encode=lambda *a,**kw:[1,2])
    rows=[dict(grade=dict(passed=True)) for _ in range(8)]
    rows[4]=dict(text=fixture.fence('fn incomplete() {}'),
        grade=dict(passed=False,reason='cargo_test_failed',diagnostics=['error[E0382] L1:1: moved']))
    indexes,inputs=local.prompts(tok,task,rows)
    assert indexes==[4] and inputs==[[1,2]] and len(calls)==1
    assert all(t in calls[0] for t in ['storage_fault','fn incomplete','L1:1','moved'])
    assert fixture.SOURCE not in calls[0]


def test_typed_sections_never_supply_missing_bodies():
    import v4_rust_sections as parts
    import v4_rust_fixture as fixture
    task=next(t for t in ready.read(ready.BANK) if t['id']==fixture.UPLOAD)
    specs=parts.sections(task)
    assert [s.name for s in specs]==['route','action','pair']
    assert 'try_acquire_owned' not in parts.assemble(task,dict(route='',action='',pair=''))
    sample='    let msg = "}"; /* } */\n    todo!()\n}'
    assert parts.extract(specs[0],sample+'\nfn extraneous() {}')==specs[0].start+sample
    assert parts.extract(specs[0],'not_closed')==specs[0].start+'not_closed'
    source=parts.assemble(fixture.bug_task(task),dict(edit='bad_line',regression='bad_test'))
    assert 'bad_line' in source and 'bad_test' in source and 'storage_fault' in source
    assert 'try_acquire_owned' not in source


def test_revision_scope():
    import v4_rust_sections as parts
    edits={'a':'line a','b':'line b'}
    text='head\nline a\nline b'
    assert parts.affected(edits,text,dict(diagnostics=['error[E0382] L3:7: moved']))=={'b'}
    assert parts.affected(edits,text,dict(diagnostics=[]))=={'a','b'}



@pytest.mark.parametrize("change", ["image","rows","loss","labels","receipt","script"])
def test_active_proof_rejects_drift(change):
    from v4_preflight import verify_additions
    cpu,proof,coverage=[ready.load(ready.REPORT/("v4_"+key+".json")) for key in
                        ("additions_cpu","active_repair_replay","rust_coverage")]
    verify_additions(cpu,proof,coverage)
    if change=='image':proof['image']='old'
    if change=='rows':cpu['rows'].popitem()
    if change=='loss':cpu['batches'][0]['loss']=float('nan')
    if change=='labels':cpu['batches'][0]['labels']-=1
    if change in ('receipt','script'):cpu[change]='old'
    with pytest.raises(ValueError):
        verify_additions(cpu,proof,coverage)



def test_suggestions_are_bounded_to_the_submitted_line():
    import v4_rust_repair as rust
    import v4_rust_guidance as guidance
    span=dict(file_name='src/answer_'+'a'*64+'.rs',line_start=1,line_end=1,
              column_start=14,column_end=14,suggested_replacement='.clone()',
              suggestion_applicability='MachineApplicable',text=[{'text':'never send snippet'}])
    def hint(change):
        return rust.ownership_hint(dict(children=[dict(level='help',spans=[span|change])]),1)
    assert hint({})=='rustc suggests inserting .clone() at L1:14'
    for change in [dict(line_start=2,line_end=2),dict(column_end=16),dict(suggested_replacement='unsafe'),
                   dict(text=[dict(text='V4_EXEC_example')]),dict(file_name='/elsewhere.rs')]:
        assert not hint(change)
    text='Failed draft:\n```rust\nconsume(slots);\n```\nCompiler or test feedback:\n'+hint({})
    assert 'consume(slots.clone());' in guidance.feedback(text)
    assert 'consume(slots.clone());' not in guidance.feedback(text.replace('L1:', 'L5:'))
    assert 'never send snippet' not in guidance.feedback(text)


def test_guidance_leaves_behavior_to_generated_code():
    import v4_rust_guidance as guidance
    import v4_rust_repair as rr
    import v4_rust_fixture as fixture
    for hint in [guidance.AXUM,guidance.BUILD,guidance.BUG]:
        assert rr.ORACLE_NAME not in hint and 'v4_external_acceptance' not in hint
        assert fixture.SOURCE not in hint
    from v4_rust_coverage import executable
    template=executable(guidance.BUILD.split('#![forbid',1)[1])
    assert all(s not in template for s in ['.route(','.with_state(','.try_acquire_owned(','.oneshot(','assert_eq!'])
    assert 'assert_eq!' not in executable(guidance.BUG.split('#[tokio::test]')[-1])



def test_rust_repair_advice_distinguishes_conversion_from_body_errors():
    from v4_rust_guidance import feedback
    marker = "\nCompiler or test feedback:\n"
    conversion = marker + "error[E0277] L4:32: the `?` operator requires FromResidual"
    bad_body = marker + "error[E0277] the trait bound Body: From<char> is not satisfied"
    assert "let-else" in feedback(conversion)
    assert "Body::from" not in feedback(conversion)
    assert "Body::from" in feedback(bad_body)
    assert "map_err" not in feedback(bad_body)
    assert feedback("error[E0277] in an untrusted draft") == ""


def test_copying_a_wrong_hint_cannot_expose_acceptance_source():
    import v4_rust_guidance as guidance
    from v4_rust_repair import ORACLE_NAME
    text = "Compiler or test feedback:\n" + ORACLE_NAME + " " + "error[E0277] FromResidual"
    response = guidance.feedback(text)
    assert ORACLE_NAME not in response and "FromResidual" not in response

