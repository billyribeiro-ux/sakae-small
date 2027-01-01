const {chromium,webkit,firefox}=require('../../toolchains/v4/web/node_modules/playwright');
const {pathToFileURL}=require('node:url');
const path=require('node:path');
const assert=require('node:assert/strict');
async function run(engine) {
  const browser=await engine.launch({headless:true});
  try {
    for(const width of [320,768,1440]){
      const page=await browser.newPage({viewport:{width,height:880},offline:true,serviceWorkers:'block'});
      const errors=[];
      page.on('pageerror',e=>errors.push(String(e)));
      await page.goto(pathToFileURL(path.resolve(__dirname,'../../reports/round5/review.html')).href);
      const stats=await page.evaluate(()=>{
        const all=s=>[...document.querySelectorAll(s)];
        const check=()=>{if(document.documentElement.scrollWidth>innerWidth+1)throw Error('overflow')};
        check();
        for(const summary of all('summary'))summary.click();
        check();
        for(const input of all('input')){
          input.labels[0].click();
          const figure=input.labels[0].nextElementSibling;
          if(!input.checked||!figure.offsetHeight||figure.parentElement.querySelectorAll('input:checked').length!==1)
            throw Error(input.id);
          check();
        }
        return [all('article').length,all('script').length,all('details[open]').length,
          all('img').filter(x=>x.complete&&x.naturalWidth>0).length];
      });
      assert.deepEqual(stats,[16,0,26,40]);assert.deepEqual(errors,[]);
      console.log(engine.name(),width,stats.join(','));
      await page.close();
    }
  }finally{await browser.close()}
}
(async()=>{for(const engine of [chromium,webkit,firefox])await run(engine)})().catch(e=>{console.error(e);process.exitCode=1});
