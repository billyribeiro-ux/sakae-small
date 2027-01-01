"""Separate post-score diagnostic. Measure actual text opacity and pinned imports.
No external requests. This script never overwrites source, first-pass frames or grades.
"""
import json
import re
from pathlib import Path
import sys
import subprocess
from infer import HERE,sha,digest,inputs
from report import load_rows, require,VISUAL
from visual import delta,WEB
from seal import validate
from score import bench


def probe(folder):
    validate()
    script=(HERE/'web.cjs').read_text()
    # Reuse the locked interaction sequence. The route serves one local Three addon.
    before="const assets={"
    require(script.count(before)==1,'unexpected assets')
    script=script.replace(before,before+"\n  '/orbit.js':'three/examples/jsm/controls/OrbitControls.js',")
    old='const has=label=>page.evaluate(s=>document.body.innerText.includes(s),label)'
    require(script.count(old)==1,'expected status check')
    script=script.replace(old,"""const has=label=>page.evaluate(s=>Array.from(document.querySelectorAll('body *')).some(e=>{
      if(!Array.from(e.childNodes).some(n=>n.nodeType===3 && n.textContent.includes(s)))return false
      const b=e.getBoundingClientRect()
      if(b.width===0||b.height===0||b.left>=innerWidth||b.top>=innerHeight||b.bottom<=0||b.right<=0)return false
      for(let p=e;p;p=p.parentElement){
        const c=getComputedStyle(p)
        if(c.visibility!=='visible'||c.display==='none'||Number(c.opacity)<.05)return false
      }
      return true
    }),label)""")
    data=load_rows(folder/'fresh.jsonl')
    refs=json.loads((HERE/'oracles.json').read_bytes())
    tasks={t['id']:t for t in inputs('fresh')}
    out=folder/'probes'
    out.mkdir(exist_ok=True)
    target=out/'records.jsonl'
    done={r['id']:r for r in load_rows(target)} if target.exists() else {}
    for r in data:
        task=tasks[r['id']]
        key=task['id']
        if key in done:
            require(done[key]['submission']==digest(r),'changed submission')
            continue
        if task['track'] not in VISUAL:
            continue
        code=bench.extract_code_block(r['text'],('html','svelte'))
        if not code:
            continue
        remapped=code
        if task['track']=='3d':
            remapped=re.sub(r'<script type="importmap">.*?</script>','',remapped,flags=re.S)
            remapped=remapped.replace("'three/addons/controls/OrbitControls.js'","'/orbit.js'")
            remapped=remapped.replace("import gsap from 'https://unpkg.com/gsap@3.12.5/index.js';","const gsap=window.gsap;")
        if task['track'] in ('motion','layout'):
            remapped=remapped.replace("import gsap from 'https://cdn.skypack.dev/gsap@3.12.2';","const gsap=window.gsap;")
            remapped=re.sub(r'<script type="importmap">.*?</script>','',remapped,flags=re.S)
            remapped=remapped.replace("'https://esm.sh/three@0.160.0'","'three'")
            remapped=remapped.replace("import gsap from 'gsap';","const gsap=window.gsap;")
            remapped=re.sub(r'<script\s+src="https://[^"]+/gsap(?:\.min)?\.js"\s*></script>','',remapped)
        job=dict(id=key,folder=str(out.resolve()),source=remapped,track=task['track'],oracle=refs[key])
        p=subprocess.run(['node','-e',script],cwd=HERE,input=json.dumps(job),text=True,capture_output=True,timeout=170)
        require(p.returncode==0,p.stderr[-480:])
        doc=json.loads(p.stdout)
        for row in doc.get('runs',[]):
            f=row['frames']
            if 'initial' in f:
                row['relative_to_initial']={name:delta(out,f['initial'],value) for name,value in f.items() if name!='initial'}
        info=dict(id=key,submission=digest(r),source=sha(code.encode()),diagnostic=sha(remapped.encode()),
                  imports_changed=remapped!=code,scored=False,observed=doc)
        with target.open('a') as w:
            print(json.dumps(info),file=w)
        sample=doc.get('runs',[None])[:1]
        print(key,doc.get('compile','')[:95],str([(z.get('gl'),z['issues'],z['errors'],z.get('relative_to_initial')) for z in sample if z])[:330],flush=True)


if __name__=='__main__':
    probe(Path(sys.argv[1]))
