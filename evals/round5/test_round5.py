"""Protocol and integration regressions. Counterfeit scores exist only as in-memory negative controls."""
from shared import *
from collections import Counter
import pytest
import subprocess
import release5 as release
from generate import inputs,settings
from integrate import BANK,COUNTS,DELTA,validate
from rehearsal import verify_runs,verify_tiny
from bindings5 import proof
from seal5 import LOCK,structural
from controls5 import fixtures
from repair_tests import candidates


def test_exact_merger():
    validate(DATA)
    for name,n in COUNTS.items():
        expected=(PARENT/name).read_bytes()
        if name in DELTA:expected+=(ADD/DELTA[name]).read_bytes()
        assert (DATA/name).read_bytes()==expected
        assert len(rows(DATA/name))==n


def test_schedules_and_loss_probes():
    verify_runs(read(REPORT/'runs.json'))
    verify_tiny()
    from reload5 import verify
    verify(read(REPORT/'reload.json'))


def test_reject_mutated_schedule():
    doc=read(REPORT/'runs.json')
    doc['runs'][1]['batch_conflicts']['after']=1
    with pytest.raises(ValueError):verify_runs(doc)


def test_wasm_runtime_coverage():
    d=read(REPORT/'wasm.json')
    proof(d)
    d['cases']['extent']-=1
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
    examples=[r for f in ['sft_additions.jsonl','dpo_additions.jsonl'] for r in rows(ADD/f)]
    serialized=json.dumps(examples,ensure_ascii=False)
    old=panel('retry')
    assert len(old)==26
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
    assert len(d['repairs'])==26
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
    assert body.index('release5.py verify')<body.index('release5.py gate')<body.index('host5.py')<body.index('python3 -u sft.py')
    assert 'v4_apex_' not in body and DATA.name in body
    assert subprocess.run(['bash',f],capture_output=True).returncode==2

def test_verified_supplement_is_separate():
    from studies5 import samples,OUT
    inactive=read(OUT/'verification.json')
    assert not inactive['active']
    assert rows(OUT/'sft_additions.jsonl')==samples()
    assert not {t['id'] for t in samples()}&{t['id'] for t in rows(DATA/'sft_train.jsonl')}
    assert len(samples())==6
    assert inactive['screen']['highest']<.8 and inactive['screen']['corpus']['highest']<.8


def localizer():
    sys.path.insert(0,str(ROOT/'runtime/v4_round5'))
    from offline import localize
    return localize


def page(code,libs=None):
    imports=json.dumps(dict(imports=libs or dict(three='https://invalid.example/three.js',gsap='https://invalid.example/gsap.js')))
    return '```html\n<!doctype html><script type="importmap">'+imports+'</script>\n<script type="module">'+code+'</script>\n```'


@pytest.mark.parametrize('declaration',["import g from 'gsap';","import {gsap as g} from 'gsap';"])
def test_global_gsap_binding(declaration):
    localize=localizer()
    example=page("import * as T from 'three';\n"+declaration+"// import mock from 'gsap';\ng.to({});")
    output=localize(example)
    assert "import * as T from 'three';" in output and 'const g = globalThis.gsap;' in output
    assert "// import mock from 'gsap';" in output and 'https:' not in output
    assert output==localize(output)


@pytest.mark.parametrize('source',[page('import bad from "different"'),page('import {Power2} from "gsap"'),
                                    page('let =;'),page('import t from "gsap"',{'other':'https://example.org'}),
                                    page('const t=1',{'three':'./local.js'}),'plain text'])
def test_unrecognized_documents_are_unchanged(source):
    assert localizer()(source)==source
