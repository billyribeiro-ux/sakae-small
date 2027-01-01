"""Check release bytes and outcomes separately from the retained input stage."""
from pathlib import Path
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'evals'),str(ROOT)]
import v4_arch as arch
import v4_ready as ready
from v4_similarity import key,near
from v4_variety import text_only

@pytest.fixture(scope='module')
def published():
    return arch.read_rows({k:(ready.OUT/k).read_bytes() for k in arch.FILES})

def test_prompts_across_both_stages(published):
    q=[arch.question(r) for r in published]
    assert len(set(q))==len(set(map(key,q)))==7096
    assert not list(near(q))
    assert not list(near([text_only(r) if r.get('images') else full for r,full in zip(published,q,strict=True)]))
    assert list(near(['Write a fix for record 5 in the app','WRITE a fix for record 27 in the app']))==[(1,0,1.)]

def test_implementations_across_both_stages(published):
    assert sum(arch.clean(arch.targets(r)) for r in published)==649
    assert sum(arch.clean(r['rejected'].split('</think>')[-1].strip()) for r in published if 'rejected' in r)==484
    groups=arch.peers(published,'code')
    assert len(groups)==6 and not any(groups.values())
    assert {k:len(v) for k,v in groups.items()}==arch.load(arch.BOOK)['overlap']

def test_original_edges_and_rebuilt_files(published):
    parent=ready.pattern_corpus()[1]
    cert=arch.load(arch.BOOK)
    original=arch.read_rows(parent)
    pairs=list(near([arch.question(x) for x in original]))
    involved={original[k]['id'] for i,j,_ in pairs for k in (i,j)}
    assert len(pairs)==456 and len(involved)==412
    choices=cert['choices']
    assert involved==set(choices['panelbook'])|set(choices['selected'])
    assert len(list(near([text_only(r) if r.get('images') else arch.question(r) for r in original])))==470
    assert len({tuple(i[:3]) for i in choices['styles'].values()})==149
    for first,second in [(0,1),(0,2),(1,2)]:
        assert len({(v[first],v[second]) for v in choices['panelbook'].values()})==54
    work={}
    out=arch.rebuild(parent,work)
    assert set(out)==set(arch.FILES)|{'sft_valid.jsonl'}
    for k,v in ready.extend(out).items():
        assert (ready.OUT/k).read_bytes()==v
    assert out['sft_valid.jsonl']==parent['sft_valid.jsonl']
    changed=[]
    panels=iter(work['panels'])
    assert published==arch.read_rows(ready.extend(out))
    historical=arch.read_rows(out)
    for old,new in zip(original,historical,strict=True):
        assert old['id']==new['id']
        assert old.get('images')==new.get('images')
        if old!=new:changed.append(old['id'])
        if new['id'] in choices['panelbook']:
            call,=new['messages'][-1]['tool_calls']
            assert call['function']['name']=='write_file'
            file=call['function']['arguments']
            code,bad,_=next(panels)
            assert file['path'].startswith('src/lib/') and file['path'].endswith('.svelte')
            assert file['content']==code!=bad
            assert [t['image'] for t in new['messages'][1]['content'] if t['type']=='image']==new['images']
    assert next(panels,None) is None
    assert len(changed)==2018 and changed==cert['updated']
    assert all({original[i]['id'],original[j]['id']}.intersection(changed) for i,j,_ in pairs)
    import v4_arch_scenes as scenes
    combos=choices['styles']
    for genre,count in [('mesh',143),('graphic',24)]:
        assert len({tuple(combos[r['id']][:3]) for r,m in scenes.studies(original) if m['genre']==genre})==count
    assert arch.scene_profiles(work['slides'])==cert['checks']['scene_profiles']
    assert arch.profiles(work['kernels'])==cert['checks']['profiles']
    assert len(work['reviews'])==136 and len(work['slides'])==215

@pytest.mark.parametrize('kind',['fault','motion','probes','control','interrupt','rejected_code','text','profiles','composition','renderer','engine'])
def test_reject_missing_evidence(kind):
    c=arch.load(arch.BOOK)
    e=c['checks']
    if kind=='engine':e['engines']['webkit']['runs'][1]['problems']['small']=[4]
    if kind=='renderer':e['scene_profiles']['statements']['sharedPairs']=1
    if kind=='profiles':e['profiles']['sharedPairs']=1
    if kind=='composition':e['composition']['runs'][0]['problems']['split']=[23]
    if kind=='motion':
        frame=e['architecture']['runs'][0]
        frame['mutant']=frame['end']
    if kind=='fault':
        f=e['panels']['results'][12]
        f['fault']=f['phone']
    if kind=='probes':e['ts']['caught']-=1
    if kind=='control':del c['distribution']['control']['2']
    if kind=='interrupt':e['interrupt']['focus']-=1
    if kind=='rejected_code':c['overlap'][kind]=1
    if kind=='text':c['after'][kind]=1
    with pytest.raises(ValueError):arch.validate(c)


