"""Bounded, disposable pre-training rehearsal. Invoke after the launcher's isolated compiler tests."""
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import sft
import dpo_train_v4 as dpo
import rlvr_grpo_v3 as rl
from v4_policy import select, setup_policy, completion_logps


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def adapter_digest(model, which):
    import torch
    prefix = '.' + which + '.'
    tensors = sorted((name.replace(prefix, '.adapter.'), p) for name, p in model.named_parameters()
                     if 'lora_' in name and prefix in name)
    require(len(tensors) == 496, 'Unexpected adapter topology')
    signature = hashlib.sha256()
    for name, p in tensors:
        require(torch.isfinite(p).all().item(), 'Nonfinite adapter value')
        signature.update(name.encode())
        signature.update(p.detach().float().contiguous().cpu().numpy().tobytes())
    return signature.hexdigest()


def step(params, optimizer):
    import torch
    require(all(p.grad is not None for p in params), 'Disconnected adapter')
    norm = float(torch.nn.utils.clip_grad_norm_(params, 1., error_if_nonfinite=True))
    require(norm > 0 and math.isfinite(norm), 'Invalid gradients')
    optimizer.step()
    optimizer.zero_grad(set_to_none=True)
    return norm


def exercise_additions(model, opt, params, batches):
    """Rehearse a bounded set of new labels, using a disposable adapter only."""
    import itertools
    iterator = iter(batches)
    results = []
    from v4_practice import BATCHES
    for width in BATCHES:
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


def trial_dpo(base, checkpoint, expected, encoded, stats):
    import torch
    model, params = setup_policy(base, checkpoint, 20261229)
    require(adapter_digest(model, 'default') == adapter_digest(model, 'reference') == expected,
            'Checkpoint or reference differs after reload')
    opt = torch.optim.AdamW(params, lr=1.5e-5, weight_decay=.01, betas=(.9, .95))
    loss, _ = dpo.backward_pair(model, encoded, .1, .1, 1.)
    require(math.isfinite(loss), 'Nonfinite preference loss')
    stats['preference'] = dict(loss=loss, norm=step(params, opt))
    require(adapter_digest(model, 'default') != expected and adapter_digest(model, 'reference') == expected,
            'Policy did not change or reference moved')
    require(all(not p.requires_grad and p.grad is None for k,p in model.named_parameters()
                if '.reference.' in k), 'Trainable reference')
    return model


def trial_update(model,prompt,answers,rewards,stats):
    """Exercise the two-pass policy update on actual samples with a frozen DPO copy."""
    import torch
    from types import SimpleNamespace
    advantages=rl.v2.compute_group_advantages(rewards)
    require(advantages is not None, 'No reward variation in rollout')
    require(len(answers)==len(rewards)==8 and all(answers),'Incomplete group')
    args=SimpleNamespace(eps_low=.20,eps_high=.28,kl_beta=.04)
    total=sum(map(len,answers))
    select(model,'default')
    params=[p for p in model.parameters() if p.requires_grad]
    optimizer=torch.optim.AdamW(params,lr=2.5e-6,weight_decay=.01,betas=(.9,.95))
    before=adapter_digest(model,'default')
    require(before==adapter_digest(model,'reference'),'Initial RL policy and reference differ')
    model.eval()
    with torch.no_grad():
        old=[completion_logps(model,prompt,x) for x in answers]
        select(model,'reference')
        frozen=[completion_logps(model,prompt,x) for x in answers]
        select(model,'default')
        for x,y in zip(old,frozen,strict=True):
            require(torch.isfinite(x).all().item() and torch.isfinite(y).all().item(),'Invalid rollout scores')
    ema=0.
    stats['rl_updates']=[]
    for epoch in range(2):
        model.train()
        objective=0.
        for answer,prior,ref,adv in zip(answers,old,frozen,advantages,strict=True):
            value=rl.policy_loss(completion_logps(model,prompt,answer),prior,ref,adv,args).sum()/total
            require(torch.isfinite(value).item(),'Nonfinite policy objective')
            objective+=float(value.detach())
            value.backward()
        norm=step(params,optimizer)
        model.eval()
        with torch.no_grad():
            kl=0.
            for answer,ref in zip(answers,frozen,strict=True):
                delta=ref-completion_logps(model,prompt,answer)
                kl+=float((delta.expm1()-delta).sum())/total
        ema=kl if epoch==0 else .9*ema+.1*kl
        stats['rl_updates'].append(dict(norm=norm,loss=objective,kl=kl,kl_ema=ema))
        require(math.isfinite(ema) and ema<=.012,'KL drift exceeded the training limit')
        require(adapter_digest(model,'reference')==before,'RL reference moved')
    require(adapter_digest(model,'default')!=before,'No RL policy change')
    stats['reference_verified']=True

