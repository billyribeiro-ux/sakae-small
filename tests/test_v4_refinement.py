"""Release-critical curation, batching and training reward tests."""
from pathlib import Path
from collections import Counter
import random,sys,json
import pytest
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'pipeline'),str(ROOT/'evals')]
from v4_diversity_gate import read,DATA,BANK
from v4_diversity import PASS
from v4_policy import separate_batches
import v4_ship_reward as reward
import sakae_stack_100_grader as stack

def test_batch_separation_preserves_exposure():
    profile=json.loads((ROOT/'reports/v4_similarity.json').read_text())['after']
    for split,name,seed,epochs,n in [('sft','sft_train',20261214,1.5,28),('dpo','dpo_v4_train',20261229,1,127)]:
        rows=read(DATA/(name+'.jsonl'))
        random.Random(seed).shuffle(rows)
        ids=[r['id'] for r in rows]
        size=round(len(rows)*epochs)
        plan,stats=separate_batches(rows,profile,split,16,size)
        assert stats==dict(width=16,before=n,after=0,exposures=size)
        pairs=profile['training'][split]['separate']
        for i in range(0,size,16):
            group={r['id'] for r in plan[i:i+16]}
            assert all(group.isdisjoint(pairs.get(k,())) for k in group)
        for i in range(0,size,len(rows)):
            assert Counter(r['id'] for r in plan[i:i+len(rows)])==Counter(ids[:size-i])

def test_direct_similarity_matches_index():
    from v4_lineage import direct
    from v4_curate import edge_map
    rows=read(DATA/'dpo_v4_train.jsonl')[:40]
    rows.append(dict(rows[1],id='twin'))
    info,counts=direct(rows)
    assert info['edges']==1 and info['flagged']==2
    assert counts==Counter({r['id']:len(edges) for r,edges in zip(rows,edge_map(rows)) if edges})
    assert counts=={rows[1]['id']:1,'twin':1}

def test_reconstruct_ui_requires_correct_destination():
    from v4_curate import reconstruct
    rows=[r for r in read(DATA/'dpo_v4_train.jsonl') if r['category']=='component_edit']
    assert len(rows)==17
    for r in rows:
        assert reconstruct(r)['id']==r['id']
        with pytest.raises(ValueError):reconstruct(dict(r,chosen=r['chosen'].replace('src/lib/','src/lib/bad/')))

@pytest.mark.parametrize('bank',[BANK,ROOT/'data/sakae_mini_v4_ready/rlvr_v4_prompts.jsonl'])
def test_all_review_rollouts_require_evidence(bank):
    tasks=[r for r in read(bank) if r['track']=='ship_auditor']
    assert Counter(t['expected_verdict'] for t in tasks)=={'PASS':16,'FAIL':16}
    for t in tasks:
        case=reward.case_for(t)
        path='src/lib/Print.svelte'
        line,=[i for i,(a,b) in enumerate(zip(case['good'].splitlines(),case['bad'].splitlines(),strict=True)) if a!=b]
        bad,good=[case[k].splitlines()[line] for k in ('bad','good')]
        finding=dict(line=line+1,file=path,evidence=bad.strip(),impact=case['issue'],title=case['issue'],severity='blocker')
        patch=dict(file=path,search=bad,replace=good)
        def grade(obj):
            return reward.grade(json.dumps(obj),t,stack.grade_v4_task)
        answer=dict(PASS,verdict='FAIL',findings=[finding],patches=[patch],regression_test_patch='Replay the documented browser check for '+case['issue'])
        assert grade(PASS)['passed']==(t['expected_verdict']=='PASS')
        if t['expected_verdict']=='PASS':
            assert grade(answer)['reward']==-1.5
            continue
        assert grade(answer)['passed']
        assert grade(dict(answer,regression_test_patch=None))['reward']==.6
        decoy=dict(answer,patches=[dict(patch,replace=bad+' ')])
        assert stack.grade_v4_task(json.dumps(decoy),t,dense=True)['passed']
        assert not grade(decoy)['passed']
        for invalid in [dict(finding,line=1),dict(finding,file='wrong.ts'),dict(finding,evidence=''),dict(finding,line=True)]:
            assert grade(dict(answer,findings=[invalid]))['reward']<0
        assert grade(dict(answer,verdict=[]))['reward']<0
        assert grade(dict(answer,findings=[]))['reward']<0
        assert grade(dict(answer,patches=[dict(patch,search=' ')]))['reward']<0


