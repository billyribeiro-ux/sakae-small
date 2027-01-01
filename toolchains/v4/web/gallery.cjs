const {chromium}=require('playwright')
const {pathToFileURL}=require('node:url')
const {join,dirname}=require('node:path')
const assert=require('node:assert/strict')
const {createHash}=require('node:crypto')
const [file]=process.argv.slice(2)
async function audit(){
 const browser=await chromium.launch({args:['--enable-unsafe-swiftshader']})
 const errors=[],shots=[],sources={}
 try{
  for(const width of [1440,390]){
   const phone=width===390
   const page=await browser.newPage({viewport:{width,height:phone?844:1060},reducedMotion:phone?'reduce':'no-preference',offline:true})
   page.on('pageerror',e=>errors.push(e.message))
   page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push(r.url())})
   await page.goto(pathToFileURL(file).href)
   await page.waitForSelector('#mount svg',{timeout:6000})
   const fits=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
   const save=async name=>{
    await fits()
    const path=name+'-'+width+'.png'
    await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
    const h=await page.evaluate(()=>document.documentElement.scrollHeight)
    assert(h<1900,'Excessive height '+h)
    await page.screenshot({path:join(dirname(file),path),fullPage:true})
    shots.push(path)
   }
   if(!phone)await save('studies')
   await page.click('#next')
   const id=()=>page.textContent('#origin')
   const next=await id()
   await page.click('#prev')
   assert.notEqual(await id(),next)
   const tabs=page.locator('#tabs button')
   await tabs.nth(1).click()
   await page.selectOption('#variant','1')
   await page.waitForSelector('#mount svg')
   if(phone)await save('forms')
   await page.click('summary')
   assert((await page.innerText('#code')).includes('three'))
   await fits()
   await page.click('summary')
   await tabs.nth(2).click()
   await page.waitForSelector('#gpu',{timeout:4000})
   assert.equal(await page.innerText('#play'),phone?'Play':'Pause')
   if(!phone)await page.click('#play')
   await page.locator('#phase').focus()
   await page.keyboard.press('ArrowRight')
   const prior=await page.inputValue('#phase')
   assert.equal(await page.innerText('#play'),'Play')
   await page.click('#play')
   await page.waitForFunction(last=>document.getElementById('phase').value!==last,prior)
   await page.click('#play')
   await fits()
   if(phone){
    // Exercise every menu path in reduced motion. Hash the displayed text in Node.
    for(let i=0;i<3;i++){
     await tabs.nth(i).click()
     const scenes=await page.locator('#catalog button').count()
     for(let s=0;s<scenes;s++){
      const rows=await page.evaluate(async s=>{
       const el=id=>document.getElementById(id)
       el('catalog').children[s].click()
       const rows=[]
       for(const opt of el('variant').options){
        el('variant').value=opt.value
        el('variant').dispatchEvent(new Event('change'))
        await Promise.resolve()
        if(!el('gpu').hidden?el('play').textContent!=='Play':!document.querySelector('#mount svg'))throw Error('Missing study')
        if(document.documentElement.scrollWidth>innerWidth)throw Error('Overflow')
        rows.push([el('origin').textContent.replaceAll(' / ','_'),el('code').textContent])
       }
       return rows
      },s)
      for(const [name,source] of rows){
       assert(!sources[name])
       sources[name]=createHash('sha256').update(source).digest('hex')
      }
     }
    }
   }
   await page.close()
  }
  assert.deepEqual(errors,[])
  assert.equal(Object.keys(sources).length,420)
  console.log(JSON.stringify({passed:true,errors,shots,sources}))
 } finally{await browser.close()}
}
audit().catch(e=>{console.error(e);process.exitCode=1})