def summarize(task, tok, answers, results, *, kind, temperature, indexes=None):
    require(len(answers)==len(results)>0 and all(answers), 'Missing graded answers')
    rewards=[float(r['reward']) for r in results]
    require(all(math.isfinite(r) for r in rewards),'Invalid reward')
    return dict(id=task['id'],kind=kind,temperature=temperature,
                rewards=rewards,reasons=[r['reason'] for r in results],passed=[r['passed'] for r in results],
                diagnostics=[r.get('diagnostics',[]) for r in results],
                tokens=list(map(len,answers)),thinking=rl.rollout_thinking(task,2048),
                ended=[row[-1]==tok.eos_token_id for row in answers],
                answer_sha256=[hashlib.sha256(json.dumps(ids).encode()).hexdigest() for ids in answers],
                original_indexes=indexes,nonconstant=rl.v2.compute_group_advantages(rewards) is not None)


def trial_rollout(model,tok,tasks,stats,grade=None,*,kind="build",temperature=.55,records=None):
    import torch
    task=next(t for t in tasks if t['track']=='rust_2024')
    scorer=grade or rl.score_answer
    prompt,answers,results=rl.sample_group(model,tok,task,8,2048,temperature,scorer)
    with torch.no_grad():
        for answer in answers:
            require(torch.isfinite(completion_logps(model,prompt,answer)).all().item(),'Nonfinite log probability')
    if records is not None:records.extend(results)
    row=summarize(task,tok,answers,results,kind=kind,temperature=temperature)
    stats['generation']=row
    return prompt,answers,row['rewards']


def revision_task(task,raw,grade):
    base={k:v for k,v in task.items() if k!='repair_input'}
    retry=rl.rust.repair_task(base,raw,grade)
    if retry is None:
        retry=dict(task, repair_input=(
            'Your previous response was cut off or had no complete Rust block. '
            'Return one shorter, complete Rust fence with the entire file and minimal working tests. '
            'No analysis or commentary.'))
    if task.get('bug_fix'):
        retry['repair_input']=task['repair_input']+'\n\n'+retry['repair_input']
    return retry


def retry_failures(model,tok,task,answers,records,grade):
    """One revision per failed draft. Distinct input contexts cannot be a GRPO training group."""
    import torch
    indexes=[i for i,r in enumerate(records) if not r['passed']]
    if not indexes:return None
    batch=[]
    for i in indexes:
        ids=answers[i]
        raw=tok.decode(ids[:-1] if ids[-1]==tok.eos_token_id else ids,skip_special_tokens=False)
        retry=revision_task(task,raw,records[i])
        batch.append(rl.rollout_prompt(tok,retry,2048))
    width=max(map(len,batch))
    pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    inputs=torch.tensor([[pad]*(width-len(row))+row for row in batch],device=model.device)
    mask=torch.tensor([[0]*(width-len(row))+[1]*len(row) for row in batch],device=model.device)
    select(model,'default')
    model.eval()
    with torch.no_grad():
        out=model.generate(input_ids=inputs,attention_mask=mask,do_sample=True,use_cache=True,
            temperature=.35,top_k=20,top_p=.95,max_new_tokens=2560,pad_token_id=tok.eos_token_id)
    require(out.shape[0]==len(batch) and out.shape[1]>width,'Missing repair')
    corrected,grades=[],[]
    for row in out[:,width:].tolist():
        ids=row[:row.index(tok.eos_token_id)+1] if tok.eos_token_id in row else row
        raw=tok.decode(ids[:-1] if ids[-1]==tok.eos_token_id else ids,skip_special_tokens=False)
        corrected.append(ids)
        grades.append(grade(task,raw))
    return summarize(task,tok,corrected,grades,kind='bug_revision' if task.get('bug_fix') else 'revision',temperature=.35,indexes=indexes)


