// Supplemental only. Never feeds grades, prompts or training data.
const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const root = path.resolve(__dirname, '../../toolchains/v4/web')
const dep = name => require(path.join(root, 'node_modules', name))
const build = require(path.resolve(root, '../study/node_modules/.pnpm/esbuild@0.28.2/node_modules/esbuild')).build
const {compile} = dep('svelte/compiler')
const {chromium} = dep('playwright')
const base = 'https://component.invalid'
const headers = {'Content-Security-Policy': "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src data:; object-src 'none'; worker-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'"}
const allowed = /^(?:svelte|gsap|three|lenis)(?:\/[A-Za-z0-9_-]+(?:\.js)?)*$/

async function bundle(source, record, lifecycle=false) {
  const output = compile(source, {filename:'Proposal.svelte', generate:'client', css:'injected', dev:false})
  record.compiled = true
  record.warnings = output.warnings.map(w => w.code)
  const result = await build({
    stdin:{contents:lifecycle?
      "import { mount, unmount } from 'svelte'; import Component from 'proposal'; const app=mount(Component,{target:document.body}); window.removeSubject=()=>unmount(app);" :
      "import { mount } from 'svelte'; import Component from 'proposal'; mount(Component, {target:document.body});", resolveDir:root},
    bundle:true, platform:'browser', conditions:['svelte','browser'], write:false, logLevel:'silent',
    plugins:[{name:'component', setup(builder){
      builder.onResolve({filter:/^proposal$/}, args=>args.importer==='<stdin>'?{path:'Proposal.svelte',namespace:'proposal'}:null)
      builder.onLoad({filter:/.*/,namespace:'proposal'},()=>({contents:output.js.code,resolveDir:root,loader:'js'}))
      builder.onResolve({filter:/.*/,namespace:'proposal'},args=>{
        if(!allowed.test(args.path)) return {errors:[{text:'Not a standalone browser import: '+args.path}]}
      })
    }}]
  })
  record.bundled = true
  return result.outputFiles[0].text
}

async function probe(browser,js,folder,id,width,still) {
  const context=await browser.newContext({viewport:{width,height:820},reducedMotion:still?'reduce':'no-preference',serviceWorkers:'block',acceptDownloads:false})
  const page=await context.newPage()
  page.setDefaultTimeout(3600)
  const report={width,reduced:still,errors:[],external:[],frames:{}}
  page.on('pageerror', e=>report.errors.push(e.message.slice(0,140)))
  page.on('popup', p=>p.close().catch(()=>{}))
  page.on('dialog', d=>d.dismiss().catch(()=>{}))
  await context.route('**/*', route=>{
    const url=route.request().url()
    if(url===base+'/')return route.fulfill({contentType:'text/html',headers,body:'<!doctype html><html><head><meta charset="utf-8"></head><body><script src="/app.js"></script></body></html>'})
    if(url===base+'/app.js')return route.fulfill({contentType:'application/javascript',body:js})
    report.external.push(new URL(url).origin.slice(0,90))
    return route.abort()
  })
  try {
    await page.goto(base+'/',{timeout:8500,waitUntil:'load'})
    await page.waitForTimeout(600)
    Object.assign(report,await page.evaluate(()=>({
      visibleText:document.body.innerText.trim().length,
      overflow:document.documentElement.scrollWidth>innerWidth+1,
      scrollHeight:document.documentElement.scrollHeight,
      controls:document.querySelectorAll('button,input,select,textarea,a[href]').length,
      canvases:document.querySelectorAll('canvas').length
    })))
    for(const position of report.scrollHeight>820?['initial','half','back']:['initial']){
      if(position!=='initial'){
        await page.evaluate(mid=>window.scrollTo({top:mid?(document.documentElement.scrollHeight-innerHeight)/2:0,behavior:'instant'}),position==='half')
        await page.waitForTimeout(450)
      }
      const file=[id,width,still?'still':'motion',position].join('-')+'.png'
      const bytes=await page.screenshot({timeout:3500})
      fs.writeFileSync(path.join(folder,file),bytes)
      report.frames[position]={file,sha256:crypto.createHash('sha256').update(bytes).digest('hex')}
    }
  }catch(e){report.errors.push(e.message.slice(0,200))}
  finally{await context.close()}
  return report
}

async function main({source,folder,id}) {
  if(!/^[\w-]+$/.test(id))throw new Error('bad output name')
  const record={compiled:false,bundled:false,runs:[]}
  let js
  try { js=await bundle(source,record) }
  catch(e){record.error=e.message.slice(0,340);return record}
  const browser=await chromium.launch({headless:true,args:['--enable-unsafe-swiftshader','--use-angle=swiftshader']})
  try {
    for(const [width,still] of [[360,false],[1280,false],[360,true]]){
      record.runs.push(await probe(browser,js,folder,id,width,still))
    }
  }finally{await browser.close()}
  return record
}
module.exports = { bundle,base,headers,dep }
if (require.main===module) main(JSON.parse(fs.readFileSync(0,'utf8'))).then(x=>process.stdout.write(JSON.stringify(x))).catch(e=>{console.error(e);process.exitCode=1})
