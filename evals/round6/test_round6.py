"""Protocol and integration regressions. Counterfeit scores exist only as in-memory negative controls."""
from base6 import *
from collections import Counter
import re
import pytest
import subprocess
import release6 as release
from decode6 import inputs,settings
from integrate6 import BANK,COUNTS,validate
from rehearsal6 import verify_runs,verify_tiny
from bindings6 import proof
from seal6 import LOCK,structural
from controls6 import fixtures
from repairs6 import candidates


def test_exact_merger():
    validate(DATA)
    for name,n in COUNTS.items():
        expected=(PARENT/name).read_bytes()
        if name=='sft_train.jsonl':expected+=(ADD/'sft_additions.jsonl').read_bytes()
        assert (DATA/name).read_bytes()==expected
        assert len(rows(DATA/name))==n


def test_schedules_and_loss_probes():
    verify_runs(read(REPORT/'runs.json'))
    verify_tiny()


def test_reject_mutated_schedule():
    doc=read(REPORT/'runs.json')
    doc['runs'][1]['batch_conflicts']['after']=1
    with pytest.raises(ValueError):verify_runs(doc)


def test_wasm_runtime_coverage():
    d=read(REPORT/'wasm.json')
    proof(d)
    d['cases']['envelope']-=1
    with pytest.raises(ValueError):proof(d)


def test_no_override():
    release.paths(DATA,DATA/BANK)
    with pytest.raises(ValueError):release.paths(PARENT,PARENT/BANK)
    with pytest.raises(ValueError):release.paths(DATA,PARENT/BANK)


def test_precommitment():
    lock=read(LOCK)
    assert filehash(LOCK)==release.SEALED
    assert all(filehash(ROOT/k)==h for k,h in lock['files'].items())
    assert lock['checks']['count']==76
    assert lock['manifest']==release.ready.manifest(DATA)
    assert digest(structural())==lock['panel']


def test_no_previous_examples():
    examples=[r for f in ['sft_additions.jsonl'] for r in rows(ADD/f)]
    serialized=json.dumps(examples,ensure_ascii=False)
    old=panel('retry')
    assert len(old)==23
    assert not {t['id'] for t in old}&{t['id'] for t in structural()}
    for t in old+structural():assert json.dumps(t['prompt'],ensure_ascii=False)[1:-1] not in serialized
    assert max(read(REPORT/'overlap.json')[k] for k in ['highest','previous_max'])<.8


def test_mutations_and_authored_fixes():
    truth=read(HERE/'private.json')
    for t in structural():
        original,mutation=fixtures(t,truth[t['id']])
        assert original and mutation and original!=mutation
    d=read(REPORT/'repairs.json')
    assert d['authored'] and not d['model_score'] and not d['training_examples']
    assert len(d['repairs'])==23
    for t,_,p,_ in candidates():assert d['repairs'][t['id']]['sha256']==filehash(p)


def test_inputs_only_public_brief():
    class Fake:
        def apply_chat_template(self,messages,**options):
            assert messages==[dict(role='user',content=task['prompt'])]
            expected=dict(tokenize=False,add_generation_prompt=True,enable_thinking=True)
            if 'tools' in task:expected.update(tools=task['tools'])
            assert options==expected
            return '<think>\n'
        def encode(self,s,add_special_tokens):
            assert not add_special_tokens
            return [42]
    for task in structural()+panel('retry'):
        assert inputs(Fake(),task)==[42]
        with pytest.raises(ValueError):inputs(Fake(),dict(task,answer='private'))


def example():
    tasks=structural()
    results={}
    for t in tasks:
        track=t['track']
        label={'rust_build':'cargo_test','rust_repair':'cargo_test','agent':'correct_action',
               'wasm32':'native_test_and_wasm_export'}.get(track,'behavior_verified')
        results[t['id']]=dict(track=track,answer=digest(t),grade=digest(label),prompt=digest(t['prompt']),
                               tokens=21,passed=True,reason=label,finish='stop')
    def subtotal(seq):
        counts=Counter(t['track'] for t in seq)
        return dict(passed=len(seq),total=len(seq),tracks={k:[n,n] for k,n in counts.items()})
    return dict(model=read(ROOT/'reports/v4_gpu_cache.json')[0]['repo'],config=settings('fresh'),
                first_pass=True,training=False,controls=76,receipt=filehash(DATA/RECEIPT),decisions=results,
                passed=True,primary=subtotal(tasks[:32]),project=subtotal(tasks[32:]),total=subtotal(tasks))


def test_perfect_score_requires_all_tracks():
    doc=example()
    assert release.outcome(doc)
    k=structural()[32]['id']
    item=doc['decisions'][k]
    item.update(reason='failed',passed=False)
    with pytest.raises(ValueError):release.outcome(doc)
    for name in ('project','total'):
        doc[name]['passed']-=1
        doc[name]['tracks'][item['track']][0]-=1
    with pytest.raises(ValueError):release.outcome(doc)
    doc['passed']=False
    assert release.outcome(doc) is False


