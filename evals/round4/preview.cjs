const { chromium } = require('../../toolchains/v4/web/node_modules/playwright')
const { origin, manifest, out } = JSON.parse(require('node:fs').readFileSync(0,'utf8'))
const assert = require('node:assert/strict')
async function test() {
  const browser=await chromium.launch({headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']})
  const runs=[]
  try {
    for(const width of [320,390,768,1280,1920]){
      const page=await browser.newPage({viewport:{width,height:900},serviceWorkers:'block'})
      const errors=[]
      page.on('pageerror',err=>errors.push(err.message))
      page.on('console',m=>{if(m.type()==='error'||m.text().includes('hydration_mismatch'))errors.push(m.text())})
      await page.route('**/*',route=>{
        if(new URL(route.request().url()).origin===origin)return route.continue()
        errors.push('external request')
        return route.abort()
      })
      for(const item of manifest){
        const res=await page.goto(origin+'/'+item.id,{waitUntil:'load'})
        assert.equal(res.status(),200)
        assert.match(await res.text(),/<h1\b/)
        await page.locator('html[data-ready="yes"]').waitFor({timeout:4000})
        const trigger=page.getByRole('button',{name:item.button,exact:true})
        await page.waitForTimeout(430)
        const size=await trigger.boundingBox()
        assert(size && size.width>=44 && size.height>=44)
        const capture=async label=>{
          const file=[item.id,width,label].join('-')+'.png'
          const bytes=await page.screenshot({path:require('node:path').join(out,file)})
          return {file,sha256:require('node:crypto').createHash('sha256').update(bytes).digest('hex')}
        }
        const before=await capture('before')
        await trigger.focus({timeout:3500})
        await page.keyboard.press('Enter')
        await page.waitForFunction(s=>document.body.innerText.includes(s),item.output,{timeout:3800})
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
        assert.deepEqual(errors,[])
        await page.waitForTimeout(670)
        const after=await capture('after')
        assert.notEqual(before.sha256,after.sha256)
        assert.deepEqual(errors,[])
        runs.push({frames:{before,after},size,width,id:item.id,serverRendered:true,activated:true})
      }
      await page.close()
    }
  }finally{await browser.close()}
  process.stdout.write(JSON.stringify(runs))
}
test().catch(err=>{console.error(err);process.exitCode=1})

