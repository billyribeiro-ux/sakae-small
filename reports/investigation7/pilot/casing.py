"""Counterfactual only. Same saved code and same behavior checks with the accessible name as written."""
from grade import *
base=HERE/'before'
diag=HERE/'casing'
row=next(r for r in read(HERE/'briefs.json') if r[0]=='florist')
task,o=item(row)
a=read(base/'florist.answer.json')
require(a['hash']==sha(a['text'].encode())==read(HERE/'result.json')['results']['before']['florist']['output'],'source')
x='Pickup Details'
require(x.lower()==o['button'].lower() and x!=o['button'] and x in a['text'],'one change')
o['button']=x
if not diag.exists():
    diag.mkdir()
    put(diag/'florist.json',dict(hash=a['hash'],label=x,grade=judge(task,a['text'],o,diag,True)))
g=read(diag/'florist.json')['grade']
print(g['passed'],g['reason'],sum(checks.verify_frames(r['frames'],diag/'frames') for r in g['runs']))
