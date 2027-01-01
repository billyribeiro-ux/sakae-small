"""Small CPU models exercise the same family, layer layout and optimizer code as V4."""
import json
import math
from pathlib import Path
from types import SimpleNamespace
import pytest
import torch
import sft
import v4_policy
from dpo_train_v4 import backward_pair
from export_mlx6 import publish, KL_LIMITS
from rlvr_grpo_v3 import stop_reason, TRACKS, policy_loss
from pipeline.v4_quality import apply_patch
from evals.run_20k_qwen_stress_replay import grade_case
from evals.sakae_stack_100_grader import check_ts_syntax,has_malformed_xml_tool_call
from rlvr_grpo_v2 import verify_prompt_bank_disjoint


def tiny():
    from transformers import Qwen3_5Config,Qwen3_5ForConditionalGeneration
    torch.set_num_threads(1)
    torch.manual_seed(5)
    config=Qwen3_5Config(
        text_config=dict(vocab_size=128,hidden_size=32,intermediate_size=64,num_hidden_layers=32,
                         num_attention_heads=2,num_key_value_heads=1,head_dim=16,linear_num_key_heads=2,
                         linear_num_value_heads=2,linear_key_head_dim=8,linear_value_head_dim=8,
                         rope_parameters={'rope_type':'default','rope_theta':10000.,'partial_rotary_factor':1.,
                                          'mrope_section':[2,3,3]},pad_token_id=0,eos_token_id=127),
        vision_config=dict(depth=1,hidden_size=32,intermediate_size=64,num_heads=2,out_hidden_size=32),
        image_token_id=124,video_token_id=125,vision_start_token_id=126)
    return Qwen3_5ForConditionalGeneration(config)


def test_sft_dpo_and_reference(tmp_path):
    model=sft.attach_lora_and_verify(tiny(),r=2,lora_alpha=4)
    model.eval()
    p,c,r=[1,2,3],[4,5,127],[6,7,127]
    batch={'input_ids':torch.tensor([p+c]),'labels':torch.tensor([[-100]*3+c])}
    with torch.no_grad():
        expected=model(**batch,use_cache=False).loss.item()
    loss=sft._chunked_causal_lm_loss(model,batch,chunk_size=2,backward=True)
    assert loss==pytest.approx(expected,abs=1e-5)
    assert any(x.grad is not None and x.grad.norm()>0 for x in model.parameters())
    model.save_pretrained(tmp_path)
    policy,params=v4_policy.setup_policy(tiny(),tmp_path,8)
    assert len(params)==496
    ref={k:v.detach().clone() for k,v in policy.named_parameters() if '.reference.' in k}
    assert len(ref)==496
    opt=torch.optim.AdamW(params,lr=1e-4)
    policy.eval()
    with torch.no_grad():
        baseline=v4_policy.completion_logps(policy,p,c)
        assert -baseline.mean().item()==pytest.approx(expected,abs=1e-5)
    val,_=backward_pair(policy,(p,c,r),.1,.1,1.)
    assert val==pytest.approx(math.log(2)+.1*expected,abs=2e-5)
    grads=[x.grad.clone() for x in params]
    opt.zero_grad(set_to_none=True)
    chosen=v4_policy.completion_logps(policy,p,c)
    rejected=v4_policy.completion_logps(policy,p,r)
    delta=chosen.sum()-rejected.sum()
    exact=torch.nn.functional.softplus(-.1*(delta-delta.detach()))-.1*chosen.mean()
    exact.backward()
    for x,g in zip(params,grads,strict=True):
        torch.testing.assert_close(x.grad,g,atol=1e-5,rtol=1e-4)
    opt.step()
    policy.eval()
    with torch.no_grad():
        updated=v4_policy.completion_logps(policy,p,c)
        assert not torch.allclose(updated,baseline)
        v4_policy.select(policy,'reference')
        torch.testing.assert_close(v4_policy.completion_logps(policy,p,c),baseline)
    for k,v in policy.named_parameters():
        if k in ref:
            assert not v.requires_grad and torch.equal(ref[k],v)


def test_missing_holdout_and_nonfinite(monkeypatch):
    model=torch.nn.Linear(1,1)
    def validate(rows):
        return sft.evaluate_valid_detailed(model,rows,None,[],0,1,None)
    with pytest.raises(ValueError):
        validate([])
    monkeypatch.setattr(sft,'encode_row',lambda *args:None)
    with pytest.raises(ValueError):
        validate([{}])
    monkeypatch.setattr(sft,'encode_row',lambda *args:{})
    monkeypatch.setattr(sft,'_chunked_causal_lm_loss',lambda *args,**kwargs:math.nan)
    with pytest.raises(FloatingPointError):
        validate([{}])


def test_kl_and_clipping():
    full=dict.fromkeys(TRACKS,1)
    assert stop_reason(0,64,{},0,.012)=='insufficient_updates'
    assert stop_reason(64,64,{},0,.012)=='missing_track_updates'
    assert stop_reason(64,64,full,.013,.012)=='kl_limit'
    assert stop_reason(64,64,full,math.nan,.012)=='kl_limit'
    assert stop_reason(64,64,full,.01,.012)=='complete'
    args=SimpleNamespace(eps_low=.20,eps_high=.28,kl_beta=0.)
    new=torch.tensor([.5,-.5],requires_grad=True)
    old=torch.zeros_like(new)
    values=policy_loss(new,old,old,torch.tensor([1.,-1.]),args)
    torch.testing.assert_close(values,torch.tensor([-1.28,.8]))
    values.sum().backward()
    assert torch.count_nonzero(new.grad)==0


