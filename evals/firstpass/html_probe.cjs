// Open-brief supplement for complete HTML documents delivered instead of a component.
const {base,dep}=require('./inspect_components.cjs')
const path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto')
const sha=data=>crypto.createHash('sha256').update(data).digest('hex')
const policy="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; object-src 'none'; worker-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'"

async function check(browser,doc,width,folder,id){
  const context=await browser.newContext({viewport:{width,height:820},acceptDownloads:false,serviceWorkers:'block'})
  const page=await context.newPage()
  page.setDefaultTimeout(4600)
  const obs={width,errors:[],network:[],frames:{}}
  page.on('pageerror',err=>obs.errors.push(err.message.slice(0,230)))
  page.on('console',m=>{if(m.type()==='error')obs.errors.push(m.text().slice(0,220))})
  page.on('dialog',d=>d.dismiss().catch(()=>{}))
  page.on('popup',p=>p.close().catch(()=>{}))
  await context.route('**/*',r=>{
    if(r.request().url()===base+'/')return r.fulfill({contentType:'text/html',headers:{'Content-Security-Policy':policy},body:doc})
    obs.network.push(new URL(r.request().url()).origin)
    return r.abort()
  })
  try {
    await page.goto(base+'/')
    await page.waitForTimeout(700)
    obs.canvases=await page.locator('canvas').count()
    for(const key of ['initial','half','back']){
      if(key!=='initial'){
        await page.evaluate(half=>window.scrollTo(0,half?(document.documentElement.scrollHeight-innerHeight)/2:0),key==='half')
        await page.waitForTimeout(300)
      }
      const bytes=await page.screenshot()
      const file=id+'-'+width+'-'+key+'.png'
      fs.writeFileSync(path.join(folder,file),bytes)
      obs.frames[key]={file,sha256:sha(bytes)}
    }
  }finally{await context.close()}
  return obs
}

async function main(){
  const root=process.argv[2],out=path.join(root,'documents')
  const rows=fs.readFileSync(path.join(root,'open.jsonl'),'utf8').trim().split('\n').map(s=>JSON.parse(s))
  fs.mkdirSync(out,{recursive:true})
  const browser=await dep('playwright').chromium.launch({headless:true})
  const records=[]
  try{
    for(const r of rows){
      if(!/^\w+$/.test(r.id)||sha(r.text)!==r.response)throw new Error('input mismatch')
      let n=0
      for(const [,src] of r.text.matchAll(/```html\s*\n([\s\S]*?)```/gi)){
        if(!/^\s*(?:<!doctype html>|<html\b)/i.test(src))continue
        const doc={id:r.id,block:n,sha256:sha(src),runs:[]}
        for(const w of [360,1280])doc.runs.push(await check(browser,src,w,out,r.id+'-'+n))
        records.push(doc)
        n++
        console.log(r.id,doc.runs[0].canvases,doc.runs[0].errors.slice(0,1))
      }
    }
  }finally{await browser.close()}
  fs.writeFileSync(path.join(out,'observations.json'),JSON.stringify(records,null,2)+'\n')
}
main().catch(e=>{console.error(e);process.exitCode=1})
