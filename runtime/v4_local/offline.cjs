// Only the submitted document and public labels are read. No expected answer or test oracle.
const fs=require('node:fs')
const path=require('node:path')
const web=path.resolve(__dirname,'../../toolchains/v4/web/node_modules')
const {chromium}=require(path.join(web,'playwright'))
const host='https://smoke.invalid'
const assets=new Map([
  ['/three.module.js','three/build/three.module.js'],
  ['/three.core.js','three/build/three.core.js'],
  ['/gsap.js','gsap/dist/gsap.min.js']
])
const headers={'Content-Security-Policy':"default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; form-action 'none'; base-uri 'none'; frame-src 'none'; object-src 'none'; worker-src 'none'"}
async function probe({source,title,button}){
  const loader='<script type="importmap">{"imports":{"three":"/three.module.js"}}</script><script src="/gsap.js"></script>'
  const html=/<head\b[^>]*>/i.test(source)?source.replace(/<head\b[^>]*>/i,h=>h+loader):loader+source
  const browser=await chromium.launch({headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']})
  const notes=new Set()
  const report=s=>{if(notes.size<12)notes.add(s.slice(0,180))}
  try{
    const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block',acceptDownloads:false})
    await ctx.route('**/*',route=>{
      const url=new URL(route.request().url())
      if(url.origin===host){
        if(url.pathname==='/')return route.fulfill({headers,body:html,contentType:'text/html; charset=utf-8'})
        if(assets.has(url.pathname))return route.fulfill({path:path.join(web,assets.get(url.pathname)),contentType:'text/javascript'})
      }
      report('Blocked resource outside local assets')
      return route.abort()
    })
    const page=await ctx.newPage()
    page.setDefaultTimeout(2200)
    page.on('pageerror',e=>report(e.message))
    page.on('popup',p=>p.close().catch(()=>{}))
    page.on('dialog',d=>d.dismiss().catch(()=>{}))
    await page.goto(host+'/',{waitUntil:'load',timeout:10000})
    if(title && !await page.getByRole('heading',{name:title,exact:true,level:1}).isVisible())report('Requested h1 missing')
    if(button){
      const action=page.getByRole('button',{name:button,exact:true})
      if(await action.count()!==1 || !await action.isVisible())report('Requested button missing or ambiguous')
      else {await action.focus();await page.keyboard.press('Enter')}
    }
    await page.waitForTimeout(800)
    if(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1))report('Mobile overflow')
  }finally{await browser.close()}
  return [...notes]
}
probe(JSON.parse(fs.readFileSync(0,'utf8'))).then(x=>process.stdout.write(JSON.stringify(x))).catch(e=>{console.error(e.message);process.exitCode=1})
