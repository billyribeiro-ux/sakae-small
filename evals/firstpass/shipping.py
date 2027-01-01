"""Candidate review and debugging material. Only authored, constant TypeScript runs here."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
from infer import ROOT,sha
from lessons import nearest,DEST
from visual import WEB
from seal import validate
from report import require
from grade_ship_auditor import validate_auditor_response
from sakae_bench_200_grader import grade_auditor_task

# type, name, contract, buggy module, exact search, replacement, failing scenario, regression
CASES=[
('audit','framing',
 'Frame a sphere of positive radius with a perspective camera. Input is the limiting full field of view in degrees between 0 and 180. Find the shortest distance from the camera to the centre such that the silhouette fits.',
 '''export function cameraDistance(radius: number, degrees: number) {
  const half = degrees * Math.PI / 360
  return radius / Math.tan(half)
}''',
 'return radius / Math.tan(half)','return radius / Math.sin(half)',
 'At 60 degrees a unit sphere needs distance 2. Using the radius of a flat disc at the centre plane clips the sphere at its tangent.',
 '''for (const r of [0.5, 1, 4]) {
  for (const a of [15, 60, 90, 140]) {
    const d = cameraDistance(r, a)
    if (!(d > r) || Math.abs(360 * Math.asin(r / d) / Math.PI - a) > 1e-8)
      throw Error("silhouette clipped or too small")
  }
}'''),
('audit','retry',
 'A job API specifies delays in integer seconds. A worker running on a monotonic millisecond clock should retry when the entire requested delay has elapsed, including equality. Values fit safely in integer milliseconds.',
 '''export const ready = (nowMs: number, failedAtMs: number, delaySec: number) =>
  nowMs - failedAtMs >= delaySec''',
 'nowMs - failedAtMs >= delaySec','nowMs - failedAtMs >= 1000 * delaySec',
 'A five-second cooldown permits a retry after only five milliseconds. The scheduler compares values with different time units.',
 '''if (ready(2005, 2000, 5) || ready(6999, 2000, 5) ||
    !ready(7000, 2000, 5) || !ready(2000, 2000, 0)) {
  throw Error("retry boundary")
}'''),
('repair','texture',
 'Calculate the number of mip levels for a 2D texture including the base and final 1x1. The two dimensions are positive integers. Non-square textures lose their smaller dimension first.',
 '''export function levels(width: number, height: number) {
  return 1 + Math.floor(Math.log2(Math.min(width, height)))
}''',
 'Math.min(width, height)','Math.max(width, height)',
 'The longest side determines the last level. A 1 by 8 strip still needs four levels.',
 '''for (const w of [1, 2, 5, 9, 32]) for (const h of [1, 3, 6, 8, 27]) {
  let steps = 1, x = w, y = h
  while (x !== 1 || y !== 1) {
    x = Math.max(1, Math.floor(x / 2))
    y = Math.max(1, Math.floor(y / 2))
    steps++
  }
  if (levels(w, h) !== steps) throw Error("incomplete mip chain")
}'''),
('repair','raf',
 'Coalesce redraw requests to one callback per frame. A redraw that invalidates the view again must be able to enqueue the next frame. The injected scheduler always defers its callback.',
 '''export function coalesce(defer: (fn: () => void) => void, draw: () => void) {
  let pending = false
  return () => {
    if (pending) return
    pending = true
    defer(() => {
      draw()
      pending = false
    })
  }
}''',
 '      draw()\n      pending = false','      pending = false\n      draw()',
 'Release the pending flag before invoking user code. Otherwise a redraw scheduled by draw itself disappears, and throwing from draw permanently disables updates.',
 '''const jobs: Array<() => void> = []
let frames = 0
const redraw = coalesce(fn => jobs.push(fn), () => {
  frames++
  if (frames === 1) redraw()
})
redraw()
redraw()
if (jobs.length !== 1) throw Error("coalescing failed")
jobs.shift()?.()
jobs.shift()?.()
if (frames !== 2 || jobs.length > 0) throw Error("missed redraw")'''),
('review','hue',
 'Interpolate a hue in degrees over progress t in [0,1]. Inputs are in [0,360). Take the shorter direction, choosing decreasing degrees on an exact tie. Normalize the output.',
 '''export function blend(a: number, b: number, t: number) {
  const travel = b - a
  return (a + travel * t + 360) % 360
}''',
 'const travel = b - a','const travel = (b - a + 540) % 360 - 180',
 'The signed displacement is in [−180, 180), so the tie takes the negative direction. Starting at 350 and ending at 10 passes through zero.',
 '''for (const [a, b, t, want] of [[350, 10, 0.5, 0], [10, 350, 0.25, 5],
    [80, 260, 0.5, 350], [12, 12, 1, 12], [20, 40, 0, 20]]) {
  if (blend(a, b, t) !== want) throw Error("wrong hue")
}'''),
('review','columns',
 'Fit uniform tiles into a nonnegative integer inner width in pixels. Minimum width is 144 pixels and the 12 pixel gutter only occurs between tiles. Support fewer than one tile. All inputs are at most 10000.',
 '''export const columns = (width: number) => Math.floor(width / 156)''',
 'Math.floor(width / 156)','Math.floor((width + 12) / 156)',
 'N tiles need 156N minus 12 pixels. Adding the omitted trailing gutter before division gives the greatest feasible count. A width of 300 fits exactly two tiles.',
 '''for (let w = 0; w <= 10000; w++) {
  const n = columns(w)
  if (!Number.isInteger(n) || n < 0 || n * 156 - 12 > w || (n + 1) * 156 - 12 <= w)
    throw Error("wrong capacity")
}''')
]


def test(ts,probe,good):
    with tempfile.TemporaryDirectory() as d:
        fp=Path(d)/'test.mts'
        fp.write_text(ts+'\n\n'+probe+'\n')
        p=subprocess.run([WEB/'node_modules/.bin/tsc','--strict','--noEmit','--skipLibCheck',
                          '--module','ESNext','--target','ES2022',fp],cwd=d,text=True,capture_output=True,timeout=30)
        require(not p.returncode,p.stdout[:560]+p.stderr[:240])
        q=subprocess.run(['node',str(fp)],cwd=d,text=True,capture_output=True,timeout=8)
        if good:
            require(q.returncode==0,q.stderr[:400])
        else:
            require(q.returncode!=0 and 'Error: ' in q.stderr and 'SyntaxError' not in q.stderr,q.stderr[:300])
        return dict(input=sha(fp.read_bytes()),typecheck=p.returncode,execution=q.returncode)


def make(case):
    kind,key,contract,wrong,old,new,explanation,probe=case
    require(wrong.count(old)==1,key)
    fixed=wrong.replace(old,new)
    file='src/lib/'+key+'.ts'
    evidence=dict(broken=test(wrong,probe,False),correct=test(fixed,probe,True))
    shown=fixed if kind=='review' else wrong
    brief=contract+f'\n\n`{file}`\n```typescript\n'+shown+'\n```'
    system=[]
    if kind=='audit':
        system=[dict(role='system',content='You are Sakae Ship Auditor. Review shipping blockers against the stated contract. Return only JSON with verdict, escalation_reason, findings, patches and regression_test_patch.')]
        brief='Audit this change. '+brief
        item=dict(file=file,line=1+wrong[:wrong.index(old)].count('\n'),severity='blocker',
                  title='Sphere clipped at the limb' if key=='framing' else 'Retry starts before the cooldown expires',
                  evidence=old,impact=explanation)
        response=dict(verdict='FAIL',escalation_reason=None,findings=[item],
                      patches=[dict(file=file,search=old,replace=new)],regression_test_patch=probe)
        require(not validate_auditor_response(response),'auditor schema')
        answer=json.dumps(response,separators=(',',':'),ensure_ascii=False)
        g=grade_auditor_task(answer,dict(prompt=brief,expected_verdict='FAIL'))
        require(g['passed'],'verbatim patch')
        evidence['audit']=g
    elif kind=='repair':
        brief='Fix the bug and include a regression test in the same TypeScript file. '+brief
        answer=f'{explanation}\n\n```typescript\n{fixed}\n\n{probe}\n```'
    else:
        brief='Decide whether this can ship. Explain why and supply a standalone test to append to the module. Do not rewrite correct code. '+brief
        answer=f'Ship as written. {explanation}\n\n```typescript\n{probe}\n```'
    return dict(id='practice_ship_'+key,mode='instruct',topic=key,pillar='ship_auditor' if kind=='audit' else 'ts_sk35',
                messages=system+[dict(role='user',content=brief),dict(role='assistant',content=answer)]),evidence


def run(model):
    from sft import encode_row
    from transformers import AutoProcessor
    validate()
    proc=AutoProcessor.from_pretrained(str(model),local_files_only=True)
    tok=proc.tokenizer
    prefix=tok.encode('<|im_start|>assistant\n',add_special_tokens=False)
    end=tok.convert_tokens_to_ids('<|im_end|>')
    checks={}
    rows=[]
    for case in CASES:
        row,proof=make(case)
        enc=encode_row(row,proc,prefix,end,24576,None)
        labels=[t for t in enc['labels'][0].tolist() if t!=-100]
        require(labels[-1]==end and row['messages'][-1]['content'] in tok.decode(labels),'missing signal')
        proof['supervised_tokens']=len(labels)
        rows.append(row)
        checks[row['id']]=proof
        print(row['id'],'verified',flush=True)
    prior=[r for name in ('practice','visual') for r in map(json.loads,(DEST/(name+'.jsonl')).read_bytes().splitlines())]
    payload=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows).encode()
    result=dict(sha256=sha(payload),eligible_for_training=False,model_updated=False,integrated=False,checks=checks,
                max_jaccard=nearest(rows+prior),builder=sha(Path(__file__).read_bytes()))
    (DEST/'shipping.jsonl').write_bytes(payload)
    (DEST/'shipping-verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['max_jaccard'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model',type=Path)
    run(parser.parse_args().model)
