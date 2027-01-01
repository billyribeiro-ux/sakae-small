const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
const {pathToFileURL}=require('node:url')
const pw=require(path.resolve(__dirname,'../../../toolchains/v4/web/node_modules/playwright'))
async function main(){
 const follow=process.argv.includes('--transfer')
 const file=pathToFileURL(path.join(__dirname,follow?'followup.html':'index.html')).href
 const report=[]
 for(const name of ['chromium','webkit','firefox']){
  const browser=await pw[name].launch({headless:true})
  try{
   const page=await browser.newPage({offline:true,viewport:{width:1024,height:820}})
   const errors=[]
   page.setDefaultTimeout(6000)
   page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push(r.url().slice(0,100))})
   page.on('pageerror',e=>errors.push(String(e)))
   await page.goto(file)
   const expected=follow?Object.values(JSON.parse(fs.readFileSync(path.join(__dirname,'transfer_result.json'))).scores).map(s=>s.passed+' / 8').join('|'):'0 / 8|0 / 8|0 / 8|2 / 8'
   assert.equal(await page.locator('#totals b').allTextContents().then(a=>a.join('|')),expected)
   const result=await page.evaluate(async()=>{
    let count=0
    const unique=new Set()
    for(const button of document.querySelectorAll('#cases button')){
     button.click()
     if(document.querySelectorAll('article').length!==data.scores.length)throw Error('missing answer')
     for(const width of ['360','1280','360r']){
      const w=document.querySelector('#width'),s=document.querySelector('#state')
      w.value=width;w.onchange()
      for(const option of [...s.options]){
       s.value=option.value;s.onchange()
       for(const image of document.querySelectorAll('#cards img')){
        await image.decode()
        if(!image.naturalWidth)throw Error('failed decode')
        unique.add(image.src); count++
       }
      }
     }
    }
    return {count,unique:unique.size,expected:Object.keys(data.images).length}
   })
   assert.equal(result.unique,result.expected)
   await page.locator('#cases button').first().click()
   await page.locator('#cards button').first().click()
   assert.ok(await page.locator('dialog').isVisible())
   await page.keyboard.press('Escape')
   await page.locator('dialog').waitFor({state:'hidden'})
   for(const width of [360,768,1440]){
    await page.setViewportSize({width,height:820})
    assert.ok(await page.evaluate(()=>[...document.querySelectorAll('#cases button')].every(b=>{b.click();return document.documentElement.scrollWidth<=innerWidth})),name+width)
   }
   if(name==='chromium'&&!follow){
    await page.setViewportSize({width:984,height:580})
    await page.goto(file+'?preview')
    await page.evaluate(async()=>{await Promise.all([...document.querySelectorAll('article img')].map(i=>i.decode()));await document.fonts.ready})
    await page.locator('main').screenshot({path:path.join(__dirname,'preview.png')})
   }
   assert.deepEqual(errors,[])
   report.push({name,...result,errors})
  }finally{await browser.close()}
 }
 console.log(report)
 fs.writeFileSync(path.join(__dirname,follow?'followup_checks.json':'gallery_checks.json'),JSON.stringify(report,null,2)+'\n')
}
main().catch(e=>{console.error(e);process.exitCode=1})