@pytest.mark.parametrize('field,value',[('system',True),('examples',True),('feedback',True),('attempts',2),
                                         ('revision','another'),('lock',None),('seed',-1)])
def test_guidance_or_drift(field,value):
    doc=example()
    doc['config'][field]=value
    with pytest.raises(ValueError):release.outcome(doc)


@pytest.mark.parametrize('change',['receipt','boolean','missing','duplicate','control','replay','partial','token'])
def test_forged_success(change):
    doc=example()
    d=doc['decisions']
    a,b=list(d)[:2]
    if change=='receipt':doc['receipt']=filehash(PARENT/RECEIPT)
    if change=='boolean':d[a]['passed']=1
    if change=='missing':d.pop(a)
    if change=='duplicate':d[b]['answer']=d[a]['answer']
    if change=='control':doc['controls']=75
    if change=='replay':doc['first_pass']=False
    if change=='partial':doc['project']['total']=5
    if change=='token':d[a]['tokens']=24577
    with pytest.raises(ValueError):release.outcome(doc)


def test_launcher():
    f=release.LAUNCHER
    subprocess.run(['bash','-n',f],check=True)
    body=f.read_text()
    assert body.index('release6.py verify')<body.index('release6.py gate')<body.index('host6.py')<body.index('python3 -u sft.py')
    assert 'v4_apex_' not in body and DATA.name in body
    assert subprocess.run(['bash',f],capture_output=True).returncode==2

def test_change_of_hardware_preserves_tasks():
    assert release.setup()['panel']==digest(panel('fresh'))


def test_activated_studies():
    import studies5
    samples=studies5.samples()
    assert len(samples)==6 and samples==rows(DATA/'sft_train.jsonl')[-6:]
    assert set(read(REPORT/'lessons.json')['supervised'])=={t['id'] for t in samples}
    assert not set(t['id'] for t in samples)&set(t['id'] for t in rows(PARENT/'sft_train.jsonl'))


def test_detect_prior_arithmetic_regression():
    from zipfile import ZipFile
    sys.path.insert(0,str(ROOT/'runtime/v4_round6'))
    from edge_checks import integer_edges
    from precheck import file_block
    with ZipFile(ROOT/'exports/v4-round5-local-evidence.zip') as z:
        response=json.loads(z.read('fresh/trimpeak.answer.json'))
    assert digest(response)==read(OLD/'fresh.json')['decisions']['trimpeak']['answer']
    assert len(integer_edges(file_block(response['text'])[1]))==2
    for path in (HERE/'repairs').glob('*.rs'):assert not integer_edges(path.read_text())
    assert not integer_edges('// n.abs() as u16\n x.unsigned_abs()')


def test_panel_integrity():
    import pod6
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as d:
        root=Path(d)
        packet=dict(inputs=[[3,4]],settings=dict(panel='fresh'))
        active=[]
        with pytest.raises(ValueError):
            pod6.receive(root,dict(fresh=packet),dict(event='start',panel='fresh',packet='bad'),active)
        with pytest.raises(ValueError):
            pod6.receive(root,{},dict(event='answer',index=0),active)
        assert not list(root.iterdir())


def offline_fixture(code,imports=None):
    prefix='```html\n<!doctype html>'
    if imports is not None:prefix+='<script type="importmap">'+json.dumps(dict(imports=imports))+'</script>'
    return prefix+'<script type="module">'+code+'</script>\n```'


def resolver(text):
    sys.path.insert(0,str(ROOT/'runtime/v4_round6'))
    from local_modules import localize
    return localize(text)


@pytest.mark.parametrize('declaration',["import g from 'gsap';","import {gsap as g} from 'gsap';",
    "import g from 'https://cdn.jsdelivr.net/npm/gsap@3.12.5/+esm';"])
def test_global_gsap_binding(declaration):
    code="import * as T from 'three';\n"+declaration+"// import mock from 'gsap';\ng.to({});"
    for libs in [None,dict(three='https://unpkg.com/three@0.160.0/build/three.module.js')]:
        output=resolver(offline_fixture(code,libs))
        assert "import * as T from 'three';" in output and 'const g = globalThis.gsap;' in output
        assert "// import mock from 'gsap';" in output and 'https:' not in output
        assert output==resolver(output)


@pytest.mark.parametrize('source',[
    offline_fixture('import a from "gsap";import bad from "different"'),
    offline_fixture('import {Power2} from "gsap"'),
    offline_fixture('import x from "gsap";const globalThis=3'),
    offline_fixture('import x from "gsap";import("dynamic")'),
    offline_fixture('import * as THREE from "three";import {OrbitControls} from "three/addons/controls/OrbitControls.js"'),
    offline_fixture('import y from "gsap"',{'gsap':'https://invalid.example/gsap.js'}),
    offline_fixture('import x from "gsap"',{'three':'./local.js'}),
    offline_fixture('import a from "https://unpkg.com/gsap@3.12.5/index.js?other=1"'),
    offline_fixture('import g from "gsap"').replace('type="module"','nonce="other" type="module"'),
    offline_fixture('let =;'),'plain text'])
