const {chromium,firefox,webkit}=require('playwright')
const assert=require('node:assert/strict')
const [name,url,art]=process.argv.slice(2)
const print=name==='current'
const detail=print?'edition':'incident'
async function exercise(engine,width) {
  const browser=await engine.launch()
  const errors=[]
  try {
    const page=await browser.newPage({viewport:{width,height:width===320?680:900}})
    page.setDefaultTimeout(5000)
    page.on('pageerror',e=>errors.push(e.message))
    page.on('response',r=>{if(r.status()>=400)errors.push(r.status()+' '+r.url())})
    const noOverflow=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'horizontal overflow')
    const shot=async part=>{
      await noOverflow()
      if(engine===chromium)await page.screenshot({path:art+'/'+name+'-'+part+'-'+width+'.png',fullPage:false})
      await page.addScriptTag({path:require.resolve('axe-core/axe.min.js')})
      const violations=await page.evaluate(async()=>(await window.axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>[v.id,v.nodes.map(n=>n.target)]))
      assert.deepEqual(violations,[],name+' '+part+' '+width+' '+JSON.stringify(violations))
    }
    await page.goto(url)
    await page.waitForLoadState('networkidle')
    await shot('home')
    await page.evaluate(()=>window.navigationMarker='mounted')
    if(print){
      const read=()=>page.locator('[data-wave]').getAttribute('transform')
      const initial=await read()
      if(width!==320){
        await page.evaluate(()=>scrollTo(0,460))
        await page.waitForFunction(x=>document.querySelector('[data-wave]').getAttribute('transform')!==x,initial)
        await page.evaluate(()=>scrollTo(0,0))
        await page.waitForFunction(x=>document.querySelector('[data-wave]').getAttribute('transform')===x,initial)
      }
      await page.emulateMedia({reducedMotion:'reduce'})
      await page.locator('main.still').waitFor()
      await page.evaluate(()=>scrollTo(0,460))
      assert.equal(await read(),initial)
      await page.evaluate(()=>scrollTo(0,0))
    } else {
      const control=page.getByRole('slider')
      await control.focus()
      await page.keyboard.press('End')
      await page.getByText('09:47 UTC',{exact:false}).waitFor()
      await page.keyboard.press('Home')
      await page.keyboard.press('ArrowRight')
      await page.getByText('09:01 UTC',{exact:false}).waitFor()
    }
    const link=page.locator('a[href="/'+detail+'"]')
    await link.focus()
    await page.keyboard.press('Enter')
    await page.waitForURL(url+detail)
    await page.locator('h1').waitFor()
    assert.equal(await page.evaluate(()=>window.navigationMarker),'mounted')
    await shot('detail')
    const control=page.getByRole('button').first()
    const note=page.locator('textarea')
    if(!print) {
      assert(await control.isDisabled())
      await note.fill('  Retry after rollback  ')
    }
    await page.evaluate(()=>{
      const set=Storage.prototype.setItem
      Storage.prototype.setItem=function(k,v) {
        if(k.startsWith('archive.')||k.startsWith('beacon.')){
          Storage.prototype.setItem=set
          throw new DOMException('Storage full','QuotaExceededError')
        }
        return set.call(this,k,v)
      }
    })
    await control.click()
    await page.getByRole('status').filter({hasText:/unavailable|failed/}).waitFor()
    assert(await control.isEnabled())
    if(!print)assert.equal(await note.inputValue(),'  Retry after rollback  ')
    await control.click()
    await page.getByRole('status').filter({hasText:/collection|Saved/}).waitFor()
    if(!print) assert(await control.isDisabled())
    await page.reload()
    await page.waitForLoadState('networkidle')
    if(print){
      assert.equal(await control.getAttribute('aria-pressed'),'true')
      await control.click()
      assert.equal(await control.getAttribute('aria-pressed'),'false')
    } else {
      assert.equal(await note.inputValue(),'Retry after rollback')
      await note.fill('draft')
      await page.getByText('Discard').click()
      assert.equal(await note.inputValue(),'Retry after rollback')
    }
    await noOverflow()
    await page.goBack()
    await page.waitForURL(url)
    await link.waitFor()
    await page.goForward()
    await page.waitForURL(url+detail)
    await control.waitFor()
    assert.deepEqual(errors,[])
    return {engine:engine.name(),version:browser.version(),width,errors,passed:true}
  } finally {await browser.close()}
}
;(async()=>{
  const results=[]
  for(const engine of [chromium,webkit,firefox]){
    for (const width of [1440,390,320]) results.push(await exercise(engine,width))
  }
  console.log(JSON.stringify(results))
})().catch(e=>{console.error(e);process.exitCode=1})
