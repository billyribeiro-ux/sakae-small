"""Isolate patch behavior from packaging. No effect on either first-pass decision."""
from pathlib import Path
import json
import sys
from probe import reviews, visual, require, digest, ROOT

base=Path(sys.argv[1])/'stack'
answers={r['id']:r for r in map(json.loads,(base/'fresh.jsonl').read_bytes().splitlines())}
answer=answers['dwell']
obj=json.loads(answer['text'])
path,_,src,_,test=reviews['dwell']
patch,=obj['patches']
require(path==patch['file'] and src.count(patch['search'])==1,'patch location')
new=src.replace(patch['search'],patch['replace'])
regression=obj['regression_test_patch']
prefix="import { active } from './src/lib/stay';"
require(regression.startswith(prefix),'unexpected import')
# Run the unchanged assertions in the same module as the code under test.
# The runner supplies the three test globals and checks every assertion.
runner="""
export function runAssertions(){
  let checks=0,errors=0;
  function describe(label:string,fn:()=>void){fn()}
  const it=describe;
  function expect(value:boolean){
    return {toBe(expected:boolean){checks++;if(value!==expected)errors++}}
  }
""" + regression[len(prefix):] + """
  return checks===6 && errors===0
}
"""
task=dict(id='dwell',track='ts_repair')
def run(source,check):
    return visual.browser(task,source,dict(test=check),base/'patch')
tests=dict(contract_before=run(src,test),contract_after=run(new,test),
           regression_before=run(src+runner,'return m.runAssertions()'),
           regression_after=run(new+runner,'return m.runAssertions()'))
for key,trial in tests.items():
    require(trial['passed'] is key.endswith('after') and trial.get('runs'),key+' '+trial['reason'])
doc=dict(submission=digest(answer),scope='Unscored. Six assertions exercised with test globals supplied and the local module import inlined.',tests=tests)
(ROOT/'reports/blind/patch-diagnostic.json').write_text(json.dumps(doc,indent=2)+'\n')
print({k:t['passed'] for k,t in tests.items()})