def acceptance(primary,repairs):
    original=primary['passed']
    require(len(original)==8 and all(type(v) is bool for v in original),'Bad primary outcomes')
    after=list(original)
    if repairs:
        indexes=[i for i,v in enumerate(original) if not v]
        require(repairs['original_indexes']==indexes,'Invalid retry provenance')
        for i,passed in zip(indexes,repairs['passed'],strict=True):
            require(type(passed) is bool,'Bad repair outcome')
            after[i]=passed
    return dict(first_pass=sum(original),recovered=sum(after)-sum(original),after_retry=sum(after),count=8)


def behavior_passed(scores):
    # One retry per failed draft. Never substitute another draw or a shared group.
    return (set(scores)=={'build','bug_fix'}
            and all(item['count']==item['after_retry']==8
                    and item['first_pass']+item['recovered']==8
                    and min(item['first_pass'],item['recovered'])>=0
                    for item in scores.values()))


def exercise_rust(policy,tok,task,stats,grade):
    from v4_rust_fixture import bug_task
    candidates=[]
    stats['attempts']=[]
    stats['acceptance']={}
    def record(row):
        stats['attempts'].append(row)
        print('V4_RUST_GROUP '+json.dumps(row,allow_nan=False),flush=True)
    def rollout(source,kind,temp):
        records=[]
        group=trial_rollout(policy,tok,[source],stats,grade,kind=kind,temperature=temp,records=records)
        summary=stats['generation']
        record(summary)
        if rl.eligible_group(source,records):
            candidates.append((kind,summary,group))
        return group,records,summary
    group,grades,primary=rollout(task,'build',.55)
    retry=retry_failures(policy,tok,task,group[1],grades,grade)
    if retry:record(retry)
    stats['acceptance']['build']=acceptance(primary,retry)
    existing=bug_task(task)
    fixes,fix_grades,bug=rollout(existing,'bug_fix',.4)
    second=retry_failures(policy,tok,existing,fixes[1],fix_grades,grade)
    if second:record(second)
    stats['acceptance']['bug_fix']=acceptance(bug,second)
    if not candidates:
        index,draft=rl.first_repair(task,tok,group[1],grades)
        if draft is not None:
            stats['repair_source_index']=index
            rollout(draft,'shared_repair',.4)
    if candidates:
        kind,stats['generation'],chosen=candidates[0]
        stats['update_source']=kind
        trial_update(policy,*chosen,stats)
    stats['positive_update_group']=bool(candidates)
    stats['behavior_passed']=behavior_passed(stats['acceptance'])



def find(path, probe):
    matches = [row for row in sft.load_jsonl(path) if row['id']==probe['id']]
    require(len(matches)==1, 'Probe row missing or duplicated')
    return matches[0]


def run(data, prompts, rank, alpha):
    relay=rl.relay.enabled()
    require(sys.platform=='linux' and (relay or os.environ.get('SAKAE_RUST_SANDBOX')=='1'),
            'Linux with isolated compiler required for host rehearsal')
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor
    require(torch.cuda.is_available() and torch.cuda.is_bf16_supported(including_emulation=False), 'BF16 CUDA required')
    require(torch.cuda.get_device_properties(0).total_memory >= 75*1024**3, 'Insufficient GPU memory')
    require(sft.MODEL_REV==dpo.MODEL_REV==rl.MODEL_REV and sft.MODEL_ID==dpo.MODEL_ID==rl.MODEL_ID,
            'Inconsistent base revision')
    info = json.loads((ROOT/'reports/v4_ready_tokens.json').read_text())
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
        expected = rust + rows() + verified()[0]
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
        expected = trial_sft(model, batches(model.device), directory, stats, additions=additions(model.device))
        del base, model
        gc.collect()
        torch.cuda.empty_cache()
        print('SFT passed, checking DPO',stats['train'],stats['vision'],flush=True)
        policy=trial_dpo(load(),directory,expected,pair,stats)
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

