const {chromium}=require('../../toolchains/v4/web/node_modules/playwright')
const assert=require('node:assert/strict')
const path=require('node:path')
const {pathToFileURL}=require('node:url')

async function check(){
  const browser=await chromium.launch({headless:true})
  try {
    for(const width of [320,390,1280]){
      const page=await browser.newPage({viewport:{width,height:880},offline:true,serviceWorkers:'block'})
      const errors=[]
      page.on('pageerror',e=>errors.push(String(e)))
      await page.goto(pathToFileURL(path.resolve(__dirname,'../../reports/round4/review.html')).href)
      assert.equal(await page.locator('script').count(),0)
      assert.equal(await page.locator('details').count(),41)
      const result=await page.evaluate(async()=>{
        for(const d of document.querySelectorAll('details'))d.open=true
        await Promise.all([...document.images].map(i=>i.decode()))
        return {width:document.documentElement.scrollWidth,imgs:document.images.length}
      })
      assert.equal(result.imgs,9)
      assert(result.width<=width+1,JSON.stringify(result))
      assert.deepEqual(errors,[])
      console.log(width,result)
      await page.close()
    }
  } finally {await browser.close()}
}
check().catch(e=>{console.error(e);process.exitCode=1})
