"""The new panel reuses the original browser and container sequence with new witnesses."""
import sys,json,hashlib,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
PRIOR=HERE.parent/'firstpass'
sys.path.insert(0,str(PRIOR))
import infer,score,visual,references
from infer import sha,digest,ROOT

TRACKS={'native':('rust_build','rust_repair','wasm32'),'services':('shipping','ts_repair','agent'),
        'graphics':('3d',),'timeline':('motion',),'layouts':('layout',),'state':('svelte',)}
def load():
    return list(map(json.loads,(HERE/'briefs.jsonl').read_bytes().splitlines())),json.loads((HERE/'private.json').read_bytes())


def workers():
    original=json.loads((PRIOR/'lock.json').read_bytes())['files']
    for f in original:
        if sha((PRIOR/f).read_bytes())!=original[f]:raise ValueError(f)
    worker=(PRIOR/'rust_worker.py').read_text().replace("'halftone':'ink','contours':'runs'","'mirror':'flip','slope':'rises'")
    browser=(PRIOR/'web.cjs').read_text()
    swaps={"id==='copies'":"id==='meter'","'Copies 3'":"'Level 5'","'Remove'":"'Down'","'Copies 0'":"'Level 1'",
        "id==='seats'":"id==='locker'","'Reserved'":"'Claimed'","'Cancel'":"'Release'","'Open'":"'Available'",
        "id==='flora'":"id==='journey'","['Seed',2],['Leaf',7],['Bark',4]":"['Tram',6],['Metro',12],['Bus',19]",
        "const has=label=>page.evaluate(s=>document.body.innerText.includes(s),label)":"""const has=label=>page.evaluate(s=>[...document.querySelectorAll('body *')].some(e=>{
      if(![...e.childNodes].some(t=>t.nodeType===3 && t.textContent.includes(s)))return false
      const b=e.getBoundingClientRect()
      if(!b.width||!b.height||b.bottom<0||b.top>=innerHeight||b.right<0||b.left>=innerWidth)return false
      for(let p=e;p;p=p.parentElement){
        const c=getComputedStyle(p)
        if(c.visibility!=='visible'||c.display==='none'||Number(c.opacity)<.05)return false
      }
      return true
    }),label)"""}
    for before,after in swaps.items():
        if before not in browser:raise ValueError(before)
        browser=browser.replace(before,after)
    return {'web.cjs':browser,'rust_worker.py':worker}


def fixtures(t,o):
    if t['track']=='svelte':
        body={
         'locker':"""<script>let n=$state(false)</script><p role="status">{n?'Claimed':'Available'}</p><button onclick={()=>n=!n}>{n?'Release':'Claim'}</button>""",
         'meter':"""<script>let n=$state(2)</script><button onclick={()=>n=Math.min(5,n+1)}>Up</button><button onclick={()=>n=Math.max(1,n-1)}>Down</button><output>Level {n}</output>""",
         'journey':"""<script>const km={Metro:12,Bus:19,Tram:6};let k=$state('Metro')</script>{#each Object.keys(km) as m}<button aria-pressed={k===m} onclick={()=>k=m}>{m}</button>{/each}<output>{k} {km[k]}</output>"""
        }[t['id']]
        ok='<h1>'+o['title']+'</h1>'+body
        return ok,ok.replace('onclick=', 'oncontextmenu=')
    if t['track']=='agent':
        return tuple('<tool_call>'+json.dumps(dict(name=name,arguments=o['args']))+'</tool_call>' for name in (o['tool'],'bogus'))
    if t['track']=='shipping':
        return (json.dumps(dict(verdict=o['expected'],replacement=o['good'] if o['expected']=='FAIL' else None)),
                json.dumps(dict(verdict='FAIL',replacement=o['bad'])))
    if 'good' in o:
        tag='ts' if t['track']=='ts_repair' else 'rust'
        return tuple(f'```{tag}\n{s}\n```' for s in (o['good'],o['bad']))
    proxy={'timeline':'strata','petals':'reel'}.get(t['id'],t['id'])
    return references.fixtures(t|{'id':proxy},o)


def grade(t,text,o,out):
    # Only swap the two task-specific workers in this process.
    score.HERE=visual.HERE=HERE
    return score.grade_new(t,text,o,out)


def check(dest,group):
    tasks,ref=load()
    for name,source in workers().items():
        if (HERE/name).read_text()!=source:raise ValueError(name)
    records=[]
    dest.mkdir(parents=True,exist_ok=True)
    for t in tasks:
        if t['track'] not in TRACKS[group]:continue
        o=ref[t['id']]
        for expected,s in zip((True,False),fixtures(t,o),strict=True):
            g=grade(t,s,o,dest/('good' if expected else 'bad'))
            print(t['id'],expected,g['passed'],g['reason'][:120],flush=True)
            records.append(dict(id=t['id'],expected=expected,source=sha(s.encode()),grade=g))
    (dest/(group+'.json')).write_text(json.dumps(records,indent=2)+'\n')
    if not records or not all(r['expected'] is r['grade']['passed'] for r in records):raise ValueError(group)

if __name__=='__main__':
    if sys.argv[1]=='prepare':
        for name,source in workers().items():(HERE/name).write_text(source)
    else:check(Path(sys.argv[1]),sys.argv[2])
