"""Regression tests for the held-out protocol and pre-delivery checks."""
import pytest
from experiment import *
from decision import accepted, measure
from protocol import LOCK, all_files
from fresh import encode,settings
import v4_reasoning
from candidate import ADD, exercises, previous_checks
sys.path[:0]=[str(HERE),str(ROOT/'runtime/v4_local')]
from contract import additional
from precheck import inspect
from feedback import file_block
import systems


def test_sealed_sources():
    lock=read(LOCK)
    assert lock['files']==all_files()
    tasks=rows(HERE/'briefs.jsonl')
    assert len(tasks)==len({t['prompt'] for t in tasks})==38
    assert digest(tasks)==lock['tasks']
    assert set(PILOT).isdisjoint(t['id'] for t in tasks)


def test_all_required():
    tasks=rows(HERE/'briefs.jsonl')
    results={t['id']:dict(passed=True) for t in tasks}
    assert accepted(tasks,results)
    results[tasks[-1]['id']]['passed']=False
    assert not accepted(tasks,results)
    assert measure(tasks[:32],results)['passed']==32
    assert measure(tasks[32:],results)['passed']==5
    results[tasks[-1]['id']]['passed']=1
    with pytest.raises(ValueError):accepted(tasks,results)
    results.pop(tasks[-1]['id'])
    with pytest.raises(ValueError):accepted(tasks,results)


def test_no_hints_or_keys():
    class Tokenizer:
        def apply_chat_template(self,msgs,**kw):
            assert msgs==[dict(role='user',content='hello')]
            assert kw==dict(tokenize=False,add_generation_prompt=True,enable_thinking=True)
            return 'hello<think>\n'
        def encode(self,s,**kw):return [1,2]
    request=dict(id='demo',track='svelte',prompt='hello')
    assert encode(Tokenizer(),request,'native')==[1,2]
    with pytest.raises(ValueError):encode(Tokenizer(),dict(request,solution='hint'),'native')
    assert settings('native')['reasoning_cap'] is None


def test_incomplete_reasoning_is_no_answer():
    assert not v4_reasoning.answer('incomplete')
    assert v4_reasoning.answer('internal</think>\ncode')=='\ncode'


def test_rustdoc_and_duplicate_fences():
    src='```rust\n//! ```ignore\n//! demo();\n//! ```\npub fn demo() {}\n```'
    assert file_block(src)[0]=='rust'
    assert file_block(src+'\n'+src) is None
    assert file_block(src[:-3]) is None
    assert file_block('preface\n'+src) is None


def test_offline_assets():
    assert not inspect('```html\n<svg xmlns="http://www.w3.org/2000/svg"></svg>\n```','html')
    assert inspect('```html\n<script type="importmap">{"imports":{"lib":"https://example.com/lib"}}</script>\n```','html')
    assert inspect('```svelte\n<script>import a from "//example.com/a"</script>\n```','svelte')
    assert inspect('```html\n<h1>Wrong file</h1>\n```','svelte')


@pytest.mark.parametrize('text',['{}','[]','{"verdict":"FAIL","replacement":null}',
    '{"verdict":"FAIL","verdict":"PASS","replacement":null}','{"verdict":"PASS","replacement":NaN}'])
def test_strict_review(text):
    assert inspect(text,'replacement')


def test_dpo_balance_and_contracts():
    cases=list(exercises())
    assert len(cases)==16
    assert sum(json.loads(r['chosen'])['verdict']=='PASS' for k,r,*_ in cases)==8
    for k,r,g,b,_ in cases:
        assert g!=b and r['chosen']!=r['rejected']
        assert not inspect(r['chosen'],'review')
        assert not inspect(r['rejected'],'review')  # Schema alone must never stand in for behavior.


def test_index_advice():
    assert additional('```ts\nconst i=Math.floor(x)\n```','ts','Reject fractional indices')
    assert not additional('```ts\nconst i=Math.floor(x)\n```','ts','Round down to a tile')


def test_candidate_is_separate():
    proof=read(ADD/'verification.json')
    assert not any(proof[k] for k in ('eligible_for_training','integrated','model_updated'))
    sft=rows(ADD/'sft_additions.jsonl')
    assert sft[:18]==previous_checks()[0]
    assert len(sft)==len({x['id'] for x in sft})==31
    assert rows(ADD/'dpo_additions.jsonl')==[r[1] for r in exercises()]
    assert not {t['prompt'] for t in rows(HERE/'briefs.jsonl')} & {r['messages'][0]['content'] for r in sft}


def test_unchanged_isolation():
    code=systems.worker()
    assert 'worker.require_isolation()' in code and "#![forbid(unsafe_code)]" in code
    assert 'native_test_and_wasm_export' in code
    for name in systems.BINDINGS.values():assert repr(name) in code
    for k in systems.UNITS:
        row,t,good,bad,test=systems.make(k)
        assert good!=bad and test not in row['messages'][0]['content']


def test_svelte_diagnostics():
    assert inspect('```svelte\n<script>let $ghost = 1</script><p>{$ghost}</p>\n```','svelte')
    assert not inspect('```svelte\n<script>let n=$state(0)</script><button onclick={()=>n++}>{n}</button>\n```','svelte')