def test_matched_comparison_refuses_incomplete_or_altered_runs(tmp_path):
    import v4_matched as m
    specs=m.tasks()
    assert len(specs)==315 and len({s['prompt_sha256'] for s in specs.values()})==315
    manifest=json.loads((ROOT/'reports/v4_matched_manifest.json').read_text())
    assert manifest['tasks']==specs and manifest['manifest_sha256']==m.signature(specs)
    # Exercise the loader with a toy task only, never a benchmark score.
    specs={'fixture':dict(track='toy',prompt_sha256='prompt',case_sha256='case',budget=10,checks=['works'])}
    dirs=[]
    for role in ['sakae-mini-v4','gpt-6.3-astra']:
        root=tmp_path/role
        root.mkdir()
        dirs.append(root)
        raw=role.encode()
        (root/'fixture.txt').write_bytes(raw)
        evidence=json.dumps(dict(response_sha256=m.digest(raw),case_sha256='case',grader_revision='fixture',passed=False,
                                 observations='fixture',blind_review=True,checks={'works':False})).encode()
        (root/'fixture.json').write_bytes(evidence)
        row=dict(id='fixture',model=role,revision='fixture',tokens=2,attempts=1,prompt_sha256='prompt',budget=10,
                 evidence_sha256=m.digest(evidence))
        (root/'results.jsonl').write_text(json.dumps(row)+'\n')
    assert m.compare(*dirs,specs)['scores']['overall']['both_failed']==1
    (dirs[1]/'fixture.txt').write_text('corrupt')
    with pytest.raises(ValueError):m.compare(*dirs,specs)
    (dirs[1]/'results.jsonl').write_text('')
    with pytest.raises(ValueError):m.compare(*dirs,specs)


def test_numeric_reward_refuses_unsandboxed_execution(monkeypatch):
    import v4_numerics as n
    import rlvr_grpo_v3 as trainer
    tasks=[r for r in read(BANK) if r['track']=='wasm32']
    assert len(tasks)==32
    assert sum(n.contract(t)[1] for t in tasks)==8
    monkeypatch.delenv('SAKAE_RUST_SANDBOX',raising=False)
    for task in tasks:
        with pytest.raises(RuntimeError,match='sandbox'):
            n.grade('never execute',task,{'passed':True})
        assert not trainer.grade_rollout('no response',task)['passed']
        with pytest.raises(ValueError):n.contract(dict(task,prompt='altered'))

def test_profile_integrity_and_empty_batch(monkeypatch):
    from v4_policy import separate_batches
    data=[{'id':'abc'}]
    bad={'training':{'sft':{'separate':{'abc':['absent']}}}}
    with pytest.raises(ValueError):separate_batches(data,bad,'sft',16)
    with pytest.raises(ValueError):separate_batches([],bad,'sft',16)


@pytest.mark.parametrize(('report','fields','wrong','error'),[
    ('similarity',('transition','current','edges'),1,'near-copy'),
    ('regression',('dry_runs',1,'batch_conflicts','after'),1,'trainer dry run'),
    ('capabilities',('postgres','races'),188,'runtime evidence'),
    ('routes',('apps','current',0,'passed'),False,'Multi-route'),
    ('token_audit',('valid','filtered'),1,'Tokenizer'),
    ('numerics',('wasm',),63,'Numeric'),
    ('numerics',('partial',),['unchecked'],'Numeric'),
    ('numerics',('secondary',),[],'Numeric'),
    ('matched_manifest',('tasks','visual_01','budget'),1,'comparison protocol')])
def test_preflight_blocks_evidence_drift(monkeypatch,tmp_path,report,fields,wrong,error):
    import v4_preflight as check
    original=check.REPORTS
    name='v4_'+report+'.json'
    for p in original.iterdir():
        if p.name!=name:(tmp_path/p.name).symlink_to(p,target_is_directory=p.is_dir())
    obj=json.loads((original/name).read_text())
    current=obj
    for key in fields[:-1]:current=current[key]
    current[fields[-1]]=wrong
    (tmp_path/name).write_text(json.dumps(obj))
    monkeypatch.setattr(check,'REPORTS',tmp_path)
    with pytest.raises(ValueError,match=error):check.verify(DATA,BANK)

