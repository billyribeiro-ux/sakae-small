const { chromium }=require('playwright')
const fs=require('node:fs')
const path=require('node:path')
const assert=require('node:assert/strict')
const spec=require('./spec.json')
const captures=process.argv[2]
const origin='https://studio.invalid'
const dist=path.resolve('dist')
async function trial(browser,name,fault,width,reduced){
  const id=name+(fault?'_'+fault:'')
  const page=await browser.newPage({offline:true,viewport:{width,height:800},reducedMotion:reduced?'reduce':'no-preference'})
  const errors=[],failed=[]
  const check=(ok,key)=>{if(!ok)failed.push(key)}
  await page.route('**/*',route=>{
    const url=new URL(route.request().url())
    const file=path.resolve('dist','.'+(url.pathname==='/'?'/index.html':url.pathname))
    if(url.origin!==origin||!file.startsWith(dist+'/')||!fs.existsSync(file))return route.abort()
    return route.fulfill({path:file})
  })
  page.on('pageerror',e=>errors.push(e.message))
  page.on('console',m=>{ if(m.type()==='error'||(m.type()==='warning'&&!m.text().includes('GPU stall due to ReadPixels')))errors.push(m.text()) })
  page.setDefaultTimeout(4500)
  const read=()=>page.evaluate(()=>window.probe)
  const step=async(ms)=>page.waitForTimeout(ms)
  const click=async(label)=>page.getByRole('button',{name:label}).click()
  const snap=async()=>{
    if(!fault&&!reduced)await page.screenshot({path:path.join(captures,'workshop-'+name+'-'+width+'.png')})
  }
  const change=async(mode)=>page.emulateMedia({reducedMotion:mode?'reduce':'no-preference'})
  try{
    await page.goto(origin+'/?case='+id)
    await page.waitForFunction(()=>window.ready)
    if(name==='Beacon'&&reduced)check(await page.locator('h1').evaluate(el=>Number(getComputedStyle(el).opacity)===1),'preference')
    if(name==='Mineral'||(!reduced&&['Reef','Orbit'].includes(name)))await page.waitForFunction(()=>window.probe.varied)
    await step(name==='Beacon'&&!reduced?1000:140)
    check(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'overflow')
    await snap()
    if(name==='Reef'||name==='Orbit'){
      if(reduced){
        if(name==='Orbit'){
          const still=await page.evaluate(()=>document.images[0].checkVisibility()&&document.images[0].naturalWidth>0&&!window.probe.draws)
          check(still,'poster')
        }else check(await page.locator('svg circle').count()===432&&(await read()).draws===0,'static')
      }else{
        if(name==='Reef')check((await read()).instances===432,'instance_count')
        await click('Pause')
        await step(140)
        const before=(await read()).draws
        await step(170)
        check(before===(await read()).draws,'clock_pause')
        if(name==='Reef'){
          await click('Turn 45°')
          check((await read()).draws>before,'rotate')
        }
        await click(name==='Reef'?'Play':'Resume')
        await page.waitForFunction(n=>window.probe.draws>n,before)
        if(!fault){
          await page.setViewportSize({width:width>500?375:900,height:720})
          await change(true)
          await page.waitForFunction(()=>document.querySelector('img')?.checkVisibility()||document.querySelectorAll('circle').length===432)
          await step(170)
          const frozen=(await read()).draws
          await step(105)
          check((await read()).draws===frozen,'dynamic_motion')
          await change(false)
          await page.waitForFunction(n=>window.probe.draws>n,frozen)
          if(name==='Orbit'){
            const count=(await read()).draws
            await page.evaluate(()=>{
              const ext=document.querySelector('canvas').getContext('webgl2').getExtension('WEBGL_lose_context')
              ext.loseContext()
              setTimeout(()=>ext.restoreContext(),200)
            })
            await step(400)
            await page.waitForFunction(n=>window.probe.draws>n+1,count)
          }
        }
      }
    }else if(name==='Mineral'){
      const canvas=page.locator('canvas')
      const first=await canvas.screenshot()
      await click('Cobalt glaze')
      await step(150)
      check(!(await canvas.screenshot()).equals(first),'glaze')
    }else if(name==='Passage'){
      await page.getByRole('tab').first().focus()
      const selected=()=>page.evaluate(()=>document.activeElement.getAttribute('aria-selected')==='true'&&document.activeElement.textContent)
      await page.keyboard.press('End')
      await step(470)
      check((await selected())==='Nocturne','last_tab')
      await page.keyboard.press('Home')
      await step(470)
      await page.keyboard.press('ArrowLeft')
      await step(470)
      check((await selected())==='Nocturne','previous')
      check(reduced?(await read()).transitions===0:(await read()).transitions>0,'transitions')
      if(!fault){
        await page.evaluate(()=>{const b=document.querySelectorAll('button');b[0].click();b[2].click();b[1].click()})
        await step(600)
        check((await selected())==='Hillside','interruption')
        await page.evaluate(()=>{document.startViewTransition=undefined})
        await page.keyboard.press('Home')
        check((await selected())==='Harbour','fallback')
      }
    }else if(name==='Contact'){
      await click('Grid view')
      await step(710)
      check(await page.locator('.set').evaluate(e=>getComputedStyle(e).gridTemplateColumns.split(' ').length===1),'layout')
      check((await read()).flip===(reduced?0:1),'capture')
      if(!fault)await page.evaluate(()=>{const b=document.querySelector('button');b.click();b.click();b.click()})
    }else if(name==='Ribbon'){
      if(reduced){
        check((await read()).clock.length===0,'reduced_clock')
        check(await page.locator('article').last().evaluate(el=>el.getBoundingClientRect().top>innerHeight),'reading_order')
      }else{
        await page.waitForFunction(()=>window.probe.clock.length>=4)
        check((await read()).clock.slice(1).every(([time,t])=>Math.abs(time-t*1000)<.001),'milliseconds')
        for(const w of [width,width===390?860:360]){
          await page.setViewportSize({width:w,height:800})
          await step(180)
          await page.evaluate(()=>scrollTo(0,document.documentElement.scrollHeight))
          await step(420)
          check(await page.locator('article').last().evaluate(el=>Math.abs(el.getBoundingClientRect().left)<2),'destination')
        }
        await change(true)
        await step(120)
        const mark=(await read()).clock.length
        await step(120)
        check(mark===(await read()).clock.length&&(await read()).destroyed===1,'release_clock')
      }
    }else if(name==='Beacon'&&!reduced){
      await click('Replay introduction')
      check(await page.locator('output').textContent()==='1','replay')
    }
    await page.evaluate(()=>window.stop())
    const proof=await read()
    check(await page.locator('#work > *').count()===0,'unmount')
    check(proof.triggers===0&&proof.active===0,'animation_teardown')
    if(name==='Reef'&&!reduced){
      const n=fault?1:2
      check(proof.disposals.mesh===n,'instance_release')
      check(proof.disposals.shape===n&&proof.disposals.surface===n,'asset_release')
    }
    if(name==='Mineral'){
      check(proof.disposals.knot===1,'knot_release')
      check(proof.disposals.pigment===1&&proof.disposals.renderer===1,'renderer_release')
    }
    if(errors.length)throw Error(errors.slice(0,3).join('\n'))
    assert.deepEqual([...new Set(failed)],fault?[fault]:[],id+' '+JSON.stringify(failed))
    return {name,fault,width,reduced,failed:[...new Set(failed)],draws:proof.draws,instances:proof.instances,disposals:proof.disposals}
  }catch(e){
    console.error(id,width,reduced,errors.slice(0,2),failed,e.message)
    throw e
  }finally{await page.close()}
}
async function main(){
  const browser=await chromium.launch({chromiumSandbox:true})
  const records=[]
  let misses=0
  try{
    for(const [name,tests] of Object.entries(spec)){
      for(const [fault,w,red] of [[null,390,false],[null,1280,false],[null,390,true],[null,1280,true],...tests.map(k=>[k,810,['preference','poster'].includes(k)])]){
        try{records.push(await trial(browser,name,fault,w,red))}catch{misses++}
      }
      console.log(name,records.length,misses)
    }
    if(misses)throw Error(misses+' UI failures')
    fs.writeFileSync('out.json',JSON.stringify({chromium:browser.version(),records}))
  } finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
