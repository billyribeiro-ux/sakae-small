// Only trusted compilers run in Node. Candidate behavior runs in isolated browser contexts.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const web=path.resolve(__dirname,'../../toolchains/v4/web')
const mod=name=>require(path.join(web,'node_modules',name))
const esbuild=require(path.resolve(web,'../study/node_modules/.pnpm/esbuild@0.28.2/node_modules/esbuild'))
const pw=mod('playwright')
const {compile}=mod('svelte/compiler')
const pageOrigin='https://firstpass.invalid'
const assets={
  '/lib/three.module.js':'three/build/three.module.js',
  '/lib/three.core.js':'three/build/three.core.js',
  '/gsap.js':'gsap/dist/gsap.min.js'
}
const policy="default-src 'none'; script-src 'self' 'unsafe-inline'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'; object-src 'none'; frame-src 'none'; worker-src 'none'"
const hash=b=>crypto.createHash('sha256').update(b).digest('hex')
const common={name:'restricted-inputs',setup(build) {
  build.onResolve({filter:/.*/},args=>{
    if(args.importer==='Candidate.svelte.js' && !/^(three|gsap|svelte|svelte\/(internal\/client|internal\/init-operations|internal\/disclose-version|internal\/flags\/legacy|motion|transition|easing|store|animate))$/.test(args.path)){
      return {errors:[{text:'Unexpected module in candidate: '+args.path}]}
    }
  })
}}
async function makeDocument(job){
  const {source,track}=job
  if(['shipping','ts_repair'].includes(track)){
    const result=await esbuild.transform(source,{loader:'ts',format:'iife',globalName:'candidate',target:'es2022'})
    return {html:'<!doctype html><html><body><script src="/entry.js"></script></body></html>',js:result.code,warnings:result.warnings.map(v=>v.text)}
  }
  if(track==='svelte'||job.oracle.component){
    const built=compile(source,{filename:'Candidate.svelte',generate:'client',dev:false,css:'injected'})
    // Bundle from memory. The compiler entry and dependency aliases are ours.
    const result=await esbuild.build({stdin:{contents:"import {mount} from 'svelte';import App from 'candidate:component';mount(App,{target:document.body});",resolveDir:web},
      conditions:['browser','svelte'],bundle:true,platform:'browser',write:false,logLevel:'silent',plugins:[
        {name:'component',setup(build){
          build.onResolve({filter:/^candidate:component$/},()=>({path:'Candidate.svelte.js',namespace:'memory'}))
          build.onLoad({filter:/.*/,namespace:'memory'},()=>({contents:built.js.code,resolveDir:web,loader:'js'}))
        }},common]})
    return {html:'<!doctype html><html><body><script src="/entry.js"></script></body></html>',js:result.outputFiles[0].text,warnings:built.warnings.map(x=>x.code)}
  }
  const init='<script type="importmap">{"imports":{"three":"/lib/three.module.js"}}</script><script src="/gsap.js"></script>'
  const html=/<head\b[^>]*>/i.test(source)?source.replace(/<head\b[^>]*>/i,h=>h+init):init+source
  return {html,js:'',warnings:[]}
}

