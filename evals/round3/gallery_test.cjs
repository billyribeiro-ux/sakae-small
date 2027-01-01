// Verify the exported inert gallery at both review widths with networking disabled.
const {dep}=require('../firstpass/inspect_components.cjs')
const fs=require('node:fs')
const path=require('node:path')
const assert=require('node:assert/strict')
const html=fs.readFileSync(path.resolve(__dirname,'../../reports/round3/renders.html'),'utf8')
async function test(){
  assert(!/<script\b/i.test(html))
  const browser=await dep('playwright').chromium.launch({headless:true})
  try {
    for(const width of [360,1280]){
      const page=await browser.newPage({viewport:{width,height:820},offline:true})
      const external=[]
      await page.route('**/*',r=>{external.push(r.request().url().slice(0,120));return r.abort()})
      await page.setContent(html)
      const result=await page.evaluate(async()=>{
        document.querySelectorAll('details').forEach(e=>e.open=true)
        await Promise.all(Array.from(document.images,i=>{i.loading='eager';return i.decode()}))
        return {images:document.images.length,broken:[...document.images].filter(i=>!i.naturalWidth).length,
          overflow:document.documentElement.scrollWidth-innerWidth,sections:document.querySelectorAll('section').length}
      })
      console.log(width,result)
      assert(result.sections===70&&result.images>10&&result.broken===0&&result.overflow<=1)
      assert.deepEqual(external,[])
      await page.close()
    }
  }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
