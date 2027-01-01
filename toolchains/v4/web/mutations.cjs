const { chromium }=require('playwright')
const {pathToFileURL}=require('node:url')
const assert=require('node:assert/strict')
const url=pathToFileURL(process.argv[2]).href
const ids=JSON.parse(process.argv[3])

async function test(page,id) {
  const evaluate=fn=>page.evaluate(fn)
  const click=sel=>page.locator(sel).click()
  const settle=()=>evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))))
  if(id==='Optic_4'){
    await page.waitForFunction(()=>window.release)
    await settle()
    await evaluate(()=>window.removeView())
    await evaluate(()=>window.release())
    await settle()
    const attempts=await evaluate(()=>stats.attempts)
    return {ok:attempts===0,attempts}
  }
  if(id.startsWith('Optic')) {
    await page.locator('canvas.ready').waitFor()
    await settle()
    if(id==='Optic_0'||id==='Optic_1'){
      const samples=[]
      for(const p of [0,.25,.5,.75,1,.5,0]){
        await page.evaluate(x=>scrollTo(0,(document.querySelector('.optic').offsetHeight-innerHeight)*x),p)
        await settle()
        await settle()
        samples.push(await evaluate(()=>{const d=document.querySelector('canvas').dataset;return [+d.lens,+d.fit]}))
      }
      const depth=samples.map(s=>s[0])
      const max=Math.max(...samples.map(s=>s[1]))
      if(id==='Optic_1')return {ok:max<.93,max}
      // A 1445 px scroll range rounds the midpoint to the nearest physical pixel.
      return {ok:depth[0]===1.62&&Math.abs(depth[2]-2.86)<.002&&depth[4]===4.1&&depth[5]===depth[2]&&depth[6]===depth[0],depth}
    }
    if(id==='Optic_2'){
      const before=await evaluate(()=>triggers())
      assert.equal(before,1)
      await evaluate(()=>window.removeView())
      await settle()
      const after=await evaluate(()=>triggers())
      return {ok:after===0,before,after}
    }
    if(id==='Optic_3'){
      const client=await page.context().newCDPSession(page)
      const box=await page.locator('canvas').boundingBox()
      const x=Math.round(box.x+box.width/2),y=Math.round(box.y+box.height*.65)
      const touch=(type,px,py)=>client.send('Input.dispatchTouchEvent',{type,touchPoints:type==='touchEnd'?[]:[{x:px,y:py}]})
      const readYaw=()=>evaluate(()=>+document.querySelector('canvas').dataset.yaw)
      const initial=await readYaw()
      await touch('touchStart',x,y)
      for(let dx=10;dx<=60;dx+=10)await touch('touchMove',x+dx,y)
      await touch('touchEnd')
      await settle()
      const yaw=await readYaw()
      assert(Math.abs(yaw-initial)>.1)
      await touch('touchStart',x,y)
      for(let dy=10;dy<=100;dy+=10)await touch('touchMove',x,y-dy)
      await touch('touchEnd')
      await settle()
      const vertical=await evaluate(()=>scrollY)
      return {ok:vertical>20,vertical,yaw}
    }
    if(id==='Optic_5'){
      const ratio=await evaluate(()=>{const el=document.querySelector('canvas');return el.width/el.clientWidth})
      return {ok:ratio<=1.755,ratio}
    }
    if(id==='Optic_6'){
      const requests=await evaluate(async()=>{
        const button=document.querySelector('[aria-label="Rotate right"]')
        stats.frames=0
        for(let i=0;i<5;i++){button.click();await Promise.resolve()}
        return stats.frames
      })
      assert(requests>=1)
      return {ok:requests===1,requests}
    }
  }
  if(id==='Pulse_0'||id==='Pulse_1'){
    const readings=await evaluate(async()=>{
      const path=document.querySelector('path[vector-effect]'),marker=document.querySelector('.chart i')
      document.querySelectorAll('nav button')[1].click()
      const points=[]
      for(let i=0;i<6;i++){
        await new Promise(requestAnimationFrame)
        const y=+path.getAttribute('d').split('L')[18].split(' ')[1]
        points.push([y,Math.abs(260-y-parseFloat(marker.style.bottom)*2.6)])
      }
      return points
    })
    const frames=new Set(readings.map(r=>r[0])).size
    const error=Math.max(...readings.map(r=>r[1]))
    assert(Number.isFinite(error))
    return {ok:id==='Pulse_0'?frames===1:frames>1&&error<.01,frames,error}
  }
  if(id==='Pulse_2'){
    const sums=[]
    for(const button of await page.locator('nav button').all()){
      await button.click()
      sums.push(Number((await page.locator('.stats b').first().innerText()).replace(',','')))
    }
    const expected=await page.evaluate(async()=>{
      const values=[]
      const input=document.querySelector('input')
      for(const button of document.querySelectorAll('nav button')){
        button.click()
        let total=0
        for(let i=0;i<24;i++){input.value=i;input.dispatchEvent(new Event('input',{bubbles:true}));await Promise.resolve();total+=parseInt(input.getAttribute('aria-valuetext'))}
        values.push(total)
      }
      return values
    })
    return {ok:sums.every((x,i)=>x===expected[i]),sums,expected}
  }
  if(id==='Pulse_3'){
    await page.locator('nav button').last().click()
    await page.locator('input').press('End')
    const output=await page.locator('output').innerText()
    return {ok:output.includes('960 requests'),output}
  }
  if(id==='Dispatch_0'){
    await click('.save')
    await page.locator('.routes button').nth(1).click()
    const other=await page.locator('.save').getAttribute('aria-pressed')
    return {ok:other==='false',other}
  }
  if(id==='Dispatch_1'){
    await page.locator('.routes button').nth(1).click()
    await settle()
    const animations=await page.locator('.rail').evaluate(el=>el.getAnimations().length)
    return {ok:animations===0,animations}
  }
  if(id==='Dispatch_2'){
    const width=await evaluate(()=>Math.max(document.documentElement.scrollWidth,document.querySelector('.routes').getBoundingClientRect().right))
    return {ok:width<=320,width}
  }
  if(id.startsWith('Recovery')){
    await page.locator('input').fill('Original')
    await evaluate(()=>{const f=document.querySelector('form');f.requestSubmit();f.requestSubmit()})
    const calls=await evaluate(()=>stats.calls)
    assert.equal(calls,1)
    if(id==='Recovery_0'){
      await evaluate(()=>window.rejectSave(new Error('offline')))
      await settle()
      const status=await page.locator('output').innerText()
      const draft=await page.locator('input').inputValue()
      return {ok:status.includes('failed')&&draft==='Original',status,draft}
    }
    if(id==='Recovery_1'){
      await evaluate(()=>window.removeView())
      const aborted=await evaluate(()=>signal.aborted)
      return {ok:aborted,aborted}
    }
    const disabled=await page.locator('button').isDisabled()
    return {ok:disabled,calls,disabled}
  }
  throw new Error(id)
}

