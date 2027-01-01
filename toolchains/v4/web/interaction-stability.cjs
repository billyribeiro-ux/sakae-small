// Compare the geometry of every tween to its instant endpoint in an independent tab.
// Force complete rasterization for the pixel comparison so incremental tiles cannot mask drift.
const {chromium} = require('playwright')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const {pathToFileURL} = require('node:url')
const {createHash} = require('node:crypto')
const hash = bytes=>createHash('sha256').update(bytes).digest('hex')
const [file,out] = process.argv.slice(2)
async function sample(page,i,reduced) {
  const data=await page.evaluate(async ({i,reduced})=>{
    await window.switchStudy(i)
    const {action,target}=window.plan[i]
    const parent=document.querySelector('main')
    const value=()=>parent.querySelector('svg').outerHTML
    const tick=()=>new Promise(resolve=>requestAnimationFrame(resolve))
    await tick()
    const initial=value()
    const range=parent.querySelector('input,select')
    switch(action) {
      case 'form':
        range.valueAsNumber=target
        range.dispatchEvent(new Event('input',{bubbles:true}))
        parent.querySelector('button[type=submit]').click()
        break
      case 'check':range.click(); break
      case 'select':range.value=String(target);range.dispatchEvent(new Event('change',{bubbles:true}));break
      case 'range': case 'square':
        range.valueAsNumber=action==='square'?Math.sqrt(target):target
        range.dispatchEvent(new Event('input',{bubbles:true}))
        break
      default:Array.from(parent.querySelectorAll('button')).at(action==='last'?-1:0).click()
    }
    await tick()
    const earliest=value()
    let previous=earliest, frames=0
    const start=performance.now()
    while (performance.now()-start<430) {
      await tick()
      if (previous!==value()) frames++
      previous=value()
    }
    if(initial===previous || reduced && frames!==0 || !reduced && frames<2 ||
       parent.querySelector('output').textContent!==target+'%')throw Error('motion contract '+i+' frames '+frames)
    const svg=parent.querySelector('svg')
    const rect=svg.getBoundingClientRect()
    if(rect.width<50 || rect.height<50 || document.documentElement.scrollWidth>innerWidth)throw Error('geometry '+i)
    await tick()
    if(value()!==previous)throw Error('unstable endpoint '+i)
    // Discard the previous SVG display list before comparing pixels.
    parent.hidden=true
    await tick()
    await tick()
    parent.hidden=false
    await tick()
    await tick()
    if(value()!==previous)throw Error('repaint drift '+i)
    return {initial,end:previous,frames}
  },{i,reduced})
  // Compare full-viewport cold paints of the two DOMs at identical viewport sizes.
  const image=await page.screenshot()
  return {initial:hash(data.initial),end:hash(data.end),frames:data.frames,pixels:hash(image)}
}
async function main(){
  const browser=await chromium.launch({chromiumSandbox:true,args:['--disable-partial-raster']})
  try {
    const errors=[]
    const tabs=await Promise.all(['no-preference','reduce'].map(async reducedMotion=>{
      const page=await browser.newPage({offline:true,reducedMotion,viewport:{width:1200,height:900}})
      page.on('pageerror',err=>errors.push(String(err)))
      await page.goto(pathToFileURL(file).href)
      return page
    }))
    const results=[]
    for(let i=0;i<123;i++){
      const [animated,instant]=await Promise.all(tabs.map((page,k)=>sample(page,i,!!k)))
      assert.equal(animated.initial,instant.initial,'start '+i)
      assert.equal(animated.end,instant.end,'end '+i)
      results.push({index:i,animated,instant})
    }
    const matched=results.filter(r=>r.animated.pixels===r.instant.pixels).length
    assert.deepEqual(errors,[])
    fs.writeFileSync(out,JSON.stringify({bundle:hash(fs.readFileSync(file)),version:browser.version(),errors,matched,results},null,2)+'\n')
    console.log({matched,geometry:results.length})
    assert.equal(matched,results.length)
  } finally {await browser.close()}
}
main().catch(err=>{console.error(err);process.exitCode=1})

