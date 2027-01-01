"""Rehearse the successor with a disposable adapter, one compiler retry and no persistent training."""
from dataset8 import DATA as NEW,REPORT as OUT,prev,delta as additions8,validate,BANK
from host7 import preference_delta, use_feedback
import time
from base6 import ROOT, Path, sys, json, ADD as VISUAL
from shared import ADD
from v4_host_smoke import (require, trial_dpo, adapter_digest, step, exercise_rust, find,
                           setup_policy, sft, dpo, rl)
import tempfile
import math
import gc
import os


def exercise_additions(model, opt, params, batches):
    """Rehearse a bounded set of new labels, using a disposable adapter only."""
    import itertools
    iterator = iter(batches)
    results = []
    from v4_practice import BATCHES
    for width in (*BATCHES,16,15,6,12,16):
        loss = tokens = rows = 0
        for batch in itertools.islice(iterator,width):
            n = int((batch['labels']!=-100).sum())
            require(n>0, 'No supervised labels')
            tokens += n
            loss += sft._chunked_causal_lm_loss(model,batch,weight=1/width,backward=True)
            rows += 1
        require(rows==width and math.isfinite(loss) and loss>0, 'Incomplete repair or motion batch')
        results.append(dict(rows=rows,labels=tokens,loss=loss,norm=step(params,opt)))
    require(next(iterator,None) is None, 'Extra smoke case')
    return results


def trial_sft(model, batches, checkpoint, stats, *, additions=None):
    import torch
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=2.5e-5, weight_decay=.05, betas=(.9, .95))
    model.train()
    for kind, batch in batches:
        loss = sft._chunked_causal_lm_loss(model, batch, backward=True)
        require(math.isfinite(loss) and loss > 0, 'Invalid SFT loss')
        stats[kind] = dict(loss=loss, norm=step(params, opt), tokens=batch['input_ids'].shape[-1])
    if additions is not None:
        stats['additional_sft']=exercise_additions(model,opt,params,additions)
    model.save_pretrained(str(checkpoint), selected_adapters=['default'])
    return adapter_digest(model, 'default')