async function main(){
  const browser=await chromium.launch({args:['--enable-unsafe-swiftshader']})
  const results=[]
  try{
    for(const id of ids){
      const item={id}
      for(const side of ['chosen','rejected']){
        const width=id==='Dispatch_2'?320:id.startsWith('Optic')&&id!=='Optic_3'&&id!=='Optic_5'?1024:390
        const page=await browser.newPage({viewport:{width,height:850},hasTouch:true,deviceScaleFactor:id==='Optic_5'?3:1,
          reducedMotion:['Pulse_0','Dispatch_1'].includes(id)?'reduce':'no-preference'})
        page.setDefaultTimeout(10000)
        const errors=[]
        page.on('pageerror',e=>errors.push(e.message))
        try{
          await page.goto(url+'?'+(side==='chosen'?id.split('_')[0]:id)+(id==='Optic_4'?'&delay':''))
          item[side]=await test(page,id)
          if(id==='Optic_2' && side==='rejected' && errors.length) {
            assert(errors.every(e=>e.includes('clientWidth') && e.includes('null')))
            item[side].detachedResizeErrors=errors
          } else assert.deepEqual(errors,[])
        }catch(e){throw new Error(id+' '+side+' '+errors+' '+e.stack)}
        finally{await page.close()}
      }
      results.push(item)
    }
    console.log(JSON.stringify({chromium:browser.version(),results}))
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
