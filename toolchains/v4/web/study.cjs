const {chromium}=require('playwright')
const {pathToFileURL}=require('node:url')
const assert=require('node:assert/strict')
async function test() {
  const browser=await chromium.launch()
  try{
    const page=await browser.newPage()
    const errors=[]
    page.on('pageerror',e=>errors.push(String(e)))
    page.setDefaultTimeout(6000)
    const url=process.argv[2]
    const health=await page.request.get(url+'/api/health')
    assert.equal((await health.json()).status,'ok')
    const doc=await page.goto(url)
    assert.equal(doc.status(),200)
    await page.getByText('Primary edge cache latency elevated').first().waitFor()
    const title=await page.title()
    await page.route('**/v1/**',r=>{
      const chunk={choices:[{delta:{content:'fixture response'},finish_reason:'stop'}]}
      return r.request().url().endsWith('models')
          ? r.fulfill({json:{data:[{id:'sakae-mini-q8'}]}})
          : r.fulfill({contentType:'text/event-stream',body:'data: '+JSON.stringify(chunk)+'\n\ndata: [DONE]\n\n'})
    })
    await page.goto(pathToFileURL(process.argv[3]).href)
    await page.waitForFunction(()=>document.querySelector('#modelSelect').value==='sakae-mini-q8')
    await page.locator('#prompt').fill('fixture check')
    await page.locator('#sendBtn').click()
    await page.getByText('fixture response').first().waitFor()
    await page.locator('#clearBtn').click()
    assert.equal(await page.locator('.msg').count(),0)
    assert.deepEqual(errors,[])
    console.log(JSON.stringify({study:title,health:health.status(),console_stream:'mocked',errors}))
  }finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})
