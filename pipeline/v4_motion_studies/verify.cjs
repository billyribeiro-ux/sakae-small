// Run production builds offline, including all six single-edit defects.
const { chromium, firefox, webkit } = require('playwright')
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {createHash} = require('node:crypto')
const hash = b => createHash('sha256').update(b).digest('hex')
const trials = []
const origin = 'https://work.invalid'
const root = path.resolve('dist')
const frames = (page,n=3)=>page.evaluate(n=>new Promise(done=>{
  function next(){ if(--n<0) done(); else requestAnimationFrame(next) }
  next()
}),n)
async function study(browser, engine, name, width, fault='', fallback=false) {
  const id = name + (fault?'_'+fault:'')
  const page = await browser.newPage({viewport:{width,height:800},offline:engine!=='firefox',serviceWorkers:'block',reducedMotion:'no-preference'})
  const errors = []
  page.setDefaultTimeout(6500)
  page.on('pageerror',err=>errors.push(String(err)))
  page.on('console',msg=>{if(msg.type()==='error') errors.push(msg.text().slice(0,240))})
  if(fallback) await page.addInitScript(()=>{
    const orig=HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext=function(type,...args){
      return type==='webgl2'?null:orig.call(this,type,...args)
    }
  })
  await page.route('**/*',route=>{
    const u=new URL(route.request().url())
    const file=path.resolve(root,'.'+(u.pathname==='/'?'/index.html':u.pathname))
    if(u.origin!==origin||!file.startsWith(root+'/')||!fs.existsSync(file))return route.abort()
    return route.fulfill({path:file})
  })
  try{
    await page.goto(origin+'/#'+id)
    await page.waitForSelector('section')
    await frames(page)
    const result={engine,name,width,fault,fallback,failed:[],errors}
    const check=(key,ok)=>{if(!ok) result.failed.push(key)}
    async function capture(tag){
      const bytes=await page.screenshot()
      if(engine==='chromium'&&!fault&&!fallback&&[390,1280].includes(width))
        fs.writeFileSync(name+'-'+width+'-'+tag+'.png',bytes)
      result[tag]=hash(bytes)
    }
    await capture('first')
    check('layout',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth &&
      [...document.querySelectorAll('button,input')].every(e=>e.getBoundingClientRect().height>=44)))
    if(!fault && engine==='chromium' && !fallback){
      await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
      const violations=await page.evaluate(async()=> (await window.axe.run(document.querySelector('section'),{
        runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa','wcag22aa']}
      })).violations.map(v=>[v.id,v.nodes.map(n=>n.target)]))
      result.violations=violations
      check('accessibility',violations.length===0)
    }
    const reduce=async()=>{
      await page.emulateMedia({reducedMotion:'reduce'})
      await frames(page)
    }
    const press=async(index)=>{
      await page.locator('button').nth(index).focus()
      await page.keyboard.press('Enter')
    }
    if(name==='Estuary'){
      const seek=async t=>{
        await page.evaluate(t=>window.scrollTo(0,Math.round(t*(document.documentElement.scrollHeight-innerHeight))),t)
        await frames(page,4)
        return page.locator('svg').innerHTML()
      }
      const values=[]
      for(const t of [0,.125,.25,.5,.75,.875,1]) {
        values.push(hash(await seek(t)))
        if(t===.5) await capture('middle')
      }
      result.frames=new Set(values).size
      check('scrub',result.frames===7)
      check('reverse',await page.locator('circle').getAttribute('cx')==='227')
      await capture('last')
      check('reversible',hash(await seek(.25))===values[2])
      await reduce()
      await seek(.375)
      check('snap',await page.locator('article').getAttribute('data-phase')==='0.5')
      await press(2)
      await frames(page,5)
      check('keyboard',await page.locator('strong').innerText()==='4.20')
    } else if(name==='Luminaire'){
      const canvas=page.locator('canvas'),slider=page.locator('input')
      check('renderer',await canvas.isVisible()===!fallback)
      if(fallback) check('leaves',await page.locator('ellipse').count()===38)
      const angle=async()=>Number(await canvas.getAttribute('data-angle'))
      await slider.press('End')
      check('range',await slider.inputValue()==='90')
      if(!fallback){
        const series=await page.evaluate(async()=>{
          const canvas=document.querySelector('canvas')
          const points=[]
          for(let i=0;i<120;i++){
            await new Promise(requestAnimationFrame)
            points.push(Number(canvas.dataset.angle))
            if(points.at(-1)===90) break
            if(points.length>10&&points.at(-1)===points.at(-6)) break
          }
          return points
        })
        result.frames=new Set(series).size
        check('damping',result.frames>=3&&series.every((v,i)=>!i||series[i-1]<=v))
        check('settle',await angle()===90)
      }
      await capture('last')
      await slider.press('Home')
      await frames(page,2)
      await capture('middle')
      await reduce()
      await slider.press('ArrowRight')
      await frames(page,1)
      check('reduced',await slider.inputValue()==='1' && (fallback||await angle()===1))
      if(!fault && !fallback && engine==='chromium'){
        await page.evaluate(()=>{
          window.control=document.querySelector('canvas').getContext('webgl2').getExtension('WEBGL_lose_context')
          window.control.loseContext()
        })
        await page.waitForSelector('figure svg')
        await slider.press('End')
        await page.evaluate(()=>window.control.restoreContext())
        await page.waitForSelector('canvas:visible')
        await frames(page)
        check('restored',await angle()===90)
        result.restored=true
      }
    } else {
      const pos=async()=>Number(await page.locator('section').getAttribute('data-position'))
      await press(2)
      const timeline=await page.evaluate(async()=>{
        const result=[]
        const start=performance.now()
        do{
          await new Promise(requestAnimationFrame)
          result.push(Number(document.querySelector('section').dataset.position))
        }while(performance.now()-start<290)
        return result
      })
      result.frames=new Set(timeline).size
      check('turn',result.frames>2 && timeline.some(v=>v>0&&v<2))
      await capture('middle')
      await press(1)
      await frames(page,2)
      await reduce()
      check('cut',await pos()===1)
      check('selection',await page.locator('button').nth(1).getAttribute('aria-pressed')==='true')
      await capture('last')
      await press(2)
      await frames(page,1)
      check('label',await page.locator('h1').innerText()==='Drift')
      if(!fault) check('instant',await pos()===2)
    }
    check('pixels',new Set([result.first,result.middle,result.last]).size===3)
    await page.evaluate(()=>window.removeStudy())
    await frames(page)
    check('unmount',await page.locator('section, canvas, svg').count()===0)
    console.log(engine,id,width,result.frames,result.failed,JSON.stringify(errors),JSON.stringify(result.violations))
    trials.push(result)
  } finally { await page.close() }
}
async function main(){
  for(const [engine,launcher] of Object.entries({chromium,webkit,firefox})){
    const browser=await launcher.launch(engine==='chromium'?{chromiumSandbox:true,args:['--enable-unsafe-swiftshader']}:{})
    try {
      for(const name of ['Estuary','Luminaire','Pressing']){
        for (const width of engine==='chromium'?[390,1280,320,768,1440]:[390,1280])
          await study(browser,engine,name,width,'',name==='Luminaire'&&engine!=='chromium')
      }
      if(engine==='chromium'){
        await study(browser,engine,'Luminaire',390,'',true)
        for(const [name,items] of Object.entries({Estuary:['reverse','snap'],Luminaire:['range','settle'],Pressing:['selection','cut']}))
          for(const key of items) await study(browser,engine,name,768,key)
      }
    } finally {await browser.close()}
  }
  fs.writeFileSync('metrics.json',JSON.stringify(trials))
  for(const row of trials){
    assert.equal(row.errors.length,0)
    if(row.fault) assert.ok(row.failed.includes(row.fault))
    else assert.deepEqual(row.failed,[])
  }
}
main().catch(err=>{console.error(err);process.exit(1)})
