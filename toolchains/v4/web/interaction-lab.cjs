// Exercise the shipped bundle, including motion preferences and unmounts.
const { chromium } = require('playwright')
const { pathToFileURL } = require('node:url')
const fs = require('node:fs')
const assert = require('node:assert/strict')
const digest = data => require('node:crypto').createHash('sha256').update(data).digest('hex')
const [file, out, samples] = process.argv.slice(2)
async function main() {
  const browser = await chromium.launch({chromiumSandbox:true})
  try {
    const runs = [], errors = []
    for (const [width,height,reduced] of [[320,760,true],[1200,900,false]]) {
      const page = await browser.newPage({viewport:{width,height}, reducedMotion:reduced?'reduce':'no-preference',offline:true})
      page.on('pageerror', e=>errors.push(String(e)))
      await page.goto(pathToFileURL(file).href)
      const plan=await page.evaluate(()=>window.plan)
      assert.equal(plan.length,123)
      const frames=[]
      for (const [i,{action,target,title,control}] of plan.entries()) {
        const result=await page.evaluate(async ({i,action,target,reduced})=>{
          await window.switchStudy(i)
          const get=sel=>document.querySelector('main '+sel)
          const frame=()=>get('svg').innerHTML
          const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
          const start=frame()
          const before=get('output').textContent
          const input=get(action==='select'?'select':'input')
          if (['range','select','square','form'].includes(action)) {
            input.value=String(action==='square'?9:target)
            input.dispatchEvent(new Event(action==='select'?'change':'input',{bubbles:true}))
            if(action==='form')get('form').requestSubmit()
          } else if(action==='check') input.click()
          else [...document.querySelectorAll('main button')].at(action==='last'?-1:0).click()
          await wait(reduced?15:110)
          const mid=frame()
          await wait(reduced?16:290)
          return {before,after:get('output').textContent, changed:frame()!==start, started:mid!==start,
            instant:frame()===mid,overflow:document.documentElement.scrollWidth>innerWidth,
            visible:get('svg').getBoundingClientRect().height>50}
        },{i,action,target,reduced})
        assert.deepEqual(result,{before:'25%',after:target+'%',changed:true,started:true,instant:reduced,overflow:false,visible:true},JSON.stringify({i,title,control,result}))
        const img=await page.screenshot()
        frames.push(digest(img))
        if(samples && [14,33,65,103].includes(i))fs.writeFileSync(samples+'/study-'+i+'-'+width+'.png',img)
      }
      assert.equal(new Set(frames).size,123)
      runs.push({width,height,reduced,frames})
      await page.close()
    }
    assert.deepEqual(errors,[])
    fs.writeFileSync(out,JSON.stringify({bundle:digest(fs.readFileSync(file)),runs,errors}))
  } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})
