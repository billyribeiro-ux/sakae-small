// Open transfer exercise. Human repair kept in reports only. Never scores a completion.
const {bundle,dep,headers,base}=require('./inspect_components.cjs')
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const hash=s=>require('node:crypto').createHash('sha256').update(s).digest('hex')
const root=path.resolve(__dirname,'../../reports/firstpass/importer')

async function exercise(browser,code){
  const context=await browser.newContext({serviceWorkers:'block',acceptDownloads:false})
  const page=await context.newPage()
  page.setDefaultTimeout(3200)
  const errors=[]
  page.on('pageerror',e=>errors.push(e.message))
  await context.route('**/*',r=>{
    const url=r.request().url()
    if(url===base+'/')return r.fulfill({contentType:'text/html',headers,body:'<!doctype html><html><body><script src="/app.js"></script></body></html>'})
    return url===base+'/app.js'?r.fulfill({contentType:'application/javascript',body:code}):r.abort()
  })
  await page.addInitScript(()=>{
    window.calls=[]
    File.prototype.text=function(){
      return new Promise((ok,fail)=>window.calls.push({name:this.name,ok,fail}))
    }
  })
  const input=page.locator('input[type=file]')
  const select=async name=>{
    await input.focus()
    await input.setInputFiles({name,mimeType:'text/plain',buffer:Buffer.from('fixture')})
    return page.evaluate(()=>calls.length)
  }
  const finish=async(i,failure=false)=>{
    await page.evaluate(([i,fail])=>{
      if(fail)calls[i].fail(new Error('controlled failure'))
      else calls[i].ok('ready-'+i)
    },[i,failure])
  }
  const read=()=>page.evaluate(()=>({
    content:document.querySelector('pre')?.textContent,
    status:document.querySelector('[role=status]')?.textContent,
    focused:document.activeElement?.type==='file',
    selection:document.querySelector('input')?.value
  }))
  try {
    await page.goto(base+'/')
    await select('a.txt')
    const calls=await select('b.txt')
    if(calls<2)return {calls,started:false,state:await read(),errors}
    const results={}
    for(const i of [0,2]){
      if(i){await select('a.txt');await select('b.txt')}
      await finish(i+1)
      const first=await read()
      await finish(i,i===2)
      const after=await read()
      results[i?'obsoleteRejection':'obsoleteSuccess']=after.content==='ready-'+(i+1)&&JSON.stringify(first)===JSON.stringify(after)
    }
    await select('retry.txt')
    await finish(4,true)
    const failed=await read()
    results.recoverable=failed.status?.includes('retry')&&failed.selection===''&&failed.focused
    await select('retry.txt')
    await finish(5)
    const retry=await read()
    results.retry=retry.content==='ready-5'&&retry.status?.includes('Ready')&&retry.focused
    await select('gone.txt')
    await page.evaluate(()=>window.removeSubject())
    await finish(6,true)
    await page.waitForTimeout(120)
    results.unmounted=await page.evaluate(()=>!document.body.innerText.trim()&&!document.querySelector('[role=status]'))
    return {started:true,results,errors}
  } finally {await context.close()}
}

async function main(){
  const source=fs.readFileSync(path.join(process.argv[2],'open.jsonl'),'utf8').trim().split('\n').map(x=>JSON.parse(x)).find(r=>r.id==='transfer_04')
  assert.equal(hash(source.text),source.response)
  const original=source.text.match(/```svelte\n([\s\S]*?)```/)[1]
  const fixed=fs.readFileSync(path.join(root,'Preview.svelte'),'utf8')
  const report={response:source.response,modelCredit:false,training:false}
  for(const [label,input] of [['original',original],['human',fixed]]){
    const info={hash:hash(input),runs:{}}
    const script=await bundle(input,info,true)
    if(label==='human')assert.deepEqual(info.warnings,[])
    for(const e of ['chromium','webkit','firefox']){
      const browser=await dep('playwright')[e].launch({headless:true})
      try {
        const r=await exercise(browser,script)
        info.runs[e]=r
        console.log(label,e,JSON.stringify(r))
        if(label==='human')assert(r.started&&Object.values(r.results).every(v=>v===true)&&!r.errors.length)
        else assert.equal(r.calls,0)
      }finally{await browser.close()}
    }
    report[label]=info
  }
  fs.writeFileSync(path.join(root,'replay.json'),JSON.stringify(report,null,2)+'\n')
}
main().catch(e=>{console.error(e);process.exitCode=1})
