"""Additional resize and input checks on the repaired files and independent examples."""
from decode import HERE,ROOT,require,sha,sys,Path,json
import subprocess
from stage import ART,SOURCE


def documents():
    for p in sorted((ROOT/'reports/round3/repairs').iterdir()):
        if p.suffix in ('.svelte','.html'):yield p
    for p in sorted((ROOT/'reports/round3/regressions').iterdir()):
        if p.suffix in ('.svelte','.html'):yield p
    for k,info in ART.items():
        yield SOURCE/(k+'.'+info[5])


def sweep(base):
    # Reuse the locked offline browser loader, not a different development server.
    web=(HERE/'web.cjs').read_text()
    prefix=web[:web.index("  try{\n    await page.addInitScript(instrument)")]
    prefix=prefix.replace('viewport:{width,height:820}','viewport:{width,height:740}')
    worker=prefix+"""
  try{
    await page.goto(pageOrigin+'/',{waitUntil:'load',timeout:10000})
    const metrics=[]
    for(const [w,h] of [[320,640],[844,390],[768,1024],[1440,900],[375,812]]){
      await page.setViewportSize({width:w,height:h})
      await wait(150)
      const size=await page.evaluate(()=>{
        const rect=e=>e.getBoundingClientRect()
        const nodes=Array.from(document.querySelectorAll('h1,button,canvas,svg')).filter(e=>rect(e).width>0)
        const controls=nodes.filter(e=>e.tagName==='BUTTON')
        const overflow=document.documentElement.scrollWidth-innerWidth
        const hit=Math.min(...controls.map(e=>Math.min(rect(e).height,rect(e).width)))
        const art=nodes.filter(e=>e.matches('canvas,svg')).map(e=>[rect(e).width,rect(e).height])
        return {overflow,hit,art,controls:controls.length}
      })
      metrics.push({w,h,...size})
      assert(size.overflow<=1,'overflow '+w)
      assert(size.hit>=24&&size.controls>0,'target '+w)
      assert(size.art.every(([x,y])=>x>0&&y>0),'zero size artwork '+w)
    }
    const trigger=page.getByRole('button').first()
    await trigger.focus()
    await page.keyboard.press('Enter')
    await wait(70)
    await page.emulateMedia({reducedMotion:'reduce'})
    await wait(250)
    await overflow()
    await page.emulateMedia({reducedMotion:'no-preference'})
    await page.setViewportSize({width:1024,height:768})
    await wait(160)
    await page.keyboard.press('Escape')
    await wait(120)
    await overflow()
    return {id,metrics,issues,errors,network,warnings:doc.warnings}
  }finally{await context.close()}
}
async function sweep(){
  const browser=await pw.chromium.launch({headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']})
  const results=[]
  try{
    for(const job of JSON.parse(fs.readFileSync(0,'utf8'))){
      const doc=await makeDocument(job)
      results.push(await check(job,doc,browser,'chromium',320,false))
    }
    process.stdout.write(JSON.stringify(results))
  }finally{await browser.close()}
}
sweep().catch(e=>{console.error(e);process.exitCode=1})
"""
    files=list(documents())
    jobs=[dict(id=p.stem,source=p.read_text(),track='layout',oracle=dict(component=p.suffix=='.svelte')) for p in files]
    result=subprocess.run(['node','-e',worker],cwd=HERE,check=True,text=True,input=json.dumps(jobs),
                          stdout=subprocess.PIPE,timeout=180)
    doc=json.loads(result.stdout)
    require(len(doc)==len(files)==38,'file count')
    for p,entry in zip(files,doc,strict=True):
        require(p.stem==entry['id'],'order')
        entry['source']=sha(p.read_bytes())
    (base/'responsive.json').write_text(json.dumps(doc,indent=2)+'\n')
    bad={r['id']:[r[k] for k in ('warnings','errors','network','issues') if r[k]] for r in doc}
    print(len(doc),sum(len(r['metrics']) for r in doc),{k:v for k,v in bad.items() if v})
    require(not any(bad.values()),'resize or interaction failures')


if __name__=='__main__':sweep(Path(sys.argv[1]))