def test_program_structure_from_source():
    import v4_arch_measure as metrics
    result=metrics.measure()
    assert result==arch.load(metrics.DEST)
    profiles=result['profiles']
    previous=arch.load(ROOT/'reports/v4_arch_before.json')['profiles']
    assert sum(previous[k+'_active']['statements']['sharedPairs'] for k in ('layout','service','spatial'))==48683
    for family in ('layout','service','spatial'):
        prior=profiles[family+'_prior']['statements']
        current=profiles[family+'_active']['statements']
        assert prior['tasks']==current['tasks']
        assert prior['profiles']==1 and current['profiles']==current['tasks']
        assert current['sharedPairs']==0
    for dimension in ('elements','statements','layout'):
        current=profiles['scenes_active'][dimension]
        prior=profiles['scenes_prior'][dimension]
        assert current['tasks']==prior['tasks']==215
        assert current['sharedPairs']<previous['scenes_active'][dimension]['sharedPairs']
        if dimension=='statements':assert current['sharedPairs']==0
        assert current['sharedPairs']*5 < prior['sharedPairs']
    panels=profiles['panels']
    assert panels['statements']['profiles']>=40 and panels['elements']['profiles']>=37
    assert panels['layout']['profiles']>=21 and panels['layout']['sharedPairs']<=57


def test_all_stages_and_rl_contracts(published):
    import v4_arch_bank as bank
    import v4_numerics as numbers
    import rlvr_grpo_v3 as trainer
    from types import SimpleNamespace
    old=ready.read(bank.BANK)
    active=ready.read(ready.BANK)
    assert trainer.balanced(active) and not trainer.verify_all_benches_disjoint(active)
    assert bank.verified()==ready.BANK.read_bytes()
    assert bank.compare(old)['pairs']==128 and bank.compare(active)['pairs']==0
    assert arch.prompts(published+active)==dict(full=0,text=0)
    assert len({key(arch.question(r)) for r in published+active})==7288
    changed=[]
    for x,y in zip(old,active,strict=True):
        if arch.question(x)!=arch.question(y):changed.append(y['id'])
        for field in ('id','track','subtrack','expected_verdict','expect','required_substrings','tools','enable_thinking'):
            assert x.get(field)==y.get(field)
        if y['track']=='wasm32':assert numbers.contract(x)==numbers.contract(y)
        if y['track']=='agentic_grounding':
            assert x['messages'][1:]==y['messages'][1:]
            path=y['expect'].get('arg_must_contain',y['expect'].get('text_must_contain_any'))[0]
            assert path in arch.question(y)
    assert len(changed)==104 and changed==arch.load(bank.REPORT)['changed']
    assert trainer.training_tasks(SimpleNamespace(data_dir=ready.OUT,prompts_jsonl=ready.BANK))==active
    with pytest.raises(ValueError,match='receipt'):
        trainer.training_tasks(SimpleNamespace(data_dir=ready.OUT,prompts_jsonl=bank.BANK))


def test_active_paired_apis_and_abi(tmp_path):
    import v4_wasm_contracts as paired
    import v4_numerics as n
    tasks=[r for r in ready.read(ready.BANK) if r['track']=='wasm32']
    names=set()
    for task in tasks:
        check,second=n.oracle(task)
        if not second:
            assert check==n.contract(task)[0]
            continue
        fn=paired.name(task)
        assert paired.description(task) in task['prompt'] and fn+'(' in check
        names.add(fn)
        assert paired.fixture(task)!=paired.fixture(task,True)
        with pytest.raises(ValueError,match='secondary'):
            n.oracle(dict(task,prompt=task['prompt'].replace(paired.description(task),'')))
        symbol=fn+'_0123456789abcdef'
        descriptor='__wbindgen_describe_'+symbol
        assert paired.bound({symbol,descriptor},fn)
        assert not paired.bound({symbol,descriptor+'1','other_'+symbol},fn)
        assert not paired.bound({descriptor},fn)
    assert len(names)==8
    file=tmp_path/'short.wasm'
    for src in (b'garbage',b'\0asm\1\0\0\0\7\7',b'\0asm\1\0\0\0\7\1\xff'):
        file.write_bytes(src)
        with pytest.raises(ValueError):paired.exports(file)