function instrument(){
  window.__probe={draws:0,instances:0,perspective:0,transforms:new Set(),gsap:false}
  for(const api of [window.WebGL2RenderingContext,window.WebGLRenderingContext].filter(Boolean)){
    const p=api.prototype
    const locations=new WeakMap()
    for(const key of ['drawArrays','drawElements','drawElementsInstanced','drawArraysInstanced']){
      const base=p[key]
      if(!base)continue
      p[key]=function(...args){window.__probe.draws++;if(key.endsWith("Instanced"))__probe.instances=Math.max(__probe.instances,args.at(-1));return base.apply(this,args)}
    }
    const lookup=p.getUniformLocation
    p.getUniformLocation=function(program,name){
      const loc=lookup.call(this,program,name)
      if(loc)locations.set(loc,name)
      return loc
    }
    const upload=p.uniformMatrix4fv
    p.uniformMatrix4fv=function(loc,t,data,...rest){
      const name=locations.get(loc)
      if(name==='projectionMatrix'&&Math.abs(data[11]+1)<.0005)window.__probe.perspective++
      if(name==='modelViewMatrix'&&window.__probe.transforms.size<10000)window.__probe.transforms.add(Array.from(data,n=>n.toFixed(3)).join(','))
      return upload.call(this,loc,t,data,...rest)
    }
  }
  document.addEventListener('securitypolicyviolation',e=>{if(e.violatedDirective!=='img-src')window.__probe.blocked=e.violatedDirective})
}
async function check(job,doc,browser,name,width,reduced){
  const {id,track,oracle:o}=job
  const context=await browser.newContext({viewport:{width,height:820},reducedMotion:reduced?'reduce':'no-preference',serviceWorkers:'block',acceptDownloads:false})
  const page=await context.newPage()
  page.setDefaultTimeout(2100)
  const issues=[],network=[],errors=[],frames={}
  const result={name,width,reduced,issues,errors,network,frames}
  const assert=(ok,tag)=>{if(!ok)issues.push(tag)}
  const shot=async label=>{
    const file=[id,name,width,reduced?'still':'motion',label].join('-')+'.png'
    let clip
    if(track==='3d' || track==='motion'){
      const box=await page.locator(track==='3d'?'canvas':'svg').first().boundingBox()
      if(!box || box.width<64 || box.height<64)throw Error('missing visible artwork')
      if(!result.clip)result.clip=box
      clip=result.clip
    }
    const bytes=await page.screenshot({clip,timeout:3200,animations:'allow'})
    fs.writeFileSync(path.join(job.folder,file),bytes)
    frames[label]={file,sha256:hash(bytes)}
  }
  const wait=ms=>page.waitForTimeout(ms)
  const overflow=async()=>assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'horizontal overflow')
  page.on('pageerror',e=>errors.push(e.message.slice(0,160)))
  page.on('popup',p=>p.close().catch(()=>{}))
  page.on('dialog',d=>d.dismiss().catch(()=>{}))
  await context.route('**/*',route=>{
    const u=new URL(route.request().url())
    if(u.origin===pageOrigin){
      if(u.pathname==='/')return route.fulfill({contentType:'text/html; charset=utf-8',body:doc.html,headers:{'Content-Security-Policy':policy}})
      if(u.pathname==='/entry.js')return route.fulfill({contentType:'application/javascript',body:doc.js})
      if(Object.hasOwn(assets,u.pathname))return route.fulfill({contentType:'application/javascript',path:path.join(web,'node_modules',assets[u.pathname])})
    }
    network.push(u.origin.slice(0,120))
    return route.abort()
  })
  try{
    await page.addInitScript(instrument)
    await page.goto(pageOrigin+'/',{waitUntil:'load',timeout:10000})
    if(['shipping','ts_repair'].includes(track)){
      const run=await page.evaluate('(async (m)=>{'+o.test+'})(window.candidate)')
      assert(run===true,'behavior')
      return result
    }

    const norm=s=>s.trim().replace(/\s+/g,' ')
    const insensitive=s=>new RegExp('^'+norm(s).replace(/[.*+?^${}()|[\]\\]/g,'\\$&')+'$','i')
    const button=label=>page.getByRole('button',{name:o.exact?label:insensitive(label),exact:!!o.exact})
    // Match adjacent spans using rendered text. Ignore hidden or offscreen subtrees.
    const has=label=>page.evaluate(s=>{
      const normalize=x=>x.replace(/\s+/g,' ').trim()
      const visible=e=>{
        const b=e.getBoundingClientRect()
        if(!b.width||!b.height||b.bottom<0||b.top>=innerHeight||b.right<0||b.left>=innerWidth)return false
        for(let p=e;p;p=p.parentElement){
          const c=getComputedStyle(p)
          if(c.visibility!=='visible'||c.display==='none'||Number(c.opacity)<.05)return false
        }
        return true
      }
      const content=e=>[...e.childNodes].map(t=>t.nodeType===3?t.textContent:t.nodeType===1&&visible(t)?content(t):'').join('')
      return [...document.querySelectorAll('body *')].some(e=>visible(e)&&normalize(content(e)).includes(normalize(s)))
    },label)
    const trigger=button(o.button)
    const art=track==='3d'||track==='motion'
    const active=()=>page.evaluate(()=>window.gsap.globalTimeline.getChildren().some(t=>t.isActive()))
    const audit=async state=>{
      if(name!=='chromium'||reduced)return
      if(state==='initial')await page.evaluate(fs.readFileSync(path.join(web,'node_modules/axe-core/axe.min.js'),'utf8'))
      const info=await page.evaluate(async()=> {
        const cfg={runOnly:{type:'rule',values:['button-name','aria-valid-attr-value','color-contrast','label','image-alt','aria-required-attr']}}
        const {violations}=await axe.run(document,cfg)
        return violations.map(v=>({rule:v.id,nodes:v.nodes.map(n=>({target:n.target,ratio:n.any[0]?.data?.contrastRatio}))}))
      })
      ;(result.audits??={})[state]=info
      for(const v of info)assert(false,state+' '+v.rule)
    }
    const gl=()=>page.evaluate(()=>({draws:__probe.draws,instances:__probe.instances,matrices:__probe.transforms.size,perspective:__probe.perspective}))
    await wait(track==='3d'?420:120)
    await shot('initial')
    assert(await page.getByRole('heading',{level:1,name:o.title,exact:true}).isVisible(),'heading')
    await overflow()
    if(!await trigger.isVisible()){issues.push('control missing');return result}
    assert(await trigger.evaluate(el=>el.tagName==='BUTTON'&&el.tabIndex>=0),'native control')
    assert(!await has(o.output),'endpoint visible initially')
    if(o.initial)assert(await has(o.initial),'initial value')
    await audit('initial')
    if(track==='3d'){
      result.start=await gl()
      assert(result.start.draws>0&&result.start.perspective>0&&(result.start.matrices>=3||result.start.instances>=3),'perspective draw')
      await wait(100)
      assert((await gl()).draws===result.start.draws,'idle draw')
    }
    await trigger.focus()
    assert(await trigger.evaluate(el=>el===document.activeElement),'focus')
    await page.keyboard.press('Enter')
    if(art){
      if(reduced){
        await wait(80)
        assert(await has(o.output),'reduced endpoint')
        assert(!await active(),'reduced tween')
        await shot('early')
      }else{
        await wait(165)
        assert(await active(),'live GSAP tween')
        if(o.atEnd)assert(!await has(o.output),'early announcement')
        await shot('mid')
      }
      await wait(800)
      assert(await has(o.output),'activation')
      assert(!await active(),'unfinished tween')
      await shot('end')
      await overflow()
      await audit('end')
      if(track==='3d'){
        result.end=await gl()
        assert(result.end.draws>result.start.draws,'no redraw')
        await wait(110)
        assert((await gl()).draws===result.end.draws,'idle draw')
      }
      await trigger.click()
      if(!reduced){
        await wait(220)
        assert(await active(),'reverse tween')
        await shot('returning')
        await trigger.click()
        await wait(940)
        assert(await has(o.output),'interruption state')
        await shot('recovered')
        await trigger.click()
      }
      await wait(reduced?125:920)
      assert(!await has(o.output),'return state')
      await shot('back')
    }else if(track==='layout'){
      const modal=page.getByRole('dialog',{name:/\S+/})
      await wait(245)
      assert(await modal.isVisible()&&await has(o.output),'named modal')
      if(!await modal.isVisible())return result
      assert(await modal.evaluate(el=>el.contains(document.activeElement)),'dialog focus')
      for(const d of o.details)assert((await modal.innerText()).includes(d),'dialog content')
      await shot('end')
      await audit('open')
      await page.keyboard.press('Escape')
      await wait(285)
      assert(!await modal.isVisible()&&!await has(o.output),'dismiss')
      assert(await trigger.evaluate(el=>document.activeElement===el),'focus restoration')
      await page.keyboard.press('Space')
      await wait(240)
      assert(await modal.isVisible(),'reopen')
    }else{
      await wait(160)
      assert(await has(o.output),'update')
      await shot('end')
      await audit('updated')
      if(o.undo){
        assert(await page.locator('[aria-live]:not([aria-live="off"]),[role="status"],output').filter({hasText:o.output}).count()>0,'live status')
        const undo=button(o.undo)
        await undo.click()
        assert(await trigger.isVisible()&&await has(o.initial),'cancellation')
        if(o.bounds){
          for(const [control,n,text] of [[undo,3,o.bounds[0]],[trigger,9,o.bounds[1]]]){
            for(let i=0;i<n&&await control.isEnabled();i++)await control.click()
            assert(await has(text),'boundary '+text)
          }
        }
      }
    }
    await overflow()
    assert(!await page.evaluate(()=>__probe.blocked),'blocked operation')
  }catch(e){issues.push(String(e.message).split('\n')[0].slice(0,160))}
  finally{await context.close()}
  return result
}
async function run(job){
  let doc
  try{doc=await makeDocument(job)}catch(e){return {compile:String(e.message).slice(0,300),runs:[]}}
  const runs=[]
  const engines=job.track==='3d'||job.quick?['chromium']:['chromium','firefox','webkit']
  for(const name of engines){
    const browser=await pw[name].launch({headless:true,args:name==='chromium'?['--enable-unsafe-swiftshader','--use-angle=swiftshader']:[]})
    try{
      for(const [width,reduced] of (job.quick?[[360,false],[360,true]]:[[360,false],[1280,false],[360,true]]))
        runs.push(await check(job,doc,browser,name,width,reduced))
    }finally{await browser.close()}
  }
  return {runs,warnings:doc.warnings}
}
run(JSON.parse(fs.readFileSync(0,'utf8'))).then(out=>process.stdout.write(JSON.stringify(out))).catch(e=>{console.error(e);process.exitCode=1})
