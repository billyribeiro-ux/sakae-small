"""Integrity and grading regressions. No model, browser, network or training required."""
from pathlib import Path
import json
import sys
import pytest
sys.path.insert(0,str(Path(__file__).parent))
from infer import inputs, sha, digest, prompt, HERE
from report import bound_rows, check_grade, check_repairs, fresh_detail, verify_frames, count
from seal import check_private_test,validate,verify_controls


def test_no_changes():
    import history
    import seal
    active=seal.DATA
    with pytest.raises(RuntimeError,match='Challenge or scorer changed'):
        validate()
    with history.prior() as lock:
        assert validate()==lock
    assert seal.DATA==active
    assert lock['training'] is False
    assert lock['overlap']['highest']<.80
    assert len(lock['overlap']['nearest'])==32
    assert check_repairs()['patched_sources']==4


def test_no_gold_in_requests():
    items=inputs('fresh')
    check_private_test(items)
    assert len(set(t['id'] for t in items))==32
    cfg=json.loads((HERE/'oracles.json').read_bytes())
    for key in ['test','good']:
        wrong=[dict(t) for t in items]
        wrong[0]['prompt']+=cfg[wrong[0]['id']][key]
        with pytest.raises(ValueError):check_private_test(wrong)


def test_exact_request():
    class Recorder:
        def apply_chat_template(self,messages,**kwargs):
            self.messages=messages
            self.kwargs=kwargs
            return 'encoded'
        def encode(self,text,**kwargs):
            assert text=='encoded'
            assert kwargs=={'add_special_tokens':False}
            return [10]
    for t in inputs('fresh'):
        recorder=Recorder()
        assert prompt(recorder,t)==[10]
        assert recorder.messages==[{'role':'user','content':t['prompt']}]
        expected=dict(tokenize=False,enable_thinking=False,add_generation_prompt=True)
        if t['track']=='agent':expected.update(tools=t['tools'])
        assert recorder.kwargs==expected


def test_corrupt_controls(tmp_path):
    entries=inputs('fresh')
    rows=[dict(id=t['id'],expected=v,result=dict(passed=v),source=sha(bytes([v]))) for t in entries for v in (True,False)]
    (tmp_path/'rust.json').write_text(json.dumps(rows[:20]))
    (tmp_path/'web.json').write_text(json.dumps(rows[20:]))
    verify_controls(entries,tmp_path)
    rows[-1]['result']['passed']=True
    (tmp_path/'web.json').write_text(json.dumps(rows[20:]))
    with pytest.raises(ValueError):verify_controls(entries,tmp_path)


@pytest.mark.parametrize('ids',[['a','a'],['a'],['b','a'],['a','b','c']])
def test_reject_bad_order_or_retries(ids):
    with pytest.raises(ValueError):bound_rows([{'id':k} for k in ids],['a','b'],'test')


def test_changed_response_and_flags():
    r=dict(text='answer',tokens=4,cap=5)
    t=dict(id='123',track='agent')
    g=dict(track='agent',submission=digest(r),capped=False,grade=dict(passed=False,reason='action_mismatch'))
    check_grade(t,r,g)
    with pytest.raises(ValueError):check_grade(t,r|{'text':'corrected'},g)
    with pytest.raises(ValueError):check_grade(t,r,g|{'capped':True})
    with pytest.raises(ValueError):check_grade(t,r,g|{'grade':dict(passed=1,reason='action_mismatch')})
    assert count([g,g|{'grade':dict(passed=True)}])['percent']==50


def test_reject_flipped_pass_and_missing_observations(tmp_path):
    for track in ['3d','motion','svelte','layout','ts_repair','shipping']:
        for reason in ['behavior_verified','compile']:
            g=dict(grade=dict(passed=True,reason=reason))
            with pytest.raises(ValueError):fresh_detail(dict(track=track,id='one'),g,tmp_path)


def test_edited_or_unsafe_frame(tmp_path):
    (tmp_path/'scene.png').write_bytes(b'original')
    record={'initial':dict(file='scene.png',sha256=sha(b'original'))}
    assert verify_frames(record,tmp_path)==1
    (tmp_path/'scene.png').write_bytes(b'new')
    with pytest.raises(ValueError):verify_frames(record,tmp_path)
    record['initial']['file']='../scene.png'
    with pytest.raises(ValueError):verify_frames(record,tmp_path)
