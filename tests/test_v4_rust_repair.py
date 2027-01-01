"""V4 grading, provenance and isolation controls. Generated code is never run by pytest."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'evals'),str(ROOT)]
import v4_rust_fixture as fixtures
import v4_rust_repair as rust
import v4_smoke_relay as bridge
import v4_smoke_worker as worker
import v4_host_smoke as smoke
import rlvr_grpo_v3 as rl

TASKS=json.loads(bridge.contracts())
UPLOAD=TASKS[rust.UPLOAD]


def test_interface_scope_and_no_acceptance_leak():
    assert len(TASKS)==64
    for task in TASKS.values():
        msg=rust.messages(task)[-1]['content']
        assert msg.startswith(task['prompt'].replace('jiff 1.1.1','jiff 1.2.0')) and rust.ORACLE_NAME not in msg
        assert (rust.PORT in msg)==(task['id']==rust.UPLOAD)
        if task['track']=='wasm32':
            assert msg==task['prompt']
    prompt=rust.messages(fixtures.bug_task(UPLOAD))[-1]['content']
    assert fixtures.SOURCE not in prompt and fixtures.mutants()['early_release'] in prompt
    assert 'repair_input' not in UPLOAD


@pytest.mark.parametrize('track',['rust_2024','wasm32'])
def test_negative_only_cannot_update(track):
    task={'track':track}
    records=[dict(passed=False,reward=x) for x in [-.35,-1.,.25]]
    assert not rl.eligible_group(task,records)
    assert rl.eligible_group(task,records+[dict(passed=True,reward=.9)])
    assert not rl.eligible_group(task,[dict(passed=True,reward=1.)]*8)


def test_retry_provenance():
    original=dict(passed=[True,False]*4)
    fixed=dict(original_indexes=[1,3,5,7],passed=[False,True,False,True])
    assert smoke.acceptance(original,fixed)==dict(first_pass=4,recovered=2,after_retry=6,count=8)
    with pytest.raises(RuntimeError):
        smoke.acceptance(original,dict(fixed,original_indexes=[1,1,3,7]))
    with pytest.raises(ValueError):
        smoke.acceptance(original,dict(fixed,passed=[True]))


def test_repair_uses_real_draft_and_bounded_errors():
    raw=fixtures.fence(fixtures.mutants()['compile'])
    issue='error[E0599]: no item found in /tmp/person/details.rs'
    d=rust.diagnostics((issue+'\n')*8,'')
    assert len(d)==4 and all('E0599' in s and '/tmp' not in s and len(s)<=200 for s in d)
    grade=dict(passed=False,reason='cargo_test_failed',diagnostics=d)
    revised=rust.repair_task(UPLOAD,raw,grade)
    assert 'invalid_constructor' in revised['repair_input']
    assert d[0] in revised['repair_input'] and fixtures.SOURCE not in revised['repair_input']
    assert rust.repair_task(revised,raw,grade) is None
    assert rust.repair_task(UPLOAD,raw,dict(grade,passed=True)) is None
    assert rust.repair_task(UPLOAD,'missing fence',grade) is None


def test_worker_denies_host_and_nonisolated_grading(monkeypatch):
    with pytest.raises(RuntimeError):worker.require_isolation()
    for key in ('SAKAE_COMPILER','SAKAE_RUST_SANDBOX','SAKAE_SMOKE_RELAY'):
        monkeypatch.delenv(key,raising=False)
    with pytest.raises(RuntimeError,match='isolated'):
        rl.grade_rollout(fixtures.fence(fixtures.SOURCE),UPLOAD)
    with pytest.raises(RuntimeError):
        rl.v4_numerics.grade_worker('x',{},dict(passed=True))


def test_relay_route_never_invokes_local_compiler(monkeypatch):
    monkeypatch.setenv('SAKAE_COMPILER','docker-relay')
    monkeypatch.setattr(bridge,'request',lambda task,text:(task['id'],text))
    for task in TASKS.values():
        assert rl.grade_rollout('example',task)==(task['id'],'example')


def test_protocol_rejects_wrong_mode_and_missing_handshake():
    def child(text):return SimpleNamespace(stdout=io.StringIO(text),stdin=io.StringIO())
    with pytest.raises(RuntimeError,match='handshake'):
        bridge.relay('',child(bridge.PREFIX+'{}\n'))
    with pytest.raises(RuntimeError,match='mode'):
        bridge.relay('',child(bridge.HELLO+json.dumps(bridge.handshake('--train'))+'\n'))
    good=bridge.handshake('--smoke-only')
    with pytest.raises(RuntimeError,match='release'):
        bridge.relay('',child(bridge.HELLO+json.dumps(dict(good,release='wrong'))+'\n'))


def test_results_bound_to_exact_draft(monkeypatch):
    data=bridge.payload(UPLOAD,'candidate')
    monkeypatch.setattr(bridge.secrets,'token_hex',lambda n:'0'*(n*2))
    response={'id':bridge.digest(dict(data,challenge='0'*32)),'passed':True,'reason':'cargo_test_ok',
              'reward':1.,'diagnostics':[]}
    monkeypatch.setattr('builtins.input',lambda:json.dumps(response))
    assert bridge.request(UPLOAD,'candidate')['passed']
    with pytest.raises(RuntimeError):bridge.request(UPLOAD,'other')
    with pytest.raises(RuntimeError):bridge.request(dict(UPLOAD,bug_fix=True),'candidate')
    for key,value in [('diagnostics',['x'*201]),('passed',False),('reward',float('nan'))]:
        with pytest.raises(ValueError):bridge.valid_reply(dict(response,**{key:value}))


def test_log_excludes_compiler_payload(tmp_path,monkeypatch,capsys):
    text=bridge.HELLO+'nonce\n'+bridge.PREFIX+'private draft\nV4_RUST_GROUP results\n'
    monkeypatch.setattr(sys,'stdin',io.StringIO(text))
    out=tmp_path/'log'
    bridge.log(out)
    assert out.read_text()=='V4_RUST_GROUP results\n' and capsys.readouterr().out==text


def test_unknown_compiler_fails_before_launch():
    env=dict(os.environ,WORKSPACE='/does/not/exist',SAKAE_COMPILER='unrestricted')
    assert subprocess.run(['bash',ROOT/'runpod_v4_apex_pipeline.sh','--smoke-only'],env=env).returncode==2



def test_operator_explicit_modes_and_host():
    from v4_docker_runner import command
    for host in ['','-t','alias;echo','x@host','bad alias']:
        with pytest.raises(ValueError):command(host,'--smoke-only')
    for mode in ('--smoke-only','--train'):
        argv=command('v4-test',mode)
        assert argv[-2]=='v4-test' and argv[-1].endswith(' '+mode)
        assert 'StrictHostKeyChecking=yes' in argv and 'ForwardAgent=no' in argv
    with pytest.raises(ValueError):command('v4-test','--other')


def test_rust_comments_literals_and_coverage():
    import v4_rust_coverage as cov
    text='fn real(){ /* a /* b */ fn fake(){} */ let s=r##"try_acquire_owned"##; } // fn fake()'
    result=cov.executable(text)
    assert len(result)==len(text) and 'real' in result
    assert 'fake' not in result and 'try_acquire_owned' not in result
    signal={'V4_EXEC_49':'foo'}
    captured='test ext ... ok\ntest mine ... ok\n---- ext stdout ----\nV4_EXEC_49\n---- mine stdout ----\n'
    assert cov.missing_operations(signal,captured,'ext')==['foo']
    assert not cov.missing_operations(signal,captured+'V4_EXEC_49\n','ext')
    assert cov.missing_operations(signal,captured.replace('test mine ... ok','test mine ... ignored')+'V4_EXEC_49\n','ext')


def test_all_rust_contracts_have_live_probes():
    import v4_rust_coverage as cov
    import v4_rust_probe as probes
    snippets=probes.examples()
    count=0
    for task in TASKS.values():
        if task['track']!='rust_2024':continue
        count+=1
        original=probes.specimen(task,snippets)
        checked,markers,issue=cov.instrument(original,task)
        assert not issue and len(markers)==(2 if task['subtrack']=='jwt12' else 1)
        assert all(k in checked and k not in original for k in markers)
        inert='// '+' '.join(task['required_substrings'])+'\n#[test] fn ok(){assert!(true)}'
        assert cov.instrument(inert,task)[2]
    assert count==32
    assert cov.instrument('some code',{'id':'unrelated'})==('some code',{},None)


def test_training_sample_group_default_scorer_all_tracks(monkeypatch):
    import torch
    tok=SimpleNamespace(eos_token_id=6, decode=lambda ids, **kw:'draft' if ids==[3,4] else 'bad')
    monkeypatch.setattr(rl,'rollout_prompt',lambda *args:[1,2])
    monkeypatch.setattr(rl,'select',lambda *args:None)
    model=SimpleNamespace(device='cpu',eval=lambda:None,
                          generate=lambda **kw:torch.tensor([[1,2,3,4,6]]*2))
    calls=[]
    def grade(text,task):
        calls.append((text,task['track']))
        return {'passed':False,'reward':-.5}
    monkeypatch.setattr(rl,'grade_rollout',grade)
    for track in rl.TRACKS:
        _,_,results=rl.sample_group(model,tok,{'track':track},2,2048,.55)
        assert len(results)==2 and calls[-2:]==[('draft',track)]*2
    assert len(calls)==12


def test_stale_or_partial_execution_proof_rejected():
    from v4_preflight import verify_rust_coverage
    record=json.loads((ROOT/'reports/v4_rust_coverage.json').read_text())
    verify_rust_coverage(record)
    with pytest.raises(ValueError):
        verify_rust_coverage(dict(record,drivers={}))
    record['results'][rust.UPLOAD]['unused']='cargo_test_ok'
    with pytest.raises(ValueError):
        verify_rust_coverage(record)


def test_pinned_compiler_guidance_reaches_rollout_only_for_matching_interface():
    import v4_rust_guidance
    seen=[]
    def render(messages,**kw):
        seen.append(messages[-1]['content'])
        return 'preview'
    tok=SimpleNamespace(apply_chat_template=render,encode=lambda *args,**kw:[1])
    for task in [*TASKS.values(),fixtures.bug_task(UPLOAD)]:
        rl.rollout_prompt(tok,task,2048)
        content=seen[-1]
        assert (v4_rust_guidance.AXUM in content)==(task['id']==rust.UPLOAD)
        assert (v4_rust_guidance.BUG in content)==bool(task.get('bug_fix'))
        assert rust.ORACLE_NAME not in content and fixtures.SOURCE not in content
        assert v4_rust_guidance.AXUM not in task['prompt']



def test_full_behavior_gate_independent_attempts():
    perfect=dict(count=8,after_retry=8,first_pass=8,recovered=0)
    recovered=dict(count=8,after_retry=8,first_pass=3,recovered=5)
    assert smoke.behavior_passed(dict(build=perfect,bug_fix=recovered))
    for bad in [dict(perfect,count=1),dict(recovered,recovered=4),
                dict(recovered,recovered=4,after_retry=7),dict(perfect,first_pass=9,recovered=-1)]:
        assert not smoke.behavior_passed(dict(build=bad,bug_fix=perfect))
        assert not smoke.behavior_passed(dict(build=perfect,bug_fix=bad))
    assert not smoke.behavior_passed(dict(build=perfect))


def test_primary_error_type_position_and_macro_without_source_leak():
    def message(code,title,span):
        return json.dumps(dict(reason='compiler-message',message=dict(
            code=dict(code=code),level='error',message=title,spans=[span])))
    source=dict(file_name='src/answer_123.rs',line_start=4,column_start=12,is_primary=True,
                label='expected u64, found String',text=['PRIVATE BODY'])
    macro=dict(file_name='/private/toolchain/macros.rs',line_start=801,column_start=1,
               is_primary=True,expansion=dict(span=source))
    output='\n'.join([message('E0308','mismatched types',source),
                      message('E0369','illegal comparison',macro),
                      message('E0599','no method named `oneshot`',dict(source,line_start=9)),
                      message('E0433','unresolved `Request`',source)])
    errors,warnings=rust.compiler_messages(output,6)
    assert not warnings and len(errors)==4 and max(map(len,errors))<=200
    assert 'L4:12' in errors[0] and 'expected u64, found String' in errors[0]
    assert 'L4:12' in errors[1] and 'L9' not in errors[2]
    assert 'tower::ServiceExt' in errors[2] and 'http::Request' in errors[3]
    assert all('/private' not in e and 'PRIVATE BODY' not in e and 'answer_' not in e for e in errors)

