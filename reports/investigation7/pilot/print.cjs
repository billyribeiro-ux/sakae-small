// Reviewed, byte-pinned HTML only. Strip the single Markdown fence.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict')
const {createHash}=require('node:crypto'),{pathToFileURL}=require('node:url')
const pw=require(path.resolve(__dirname,'../../../toolchains/v4/web/node_modules/playwright'))
const hash=text=>createHash('sha256').update(text).digest('hex')
const file=name=>path.join(__dirname,name)
async function main(){
  const answer=JSON.parse(fs.readFileSync(file('combined/loft.answer.json')))
  assert.equal(hash(answer.text),'eb96752012d1dcfe25e5c97c3b9a331f9e8e39f53508a1fa1f7c854859c15345')
  assert.ok(JSON.parse(fs.readFileSync(file('combined/loft.grade.json'))).grade.passed)
  const html=answer.text.split('\n').slice(1,-1).join('\n')+'\n'
  fs.writeFileSync(file('Print.html'),html)
  const checks=[]
  for(const name of ['chromium','firefox','webkit']){
    const browser=await pw[name].launch({headless:true})
    try{
      for(const width of [360,1280]){
        const page=await browser.newPage({viewport:{width,height:820},offline:true})
        page.setDefaultTimeout(3200)
        const problems=[]
        page.on('pageerror',e=>problems.push(String(e)))
        page.on('request',r=>{if(!r.url().startsWith('file:'))problems.push(r.url())})
        await page.goto(pathToFileURL(file('Print.html')).href)
        const btn=page.getByRole('button',{name:'Opening hours'}),close=page.getByRole('button',{name:'Close'}),modal=page.getByRole('dialog',{name:'North loft'})
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
        for(const key of ['Enter','Space']){
          assert.ok(!await modal.isVisible())
          await btn.press(key)
          await modal.waitFor()
          assert.ok((await modal.innerText()).includes('Thursday · 21:30'))
          assert.ok(await close.evaluate(x=>x===document.activeElement))
          if(key==='Enter')await page.keyboard.press('Escape')
          else await close.click()
          await modal.waitFor({state:'hidden'})
          await page.waitForTimeout(100)
          assert.ok(await btn.evaluate(x=>x===document.activeElement))
        }
        assert.deepEqual(problems,[])
        checks.push({name,width,problems})
        await page.close()
      }
    }finally{await browser.close()}
  }
  fs.writeFileSync(file('print.json'),JSON.stringify({answer:hash(answer.text),html:hash(html),checks},null,2)+'\n')
  console.log('Verified offline print dialog on',checks.length,'browser/width combinations')
}
main().catch(e=>{console.error(e);process.exitCode=1})
