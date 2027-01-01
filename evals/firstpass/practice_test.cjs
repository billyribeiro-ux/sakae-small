// Exercise the two authored lessons independently of held-out grading.
const {bundle,dep,base,headers}=require('./inspect_components.cjs')
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const digest=b=>require('node:crypto').createHash('sha256').update(b).digest('hex')
const out=path.resolve(process.argv[2])
const {chromium,webkit,firefox}=dep('playwright')
fs.mkdirSync(out,{recursive:true})
async function check(browser,name,js,kind,w,still,noGPU) {
  const context=await browser.newContext({viewport:{width:w,height:820},reducedMotion:still?'reduce':'no-preference',serviceWorkers:'block'})
  const page=await context.newPage()
  page.setDefaultTimeout(5000)
  const summary={kind,name,w,still,noGPU,errors:[],frames:{}}
  const snap=async label=>{
    const file=[kind,name,w,still?'reduced':'motion',noGPU?'fallback':'normal',label].join('-')+'.png'
    const b=await page.screenshot()
    fs.writeFileSync(path.join(out,file),b)
    summary.frames[label]={file,sha256:digest(b)}
  }
  await context.route('**/*',r=>{
    const url=r.request().url()
    if(url===base+'/')return r.fulfill({contentType:'text/html',headers,body:'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Study</title></head><body style="margin:0"><script src="/app.js"></script></body></html>'})
    if(url===base+'/app.js')return r.fulfill({contentType:'application/javascript',body:js})
    summary.errors.push('external request')
    return r.abort()
  })
  page.on('pageerror',e=>summary.errors.push(e.message))
  if(noGPU)await page.addInitScript(()=>{HTMLCanvasElement.prototype.getContext=()=>null})
  else if(kind==='Volute')await page.addInitScript(()=>{
    const proto=WebGL2RenderingContext.prototype,draw=proto.drawElements
    window.draws=0
    proto.drawElements=function(...args){window.draws++;return draw.apply(this,args)}
  })
  try{
    await page.goto(base+'/')
    await page.waitForTimeout(520)
    await snap('initial')
    assert(await page.getByRole('heading',{level:1}).isVisible())
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
    if(name==='chromium'){
      await page.evaluate(fs.readFileSync(path.resolve(__dirname,'../../toolchains/v4/web/node_modules/axe-core/axe.min.js'),'utf8'))
      summary.axe=await page.evaluate(async()=> (await axe.run(document,{runOnly:{type:'rule',values:['label','button-name','color-contrast','aria-valid-attr-value','link-name','image-alt']}})).violations.map(v=>v.id))
      assert.deepEqual(summary.axe,[])
    }
    if(kind==='Volute'){
      const radio=page.getByRole('radio',{name:'Lapis'})
      await radio.focus()
      await page.keyboard.press('ArrowRight')
      if(!still)await page.waitForTimeout(105)
      await page.keyboard.press('ArrowRight')
      await page.waitForTimeout(still?100:540)
      assert(await page.getByRole('radio',{name:'Moss'}).isChecked())
      await snap('glaze')
      if(noGPU){
        assert(await page.locator('svg').isVisible())
        assert.equal(await page.locator('input[type=range]').count(),0)
      }else{
        const slider=page.getByRole('slider')
        await slider.focus()
        await page.keyboard.press('Home')
        assert.equal(await slider.inputValue(),'0')
        await page.waitForTimeout(130)
        await snap('view')
        summary.draws=await page.evaluate(()=>window.draws)
        assert(summary.draws>=3)
        await page.waitForTimeout(230)
        assert.equal(await page.evaluate(()=>window.draws),summary.draws)
        if(!still){
          await page.keyboard.press('Tab')
          await radio.focus()
          await page.keyboard.press('ArrowLeft')
          await page.emulateMedia({reducedMotion:'reduce'})
          await page.waitForTimeout(180)
          const count=await page.evaluate(()=>window.draws)
          await page.waitForTimeout(350)
          assert.equal(await page.evaluate(()=>window.draws),count)
        }
      }
    }else{
      const positions=[]
      for(const [label,f] of [['start',0],['mid',.5],['end',1],['back',0]]){
        await page.evaluate(n=>scrollTo(0,n*(document.documentElement.scrollHeight-innerHeight)),f)
        await page.waitForTimeout(170)
        positions.push(await page.evaluate(()=>({
          top:document.querySelector('svg').getBoundingClientRect().top,
          trace:parseFloat(getComputedStyle(document.querySelector('.trace')).strokeDashoffset),
          distance:Math.hypot(Number(document.querySelector('svg circle:last-child')?.getAttribute('cx'))-250,Number(document.querySelector('svg circle:last-child')?.getAttribute('cy'))-205),
          count:document.querySelectorAll('svg circle').length
        })))
        if(f)await snap(label)
      }
      console.log(JSON.stringify(positions))
      assert(Math.abs(positions[0].top-positions[2].top)<1)
      if(still)assert(positions.every(p=>p.count===3))
      else assert(positions.every((p,i)=>Math.abs(p.trace-[1,.5,0,1][i])<.01&&p.count===5))
      if(!still)assert(positions[1].distance<1)
      summary.positions=positions
      await page.getByRole('link',{name:/Foundry/i}).focus()
      await page.keyboard.press('Enter')
      await page.waitForTimeout(220)
      assert(await page.evaluate(()=>document.activeElement.id==='stop-1' && document.querySelector('#stop-1 h2').getBoundingClientRect().top<innerHeight))
    }
    assert.deepEqual(summary.errors,[])
  }finally{await context.close()}
  console.log(kind,name,w,still,noGPU,'OK')
  return summary
}
async function main(){
  const records={}
  for(const name of ['Volute','NightRun']){
    const source=fs.readFileSync(path.join(__dirname,'practice',name+'.svelte'),'utf8')
    const record={source:digest(source),tests:[]}
    const js=await bundle(source,record)
    assert.deepEqual(record.warnings,[])
    for(const engine of name==='Volute'?[chromium]:[chromium,firefox,webkit]){
      const browser=await engine.launch({headless:true,args:engine===chromium?['--enable-unsafe-swiftshader','--use-angle=swiftshader']:[]})
      try{
        for(const scenario of [[360,false,false],[1280,false,false],[360,true,false]]){
          record.tests.push(await check(browser,engine.name(),js,name,...scenario))
        }
        if(name==='Volute')record.tests.push(await check(browser,'chromium',js,name,360,false,true))
      }finally{await browser.close()}
    }
    records[name]=record
  }
  fs.writeFileSync(path.join(out,'checks.json'),JSON.stringify(records,null,2)+'\n')
}
main().catch(e=>{console.error(e);process.exitCode=1})
