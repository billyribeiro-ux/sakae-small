// Validate rendering of the escaped output, without allowing model scripts to run.
const {chromium}=require('../../toolchains/v4/web/node_modules/playwright');
const {pathToFileURL}=require('node:url');
const path=require('node:path'), assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({headless:true});
  try{
    for(const width of [320,1280]){
      const page=await browser.newPage({viewport:{width,height:820},offline:true,javaScriptEnabled:false});
      await page.goto(pathToFileURL(path.resolve(__dirname,'../../reports/round5/submissions.html')).href);
      assert.equal(await page.locator('script,img,iframe,object,embed').count(),0);
      assert.equal(await page.locator('details').count(),64);
      const ok=await page.evaluate(()=>{
        for(const d of document.querySelectorAll('details'))d.open=true;
        return document.documentElement.scrollWidth<=innerWidth+1&&
          [...document.querySelectorAll('details')].every(d=>d.querySelectorAll('pre').length>=2);
      });
      assert(ok);await page.close();
      console.log('PASS',width,64);
    }
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
