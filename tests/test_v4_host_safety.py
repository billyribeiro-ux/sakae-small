"""Check smoke-only isolation, command modes and the real disposable update logic."""
import os
from pathlib import Path
import subprocess
import sys
import json

import pytest
import torch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'pipeline')]
from test_v4_training import tiny
import sft
import v4_host_smoke as smoke
import v4_smoke_relay as bridge
import v4_policy


@pytest.mark.parametrize('args,relay',[([],False),([''],False),(['--train'],True),(['--verify-only'],True)])
def test_require_explicit_training_mode(args,relay):
    env=dict(os.environ,WORKSPACE='/nonexistent',SAKAE_SMOKE_RELAY=str(int(relay)))
    assert subprocess.run(['bash',ROOT/'runpod_v4_apex_pipeline.sh',*args],env=env).returncode==2


def test_bound_reply(monkeypatch):
    t={'track':'rust_2024'}
    message={'id':bridge.digest(bridge.payload(t,'good')),'passed':True,'reward':1.}
    monkeypatch.setattr('builtins.input',lambda:json.dumps(message))
    assert bridge.request(t,'good')['passed']
    with pytest.raises(RuntimeError):bridge.request(t,'stale')
    message['reward']=float('nan')
    with pytest.raises(ValueError):bridge.request(t,'good')


def test_live_update_and_zero_variance(tmp_path):
    with pytest.raises(RuntimeError,match='variation'):
        smoke.trial_update(None,[],[],[0.]*8,{})
    policy=sft.attach_lora_and_verify(tiny(),r=2,lora_alpha=4)
    policy.save_pretrained(tmp_path)
    model,_=v4_policy.setup_policy(tiny(),tmp_path,20261229)
    answers=[[j+5,8,127] for j in range(8)]
    stats={}
    smoke.trial_update(model,[2,3,4],answers,[1.,-1.]*4,stats)
    assert len(stats['rl_updates'])==2 and stats['reference_verified']
    assert all(row['norm']>0 and row['kl_ema']<=.012 for row in stats['rl_updates'])



def test_pinned_kernel_cache(tmp_path):
    import hashlib
    from v4_gpu_cache import verify
    row = dict(kind="kernel", repo="kernels-community/example", snapshot="a" * 40, ref="v2",
               files={"build/module.py": [3, hashlib.sha256(b"abc").hexdigest()]})
    repo = tmp_path / "kernels--kernels-community--example"
    target = repo / "snapshots" / row["snapshot"] / "build/module.py"

    def fetch(**kwargs):
        assert kwargs == dict(repo_type="kernel", repo_id=row["repo"], revision=row["snapshot"],
                              cache_dir=str(tmp_path), allow_patterns=["build/module.py"], token=False)
        target.parent.mkdir(parents=True)
        target.write_bytes(b"abc")

    assert verify(tmp_path, row, fetch) == verify(tmp_path, row) == 1
    blob = tmp_path / "blobs" / "ab" / "shared"
    blob.parent.mkdir(parents=True)
    target.rename(blob)
    target.symlink_to(blob)
    assert verify(tmp_path, row) == 1
    sibling = tmp_path / "an-unrelated-repository"
    sibling.write_bytes(b"abc")
    target.unlink()
    target.symlink_to(sibling)
    with pytest.raises(ValueError, match="invalid file"):
        verify(tmp_path, row)
    target.unlink()
    target.write_bytes(b"abd")
    with pytest.raises(ValueError, match="checksum"):
        verify(tmp_path, row)
    target.write_bytes(b"abc")
    (repo / "refs/v2").write_text("f" * 40)
    with pytest.raises(ValueError, match="drift"):
        verify(tmp_path, row, fetch)
    target.with_suffix(".so").write_bytes(b"extra")
    with pytest.raises(ValueError, match="contents"):
        verify(tmp_path, row)


def test_gpu_lock_covers_model_and_kernels():
    from v4_gpu_cache import LOCK
    rows = json.loads(LOCK.read_text())
    base, = [r for r in rows if r["kind"] == "model"]
    assert (base["repo"], base["snapshot"]) == (sft.MODEL_ID, sft.MODEL_REV)
    assert len([n for n in base["files"] if n.endswith(".safetensors")]) == 4
    assert {r["repo"].split("/")[1] for r in rows if r["kind"] == "kernel"} == {
        "activation", "fla", "einops", "mamba-ssm"}



def test_rollout_budget_preserves_tools_and_longer_tasks():
    import rlvr_grpo_v3 as rl
    from types import SimpleNamespace
    seen = {}
    tok = SimpleNamespace(apply_chat_template=lambda messages, **kw: seen.update(kw) or messages[0]["content"],
                          encode=lambda s, **kw: list(s.encode()))
    rust = dict(track="rust_2024", prompt="qa", enable_thinking=True)
    assert rl.rollout_prompt(tok, rust, 2048) == [113, 97] and not seen["enable_thinking"]
    assert rl.rollout_thinking(rust, 4096)
    assert not rl.rollout_thinking(dict(rust, enable_thinking=False), 4096)
    tools = [{"type": "function"}]
    task = dict(track="agentic_grounding", messages=[{"role": "user", "content": "go"}], tools=tools)
    assert rl.rollout_prompt(tok, task, 2048) == [103, 111]
    assert seen["enable_thinking"] and seen["tools"] == tools

