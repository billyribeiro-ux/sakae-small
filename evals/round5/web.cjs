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
    const button=label=>page.getByRole('button',{name:label,exact:true})
    const trigger=button(o.button)
    const has=label=>page.evaluate(s=>[...document.querySelectorAll('body *')].some(e=>{
      if(![...e.childNodes].some(t=>t.nodeType===3 && t.textContent.includes(s)))return false
      const b=e.getBoundingClientRect()
      if(!b.width||!b.height||b.bottom<0||b.top>=innerHeight||b.right<0||b.left>=innerWidth)return false
      for(let p=e;p;p=p.parentElement){
        const c=getComputedStyle(p)
        if(c.visibility!=='visible'||c.display==='none'||Number(c.opacity)<.05)return false
      }
      return true
    }),label)
    await wait(track==='3d'?550:160)
    await shot('initial')
    assert(await page.getByRole('heading',{level:1,name:o.title,exact:true}).isVisible(),'heading')
    await overflow()
    if(!await trigger.isVisible()){issues.push('control missing');return result}
    assert(await trigger.evaluate(el=>el.tagName==='BUTTON'&&el.tabIndex>=0),'native control')
    assert(!await has(o.output),'endpoint visible initially')
    if(name==='chromium'&&!reduced){
      const axe=fs.readFileSync(path.join(web,'node_modules/axe-core/axe.min.js'),'utf8')
      await page.evaluate(axe)
      result.violations=await page.evaluate(async()=>(await axe.run(document,{runOnly:{type:'rule',values:['button-name','aria-valid-attr-value','color-contrast','label','image-alt','aria-required-attr']}})).violations.map(x=>x.id))
      assert(!result.violations.length,'accessibility')
    }
    if(o.initial)assert(await has(o.initial),'initial value')
    if(id==='sorter')assert(await button('Coarse').getAttribute('aria-pressed')==='true','default selection')
    await trigger.focus()
    assert(await trigger.evaluate(el=>el===document.activeElement),'focus')
    await page.keyboard.press('Enter')
    if(track==='3d'||track==='motion'&&o.kind!=='scroll'){
      const art=page.locator(track==='3d'?'canvas':'svg').first()
      assert(await art.isVisible(),'visible artwork')
      if(reduced){
        await wait(125)
        assert(await has(o.output),'reduced endpoint')
        await shot('early')
        await wait(330)
      }else{
        await wait(95)
        await shot('mid')
        if(o.kind==='gsap')assert(await page.evaluate(()=>gsap.globalTimeline.getChildren().some(t=>t.isActive())),'live GSAP tween')
        await wait(700)
      }
      await shot('end')
      assert(await has(o.output),'activation')
      await overflow()
      if(track==='3d'){
        result.gl=await page.evaluate(()=>({draws:__probe.draws,instances:__probe.instances,matrices:__probe.transforms.size,perspective:__probe.perspective}))
        assert(result.gl.draws>0&&(result.gl.matrices>=3||result.gl.instances>=3)&&result.gl.perspective>0,'perspective draw')
      }
      await trigger.click()
      if(!reduced){
        await wait(145)
        await trigger.click()
        await wait(820)
        assert(await has(o.output),'interruption state')
        await shot('recovered')
        await trigger.click()
      }
      await wait(reduced?140:850)
      await shot('back')
      assert(!await has(o.output),'return state')
    }else if(o.kind==='scroll'){
      await wait(180)
      assert(await has(o.output),'labels')
      assert(await page.evaluate(()=>document.documentElement.scrollHeight>=innerHeight*3-1),'scroll range')
      for(const [label,n] of [['start',0],['half',.46],['end',.84],['back',0]]){
        await page.evaluate(n=>window.scrollTo({top:n*(document.documentElement.scrollHeight-innerHeight),behavior:'instant'}),n)
        await wait(350)
        const art=await page.locator('svg').first().boundingBox()
        assert(art&&art.y<820&&art.y+art.height>0,'pinned art')
        await shot(label)
      }
    }else if(track==='layout'){
      await wait(250)
      const modal=page.getByRole('dialog',{name:/\S+/})
      assert(await modal.isVisible()&&await has(o.output),'named modal')
      assert(await modal.evaluate(el=>el.contains(document.activeElement)),'dialog focus')
      for(const detail of o.details)assert((await modal.innerText()).includes(detail),'dialog content')
      await shot('end')
      await overflow()
      await page.keyboard.press('Escape')
      await wait(280)
      assert(!await modal.isVisible()&&!await has(o.output),'dismiss')
      assert(await trigger.evaluate(el=>document.activeElement===el),'focus restoration')
      await page.keyboard.press('Space')
      await wait(220)
      assert(await modal.isVisible(),'reopen')
    }else{
      await wait(160)
      assert(await has(o.output),'update')
      await shot('end')
      if(id==='magnify'){
        for(let i=0;i<4;i++)if(await trigger.isEnabled())await trigger.click()
        assert((await page.locator('output').innerText()).trim()==='Scale 175%','upper bound')
        for(let i=0;i<6;i++)if(await button('Zoom out').isEnabled())await button('Zoom out').click()
        assert((await page.locator('output').innerText()).trim()==='Scale 50%','lower bound')
      }
      if(o.undo){
        assert(await page.locator('[aria-live]:not([aria-live="off"]),[role="status"],output').filter({hasText:o.output}).count()>0,'live status')
        await button(o.undo).click()
        assert(await trigger.isVisible()&&await has(o.initial),'cancellation')
      }
      if(id==='sorter'){
        for(const [key,n] of [['Grain',38],['Coarse',16],['Fine',27]]){
          await button(key).click()
          assert((await page.locator('output').innerText()).trim()===key+' '+n,'count')
          assert(await page.locator('button[aria-pressed="true"]').count()===1&&await button(key).getAttribute('aria-pressed')==='true','selection')
        }
      }
    }
    await overflow()
    assert(!await page.evaluate(()=>__probe.blocked),'blocked operation')
  }catch(e){issues.push(String(e.message).split('\n')[0].slice(0,190))}
  finally{await context.close()}
  return result
}

async function run(job){
  let doc
  try{doc=await makeDocument(job)}catch(e){return {compile:String(e.message).slice(0,320),runs:[]}}
  const runs=[],plain=['shipping','ts_repair'].includes(job.track)
  for(const name of plain||job.track==='3d'?['chromium']:['chromium','firefox','webkit']){
    const browser=await pw[name].launch({headless:true,args:name==='chromium'?['--enable-unsafe-swiftshader','--use-angle=swiftshader']:[]})
    try{
      const scenarios=plain?[[1280,false]]:[[360,false],[1280,false],[360,true]]
      for(const [w,r] of scenarios)runs.push(await check(job,doc,browser,name,w,r))
    }finally{await browser.close()}
  }
  return {runs,warnings:doc.warnings}
}
run(JSON.parse(fs.readFileSync(0,'utf8'))).then(out=>process.stdout.write(JSON.stringify(out))).catch(e=>{console.error(e);process.exitCode=1})

