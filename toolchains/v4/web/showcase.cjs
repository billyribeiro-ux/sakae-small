const { chromium }=require('playwright')
const {pathToFileURL}=require('node:url')
const assert=require('node:assert/strict')
const out=process.argv[2]
const url=pathToFileURL(out+'/index.html').href
async function suite() {
  const browser=await chromium.launch({args:['--enable-unsafe-swiftshader']})
  const results=[]
  try{
    for(const width of [1440,390,320,768]) for(const reduced of [false,true]) {
      const page=await browser.newPage({viewport:{width,height:width>800?860:840},reducedMotion:reduced?'reduce':'no-preference'})
      const errors=[]
      page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)})
      page.on('console',m=>{if(m.type()==='error') {errors.push(m.text());console.error(m.text())}})
      page.setDefaultTimeout(10000)
      await page.goto(url)
      await page.locator('canvas.ready').waitFor()
      const canvas=page.locator('canvas')
      const view=page.locator('.studio')
      const shot=async label=>page.screenshot({path:out+'/'+label+'-'+width+'.png'})
      if(!reduced) {await page.waitForTimeout(460);await shot('forma')}
      const depths=[]
      for(const pct of [0,.25,.5,.75,1,.5,0]) {
        if(reduced) await page.locator('.optic nav button').nth(Math.round(pct*2)).click()
        else await page.evaluate(p=>scrollTo(0,Math.floor((document.querySelector('.optic').offsetHeight-innerHeight)*p)),pct)
        const expected=reduced?Math.round(pct*2)/2:pct
        await page.waitForFunction(p=>Math.abs(+document.querySelector('canvas').dataset.lens-(1.62+2.48*p*p*(3-2*p)))<.01,expected)
        assert(Number(await canvas.getAttribute('data-fit'))<=.921)
        depths.push(Number(await canvas.getAttribute('data-lens')))
        if(pct===1 && !reduced){await page.waitForTimeout(440);await shot('exploded')}
      }
      assert.equal(depths[0],depths.at(-1))
      assert.equal(depths[2],depths[5])
      if(reduced) assert.equal(await view.evaluate(el=>el.getAnimations({subtree:true}).length),0)
      const start=Number(await canvas.getAttribute('data-yaw'))
      await page.getByRole('button',{name:'Rotate right'}).click()
      await page.waitForFunction(x=>+document.querySelector('canvas').dataset.yaw>x+.1,start)
      await page.getByText('Reset view').click()
      await page.waitForFunction(x=>+document.querySelector('canvas').dataset.yaw===x,start)
      await page.getByText('Graphite').click()
      await page.locator('.dispatch').scrollIntoViewIfNeeded()
      if (!reduced) await page.locator('.dispatch').screenshot({path:out+'/poster-'+width+'.png'})
      const positions=await page.evaluate(async()=>{
        document.querySelectorAll('.routes button')[1].click()
        await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
        const train=document.querySelector('.rail')
        const motion=train.getAnimations()[0]
        if(!motion)return []
        motion.pause()
        return [0,725,1450].map(t=>{motion.currentTime=t;return new DOMMatrix(getComputedStyle(train).transform).m41})
      })
      if(reduced) assert.equal(positions.length,0)
      else assert(positions[0]<positions[1] && positions[1]<positions[2] && Math.abs(positions[2])<1)
      await page.locator('.routes button').last().click()
      await page.locator('.routes button').first().click()
      assert.equal(await page.locator('.detail h3').innerText(),'Grindelwald')
      const chart=page.locator('.pulse')
      await chart.scrollIntoViewIfNeeded()
      if(!reduced) await chart.screenshot({path:out+'/pulse-'+width+'.png'})
      const frames=await page.evaluate(async()=>{
        const buttons=document.querySelectorAll('.pulse button')
        const path=document.querySelector('.pulse .chart path[vector-effect]')
        const xs=[path.getAttribute('d')]
        buttons[1].click()
        for(let i=0;i<5;i++){
          await new Promise(r=>requestAnimationFrame(r))
          xs.push(path.getAttribute('d'))
        }
        buttons[2].click()
        return new Set(xs).size
      })
      await page.waitForTimeout(500)
      assert(reduced ? frames<=2 : frames>2,'Unexpected chart frames '+frames)
      assert.equal(await page.locator('.pulse button').last().getAttribute('aria-pressed'),'true')
      const slider=page.getByRole('slider')
      await slider.focus();await slider.press('End')
      assert((await page.locator('.pulse output').innerText()).includes('960 requests'))
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
      await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
      const violations=await page.evaluate(async()=> (await axe.run(document)).violations.map(v=>[v.id,v.impact,v.nodes.map(n=>n.target)]))
      assert.deepEqual(violations,[])
      await page.evaluate(()=>window.dispatchEvent(new Event('dispose-view')))
      await canvas.waitFor({state:'detached'})
      await page.evaluate(()=>scrollTo(0,0))
      assert.deepEqual(errors,[])
      results.push({width,reduced,depths,positions,frames,violations,errors})
      await page.close()
    }
    const fallback=await browser.newPage()
    await fallback.addInitScript(()=>{const get=HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext=function(name,...rest){return String(name).startsWith('webgl')?null:get.call(this,name,...rest)}})
    await fallback.goto(url)
    await fallback.getByText('3D unavailable.',{exact:false}).waitFor({timeout:6000})
    await fallback.close()
    console.log(JSON.stringify({fallback:true,passed:true,chromium:browser.version(),results}))
  }finally{await browser.close()}
}
suite().catch(e=>{console.error(e);process.exitCode=1})
