const {chromium,webkit,firefox}=require('../../toolchains/v4/web/node_modules/playwright');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const assert=require('node:assert/strict');
async function run(engine) {
  const browser=await engine.launch({headless:true});
  try {
    for(const width of [320,768,1440]){
      const page=await browser.newPage({viewport:{width,height:900},offline:true,serviceWorkers:'block'});
      const errors=[];
      page.on('pageerror',e=>errors.push(e.message));
      await page.goto(pathToFileURL(path.resolve(__dirname,'../../reports/round6/index.html')).href);
      const stats=await page.evaluate(()=>[
        document.documentElement.scrollWidth<=innerWidth+1,
        [...document.querySelectorAll('li a')].every((a,i)=>a.hash==='#'+(i+1)),
        [...document.images].filter(i=>i.complete&&i.naturalWidth>0&&i.offsetHeight>30).length,
        document.scripts.length]);
      assert.deepEqual(stats,[true,true,42,0]);assert.deepEqual(errors,[]);
      if(engine===chromium&&width===1440)await page.screenshot({path:process.argv[2]});
      if(engine===chromium){
        const last=page.locator('li a').last();
        const title=await last.locator('.caption span').first().innerText();
        await last.click();
        await page.frameLocator('iframe').getByRole('heading',{name:title,exact:true,level:1}).waitFor({timeout:8000});
        assert.deepEqual(errors,[]);
      }
      console.log(engine.name(),width,stats.join(','));
      await page.close();
    }
  }finally{await browser.close()}
}
(async()=>{for(const engine of [chromium,webkit,firefox]) await run(engine)})().catch(e=>{console.error(e);process.exitCode=1});