def test_unrecognized_documents_are_unchanged(source):
    assert resolver(source)==source


def test_advisory_parser_commit():
    sys.path.insert(0,str(ROOT/'runtime/v4_round6'))
    from contract_audit import early_commit
    code="pub fn parse<'d>(buf: &mut &'d [u8])->Option<u8> { *buf = &buf[1..]; let x = buf.first()?; Some(*x) }"
    assert early_commit(code)
    assert not early_commit((HERE/'followup/readchunk.rs').read_text())
    assert not early_commit(code.replace('buf.first()?','&0'))


def test_stated_domain():
    sys.path.insert(0,str(ROOT/'runtime/v4_round6'))
    from contract_audit import review
    source='Round a positive number.\n```ts\nexport const round=(x:number)=>Math.round(x)\n```'
    result=dict(verdict='FAIL',replacement='export const round=(x:number)=>{if(x<=0) throw Error();return Math.round(x)}')
    assert review(source,json.dumps(result))
    assert not review(source.replace('a positive number','a number'),json.dumps(result))
    result['replacement']=result['replacement'].replace('Math.round','Math.ceil')
    assert not review(source,json.dumps(result))
    assert not review(source,'{"verdict":"PASS"}')


def test_scroll_requires_subject_movement():
    from scroll6 import motion,POINTS
    samples=[dict(value=136+619*p,p=p,pinned=True,extent=2400,decoration=0) for p in POINTS]
    record=dict(key='sail',samples=samples,reduced=False)
    assert motion(record)
    samples[3].update(value=136,decoration=-40)
    assert not motion(record)
    record['reduced']=True
    with pytest.raises(ValueError):motion(record)


def test_prefers_valid_interactions_and_excludes_them_from_release():
    import preferences6
    from probe6 import verify as verify_probe
    entries=preferences6.rows4()
    assert len(entries)==4 and entries==rows(preferences6.OUT/'dpo_additions.jsonl')
    active=set(t['id'] for t in rows(DATA/'dpo_v4_train.jsonl'))
    assert not active.intersection(t['id'] for t in entries)
    proof=read(preferences6.OUT/'verification.json')
    assert proof['active'] is False
    for result in proof['checks'].values():
        assert result['checks']['True']['accepted'] and not result['checks']['False']['accepted']
    probe=read(REPORT/'prospective-probe.json')
    verify_probe(probe)
    probe['reference_frozen']=False
    with pytest.raises(ValueError):verify_probe(probe)


def test_unseen_outcomes_bound_to_repairs():
    from followup6 import candidates as corrections
    scores=read(REPORT/'fresh.json')
    assert not release.outcome(scores)
    actual={t['id'] for t,_,_,_ in corrections()}
    assert actual=={k for k,d in scores['decisions'].items() if not d['passed']}
    assert not {t['id'] for t in panel('retry')} & actual
    assert not read(REPORT/'followup.json')['model_score']


def test_bound_waveform_export():
    from bindings6 import check_crossings
    info=read(REPORT/'crossings.json')
    check_crossings(info)
    info['cases']['zero_crossings']-=1
    with pytest.raises(ValueError):check_crossings(info)


def test_offline_gallery_has_no_model_submissions():
    from catalog6 import catalog
    items=catalog()
    assert len(items)==42
    assert {r['folder'] for r in items.values()}=={
        'evals/round6/repairs','evals/round6/followup','evals/round6/pairs','evals/round5/studies'}
    assert all(re.fullmatch('[a-f0-9]{64}',r['checksum']) for r in items.values())


def test_replay_recovery_cannot_replace_any_saved_answer():
    from resume6 import unfinished,config
    old=read(REPORT/'retry.json')
    recovery=unfinished()
    assert {t['id'] for t in recovery}.isdisjoint(old['decisions'])
    assert len(old['decisions'])+len(recovery)==23
    assert config()['score'] is False
    assert config()['snapshot']==settings('fresh')['revision']
    assert all(config()[field]==settings('retry')[field] for field in ['seed','params','repeat','cap'])


def test_mlx_context_penalty_excludes_prompt():
    import mlx.core as mx
    from resume6 import penalty
    proc=penalty(4,dict(repetition_penalty=1.25,repetition_context_size=2))
    logits=mx.array([[1.,-2.,3.,4.,5.,6.]])
    prompt=[1,2,3,4]
    assert proc(mx.array(prompt),logits).tolist()==[[1,-2,3,4,5,6]]
    out=proc(mx.array(prompt+[4,1,5]),logits)
    assert out.tolist()[0]==pytest.approx([1,-2.5,3,4,5,4.8])