def test_export_rollback(tmp_path):
    target=tmp_path/'live'
    stage=tmp_path/'staged'
    stage.mkdir()
    target.mkdir()
    (target/'EXPORT_RECEIPT.json').write_text('before')
    with pytest.raises(RuntimeError):
        publish(stage,target,lambda _:(_ for _ in ()).throw(RuntimeError('reload failed')))
    assert (target/'EXPORT_RECEIPT.json').read_text()=='before' and stage.is_dir()
    assert KL_LIMITS=={8:(.002,.005),6:(.008,.015)}


def test_false_positives_and_missing_benchmark(tmp_path):
    call={'function':{'name':'write_file','arguments':{'file_path':'/tmp/design-test/x.txt','content':''}}}
    assert not grade_case('stress_20k_direct_drizzle_todo',[call],None)[0]
    assert not check_ts_syntax('const n: number = "bad";')[0]
    assert has_malformed_xml_tool_call('<tool_call><function=read_file></function>')
    missing=tmp_path/'test.jsonl'
    with pytest.raises(FileNotFoundError):
        verify_prompt_bank_disjoint([],missing)
    missing.write_text(json.dumps({'id':'a','messages':[{'role':'user','content':'hidden prompt'}]}))
    assert verify_prompt_bank_disjoint([{'id':'b','prompt':'hidden   prompt'}],missing)==['b']


def test_dpo_loop_probe_and_partial_batch(tmp_path, monkeypatch):
    """Exercise the optimizer loop without downloading the 9B base or using private data."""
    import dpo_train_v4 as dpo
    import transformers

    args=SimpleNamespace(sft_adapter=tmp_path/'sft',output_dir=tmp_path/'out',
        dpo_jsonl=tmp_path/'pairs.jsonl',lr=1e-5,grad_accum=2,seed=5,beta=.1,
        anchor_nll_weight=.1,epochs=1.,max_seq_len=64)
    initial=sft.attach_lora_and_verify(tiny(),r=2,lora_alpha=4)
    initial.save_pretrained(args.sft_adapter)
    pair={'prompt_messages':[{'role':'user','content':'choose'}],'category':'svelte5_sk37_canon',
          'chosen':'<think>check</think>yes','rejected':'<think>check</think>no'}
    args.dpo_jsonl.write_text(''.join(json.dumps(dict(pair,id=str(i)))+'\n' for i in range(17)))
    import hashlib
    receipt=tmp_path/'V4_APEX_CORPUS_RECEIPT.json'
    receipt.write_text('{}')
    profile=tmp_path/'similarity.json'
    profile.write_text(json.dumps(dict(receipt=hashlib.sha256(receipt.read_bytes()).hexdigest(),
        after=dict(exclude_from_independent_panel=[],clean_calibration=[],valid_without_nearby=24,
                   training=dict(dpo=dict(shared_both=2,neighbors={'14': 1, '2': 1},separate={'14': ['2']}))))))
    monkeypatch.setenv('SAKAE_V4_SIMILARITY',str(profile))
    panel=[{'id':f'v4_holdout_{i}' if i<4 else f'valid_{i}'} for i in range(24)]
    (tmp_path/'sft_valid.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in panel))
    tokenizer=SimpleNamespace(encode=lambda *a,**kw:[1],eos_token_id=127)
    monkeypatch.setattr(transformers.AutoProcessor,'from_pretrained',
                        lambda *a,**kw:SimpleNamespace(tokenizer=tokenizer))
    monkeypatch.setattr(transformers.AutoModelForImageTextToText,'from_pretrained',lambda *a,**kw:tiny())
    monkeypatch.setattr(dpo,'encode_pair',lambda *a:([1,2,3],[4,5,127],[6,7,127]))
    monkeypatch.setattr(sft,'encode_row',lambda *a,**kw:{
        'input_ids':torch.tensor([[1,2,3,4,5,127]]),
        'labels':torch.tensor([[-100,-100,-100,4,5,127]])})
    assert dpo.run_training(args)==0
    report=json.loads((args.output_dir/'DPO_V4_RECEIPT.json').read_text())
    assert report['steps_completed']==9 and report['skipped_overlong']==0
    assert report['density_adjusted_pairs']==2
    assert report['batch_conflicts']==dict(width=2,exposures=17,before=1,after=0)
    mid,=report['intermediate_probes']
    assert mid['step']==8
    assert mid['ids']==report['sft_probe']['ids']==report['dpo_probe']['ids']==[r['id'] for r in panel]
    assert all(math.isfinite(p['mean_nll']) for p in [report['sft_probe'],mid,report['dpo_probe']])
    assert (args.output_dir/'adapter_model.safetensors').is_file()
    assert not (args.output_dir/'reference').exists()