def run(data, prompts, rank, alpha):
    require(data==NEW and prompts==NEW/BANK and (rank,alpha)==(64,128),'Wrong corpus or adapter')
    validate()
    fresh_sft,fresh_dpo=prev.delta()
    extra_sft,extra_dpo=additions8()
    relay=rl.relay.enabled()
    require(sys.platform=='linux' and (relay or os.environ.get('SAKAE_RUST_SANDBOX')=='1'),
            'Linux with isolated compiler required for host rehearsal')
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor
    require(torch.cuda.is_available() and torch.cuda.is_bf16_supported(including_emulation=False), 'BF16 CUDA required')
    require(torch.cuda.get_device_properties(0).total_memory >= 75*1024**3, 'Insufficient GPU memory')
    require(sft.MODEL_REV==dpo.MODEL_REV==rl.MODEL_REV and sft.MODEL_ID==dpo.MODEL_ID==rl.MODEL_ID,
            'Inconsistent base revision')
    info = json.loads((OUT/'tokens.json').read_text())
    require(sft.sha256_file(data/'V4_APEX_CORPUS_RECEIPT.json')==info['receipt'], 'Stale test vectors')
    bank_digest=sft.sha256_file(prompts)
    require(bank_digest==json.loads((data/'V4_APEX_CORPUS_RECEIPT.json').read_bytes())['rlvr_sha256'],'Stale rollout bank')
    probes = info['host_probes']
    torch.manual_seed(20261214)
    torch.cuda.reset_peak_memory_stats()
    stats = dict(gpu=torch.cuda.get_device_name(0), revision=sft.MODEL_REV, receipt=info['receipt'],
                 rank=rank,alpha=alpha,probes=probes,bank=bank_digest,
                 compiler='external-docker' if relay else 'bubblewrap',torch_version=str(torch.__version__),
                 cuda=torch.version.cuda,device_bytes=torch.cuda.get_device_properties(0).total_memory)
    processor = AutoProcessor.from_pretrained(sft.MODEL_ID, revision=sft.MODEL_REV,
                                              size={'shortest_edge':65536,'longest_edge':524288})
    tok = processor.tokenizer
    prefix = tok.encode('<|im_start|>assistant\n', add_special_tokens=False)
    def load():
        model = AutoModelForImageTextToText.from_pretrained(sft.MODEL_ID, revision=sft.MODEL_REV,
                                                            dtype=torch.bfloat16, device_map='auto')
        require(all(p.device.type=='cuda' for p in model.parameters()), 'Unexpected offload')
        require(next(model.parameters()).dtype==torch.bfloat16,'Expected BF16 base weights')
        return model
    def batches(device):
        for kind in ('train','vision'):
            row = find(data/'sft_train.jsonl', probes[kind])
            batch = sft.encode_row(row, processor, prefix, tok.eos_token_id, 24576, data/'vlm_images')
            require(batch is not None and batch['input_ids'].shape[-1]==probes[kind]['length'], 'Token mismatch')
            require(kind!='vision' or 'pixel_values' in batch, 'Missing vision input')
            yield kind, {k:v.to(device) for k,v in batch.items()}
    def additions(device):
        from v4_repair_integration import build, parent_bytes
        from v4_kinetic import rows
        raw = (data/'sft_train.jsonl').read_bytes()
        parent = parent_bytes(raw)
        rust, _ = build(parent)
        from v4_practice import verified
        delta = sft.load_jsonl(ADD/'sft_additions.jsonl')
        require(len(delta)==31,'SFT additions missing')
        art = sft.load_jsonl(VISUAL/'sft_additions.jsonl')
        require(len(art)==6,'Visual lessons missing')
        expected = rust + rows() + verified()[0] + delta + art + fresh_sft + extra_sft
        require(list(map(json.loads,raw[len(parent):].splitlines()))==expected, 'Stale addition labels')
        for row in expected:
            batch = sft.encode_row(row,processor,prefix,tok.eos_token_id,24576,data/'vlm_images')
            require(batch is not None, 'Unusable smoke case '+row['id'])
            yield {k:v.to(device) for k,v in batch.items()}

    pair = dpo.encode_pair(tok, find(data/'dpo_v4_train.jsonl', probes['dpo']), 20480)
    require(len(pair[0])+max(map(len,pair[1:]))==probes['dpo']['length'], 'Preference length mismatch')
    with tempfile.TemporaryDirectory(dir=ROOT/'exports', prefix='.v4-smoke-') as directory:
        print('Starting disposable SFT',flush=True)
        base = load()
        base.config.use_cache = False
        base.activation_checkpointing_enable(activation_checkpointing_kwargs={'use_reentrant':False})
        model = sft.attach_lora_and_verify(base, r=rank, lora_alpha=alpha)
        torch.cuda.synchronize()
        start=time.monotonic()
        expected = trial_sft(model, batches(model.device), directory, stats, additions=additions(model.device))
        torch.cuda.synchronize()
        stats['sft_seconds']=time.monotonic()-start
        del base, model
        gc.collect()
        torch.cuda.empty_cache()
        print('SFT passed, checking DPO',stats['train'],stats['vision'],flush=True)
        policy=trial_dpo(load(),directory,expected,pair,stats)
        delta=sft.load_jsonl(ADD/'dpo_additions.jsonl')
        require(delta+fresh_dpo+extra_dpo==sft.load_jsonl(data/'dpo_v4_train.jsonl')[-39:],'Stale preference labels')
        examples={r['id']:dpo.encode_pair(tok,r,20480) for r in delta}
        parameters=[p for p in policy.parameters() if p.requires_grad]
        torch.cuda.synchronize()
        start=time.monotonic()
        stats['additional_dpo'],stats['additional_dpo_norm']=preference_delta(policy,parameters,examples,expected)
        extra={r['id']:dpo.encode_pair(tok,r,20480) for r in fresh_dpo}
        stats['new_dpo'],stats['new_dpo_norm']=preference_delta(policy,parameters,extra,expected)
        torch.cuda.synchronize()
        stats['dpo24_seconds']=time.monotonic()-start
        visual={r['id']:dpo.encode_pair(tok,r,20480) for r in extra_dpo}
        # Test one full optimizer batch including a verified earlier preference.
        visual[fresh_dpo[0]['id']]=extra[fresh_dpo[0]['id']]
        stats['studio_dpo'],stats['studio_dpo_norm']=preference_delta(policy,parameters,visual,expected)
        torch.cuda.synchronize()
        stats['dpo40_seconds']=time.monotonic()-start
        del parameters
        aligned=Path(directory)/'dpo'
        policy.save_pretrained(str(aligned),selected_adapters=['default'])
        expected_dpo=adapter_digest(policy,'default')
        del policy
        gc.collect()
        torch.cuda.empty_cache()
        print('DPO passed, reloading policy and reference',stats['preference'],flush=True)
        policy,_=setup_policy(load(),aligned,20261229)
        require(adapter_digest(policy,'default')==adapter_digest(policy,'reference')==expected_dpo,
                'DPO reload differs')
        grade=rl.score_answer
        upload,=[t for t in sft.load_jsonl(prompts) if t['id']==rl.rust.UPLOAD]
        from rl8 import shared_repair
        with use_feedback(),shared_repair():
            exercise_rust(policy,tok,upload,stats,grade)
    torch.cuda.synchronize()
    stats['peak_allocated_bytes'] = torch.cuda.max_memory_allocated()
    stats['peak_reserved_bytes'] = torch.cuda.max_memory_reserved()
    stats['passed']=stats['positive_update_group'] and stats['behavior_passed'] and stats.get('reference_verified',False)
    stats['temporary_adapter_removed']=not Path(directory).exists()
    require(stats['temporary_adapter_removed'],'Smoke adapter still exists')
    print('V4_SMOKE_RESULT '+json.dumps(stats,allow_nan=False),flush=True)
    require(stats['passed'],'Require 8/8 after feedback on both Rust exercises and a verified RL update. Training blocked.')


if __name__=='__main__':
    if len(sys.argv)!=5:
        raise SystemExit('Expected DATA PROMPTS LORA_R LORA_ALPHA')
    run(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))

