// Build once, isolate every mount. Model modules are never loaded by Node.
const fs=require('node:fs')
const {compile}=require('svelte/compiler')
const { chromium }=require('playwright')
const {packages,items,graphics}=JSON.parse(fs.readFileSync(0,'utf8'))
const libraries=fs.readFileSync(process.argv[2],'utf8')
const host='https://fixture.invalid/'
const paths=Object.fromEntries(packages.map((p,i)=>[p,'/dep'+i]))
const doc='<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width, initial-scale=1"><style>body{margin:0}</style></head><body><main id="fixture"></main></body></html>'
const policy="default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; frame-src 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"
async function check(browser,source,width,reduced,reference) {
  const ctx=await browser.newContext({viewport:{width,height:810},reducedMotion:reduced?'reduce':'no-preference',
        serviceWorkers:'block',acceptDownloads:false,offline:true})
  const page=await ctx.newPage()
  const errors=[],denied=[]
  const active=()=>page.evaluate(()=>{
    const api=globalThis.registry
    return {triggers:api['gsap/ScrollTrigger'].ScrollTrigger.getAll().length,
            tweens:api.gsap.gsap.globalTimeline.getChildren(true,true,true).filter(t=>t.isActive()).length,
            dom:document.getAnimations().filter(a=>a.playState==='running').length}
  })
  const log=e=>errors.push(String(e.message||e).slice(0,180))
  page.on('pageerror',log)
  page.setDefaultTimeout(3500)
  const payload=new Map([['',doc],['libs.js',libraries],['answer.js',source]])
  await ctx.route('**/*',route=>{
    const url=route.request().url(), key=url.slice(host.length)
    if(!url.startsWith(host)||!payload.has(key)){
      denied.push(url.startsWith(host)?key.slice(0,60):'external')
      return route.abort()
    }
    return route.fulfill({contentType:key?'text/javascript':'text/html',headers:{'Content-Security-Policy':policy},body:payload.get(key)})
  })
  let state={}
  try{
    await page.goto(host)
    await page.addScriptTag({url:'/libs.js',type:'module'})
    await page.waitForFunction(()=>!!globalThis.registry)
    const keys=await page.evaluate(()=>Object.fromEntries(Object.entries(globalThis.registry).map(([name,obj])=>[name,Object.keys(obj)])))
    for(const name of packages){
      const shim=keys[name].filter(k=>/^[$a-zA-Z_][$\w]*$/.test(k)).map((k,i)=>
        'const e'+i+'=globalThis.registry['+JSON.stringify(name)+']['+JSON.stringify(k)+'];export {e'+i+' as '+k+'};')
      payload.set(paths[name].slice(1),shim.join('\n'))
    }
    if(graphics)await page.evaluate(()=>{
      const glStats={requested:[],available:[],compileFailures:[],linkFailures:[],draws:0,validDraws:0,pixelVariation:false}
      globalThis.glStats=glStats
      const get=HTMLCanvasElement.prototype.getContext
      HTMLCanvasElement.prototype.getContext=function(type,...args){
        const result=get.call(this,type,...args)
        glStats.requested.push(type)
        if(result)glStats.available.push(type)
        return result
      }
      for(const gl of [WebGLRenderingContext.prototype,WebGL2RenderingContext.prototype]){
        for(const method of ['compileShader','linkProgram','drawArrays','drawElements']){
          const fn=gl[method]
          gl[method]=function(...args){
            const value=fn.apply(this,args)
            if(method==='compileShader'&&!this.getShaderParameter(args[0],this.COMPILE_STATUS))
              glStats.compileFailures.push(this.getShaderInfoLog(args[0])?.slice(0,200))
            if(method==='linkProgram'&&!this.getProgramParameter(args[0],this.LINK_STATUS))
              glStats.linkFailures.push(this.getProgramInfoLog(args[0])?.slice(0,200))
            if(method.startsWith('draw')){
              glStats.draws++
              const program=this.getParameter(this.CURRENT_PROGRAM)
              if(program&&this.getProgramParameter(program,this.LINK_STATUS)&&this.getError()===this.NO_ERROR){
                glStats.validDraws++
                const w=this.drawingBufferWidth,h=this.drawingBufferHeight
                if(!glStats.pixelVariation&&glStats.validDraws<=2&&w*h<=4000000){
                  const pixels=new Uint8Array(4*w*h)
                  this.readPixels(0,0,w,h,this.RGBA,this.UNSIGNED_BYTE,pixels)
                  glStats.pixelVariation=pixels.some((v,i)=>v!==pixels[i%4])
                }
              }
            }
            return value
          }
        }
      }
    })
    state.baseline=await active()
    await page.evaluate(async()=>{
      const component=await import('/answer.js')
      const {mount,unmount,flushSync}=globalThis.registry.svelte
      const target=document.getElementById('fixture')
      const mounted=mount(component.default,{target})
      flushSync()
      globalThis.disposeFixture=()=>unmount(mounted)
    })
    await page.waitForTimeout(110)
    const measure=()=>page.evaluate(()=>{
      const el=document.getElementById('fixture')
      const visible=[...el.querySelectorAll('*')].filter(n=>n.checkVisibility({opacityProperty:true,visibilityProperty:true})&&n.getBoundingClientRect().width>0&&n.getBoundingClientRect().height>0)
      return {elements:visible.length,text:el.innerText.trim().length,overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth),
        animations:document.getAnimations().length,buttons:el.querySelectorAll('button').length}
    })
    if(graphics){
      await page.waitForFunction(reduced=>reduced?
        [...document.images].some(i=>i.complete&&i.naturalWidth>0&&i.checkVisibility()):
        (globalThis.glStats.validDraws>0&&[...document.querySelectorAll('canvas')].some(c=>c.checkVisibility())),reduced,{timeout:2500}).catch(e=>{if(e.name!=='TimeoutError')throw e})
    }
    if(graphics)state.graphics=await page.evaluate(()=>({...globalThis.glStats,
      visibleCanvas:[...document.querySelectorAll('canvas')].some(c=>c.getBoundingClientRect().width>0&&c.getBoundingClientRect().height>0&&c.checkVisibility({opacityProperty:true,visibilityProperty:true})),
      poster:[...document.images].some(i=>i.complete&&i.naturalWidth>0&&i.getBoundingClientRect().width>0&&i.getBoundingClientRect().height>0&&i.checkVisibility({opacityProperty:true,visibilityProperty:true}))}))
    if(reference){
      await page.waitForTimeout(320)
      await page.locator('figure').screenshot({path:process.argv[3]+'.'+width+'.'+reduced+'.png',animations:'allow'})
    }
    state.before=await measure()
    state.resources=await active()
    await page.evaluate(()=>scrollTo(0,document.documentElement.scrollHeight))
    const control=page.locator('#fixture button:visible:not([disabled])').first()
    state.clicked=false
    if(await control.count()){
      await control.click({timeout:1100})
      state.clicked=true
    }
    await page.waitForTimeout(180)
    state.after=await measure()
    if(reference&&!reduced){
      const count=async()=>page.evaluate(()=>globalThis.glStats.draws)
      const held=await count()
      await page.waitForTimeout(170)
      if(await count()!==held)throw Error('Pause did not stop WebGL draws')
      await page.getByRole('button',{name:'Resume'}).click()
      await page.waitForFunction(n=>globalThis.glStats.draws>n,held)
      await page.emulateMedia({reducedMotion:'reduce'})
      await page.waitForFunction(()=>document.images[0].checkVisibility()&&document.images[0].naturalWidth>0)
      const stopped=await count()
      await page.waitForTimeout(130)
      if(await count()!==stopped)throw Error('WebGL continued in reduced mode')
      await page.emulateMedia({reducedMotion:'no-preference'})
      await page.waitForFunction(n=>globalThis.glStats.draws>n,stopped)
      state.pauseResumeAndPreferenceChange=true
    }
    state.onAction=await active()
    await page.evaluate(async()=>{await globalThis.disposeFixture()})
    await page.waitForTimeout(50)
    state.cleanup=await active()
    state.empty=await page.locator('#fixture > *').count()===0
  }catch(e){log(e)}
  finally{await ctx.close()}
  const leaks=state.cleanup?Object.keys(state.cleanup).filter(k=>state.cleanup[k]>state.baseline[k]):[]
  const reducedActivity=!!(reduced&&state.onAction&&[state.resources,state.onAction].some(a=>
    a.tweens>state.baseline.tweens||a.dom>state.baseline.dom))
  const ok=!!(!leaks.length&&!reducedActivity&&state.empty&&state.before?.elements&&state.after?.elements&&
    !state.before.overflow&&!state.after.overflow&&!errors.length&&!denied.length)
  return {width,reduced,ok,leaks,reducedActivity,...state,errors:errors.slice(0,3),denied:denied.slice(0,3)}
}
async function run(){
  const browser=await chromium.launch({chromiumSandbox:true})
  const rows=[]
  try{
    const controls=[
      {stage:'control',id:'ok',content:'<script>let n = $state(0)</script><button onclick={()=>n++}>{n}</button>'},
      {stage:'control',id:'overflow',content:'<h1 style="width:2500px">Overflow</h1>'},
      {stage:'control',id:'broken',content:'<button onclick={()=>{throw Error("broken")}}>Activate</button>'},
      {stage:'control',id:'compile',content:'{#if true}<h2>Invalid</h2>'},
      {stage:'control',id:'invalid_import',content:'<script>import { nonexistent } from "gsap"</script><h1>{nonexistent}</h1>'},
      {stage:'control',id:'motion',content:'<style>p{animation:slide 8s infinite}@keyframes slide{to{opacity:0.5}}</style><p>Always animated</p>'}
    ]
    if(graphics)controls.push({stage:'control',id:'webgl',content:String.raw`
<script>
  let canvas=$state()
  $effect(()=>{
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const g=canvas.getContext('webgl2')
    const p=g.createProgram()
    for(const [type,code] of [[g.VERTEX_SHADER,'#version 300 es\nvoid main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0.,1.);}'],
      [g.FRAGMENT_SHADER,'#version 300 es\nprecision highp float;out vec4 c;void main(){c=vec4(gl_FragCoord.xy/300.,0.,1.);}']]){
      const s=g.createShader(type)
      g.shaderSource(s,code)
      g.compileShader(s)
      g.attachShader(p,s)
      g.deleteShader(s)
    }
    g.linkProgram(p)
    g.useProgram(p)
    g.drawArrays(g.TRIANGLES,0,3)
    return ()=>g.deleteProgram(p)
  })
</script>
<canvas bind:this={canvas}></canvas>
<img width="150" height="100" alt="Poster" src="data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'%20width='150'%20height='100'%3E%3Crect%20width='150'%20height='100'%20fill='teal'/%3E%3C/svg%3E" />
<style>img{display:none}@media(prefers-reduced-motion:reduce){img{display:block}canvas{display:none}}</style>`})
    for(const {stage,id,content,response} of [...controls,...items]){
      const result={stage,id,response,views:[]}
      rows.push(result)
      if(!content){result.status='no_complete_component';continue}
      let moduleText
      try{
        const out=compile(content,{runes:true,generate:'client',css:'injected',experimental:{async:true}})
        result.warnings=out.warnings.map(w=>w.code)
        moduleText=out.js.code
      }catch(e){result.status='compile_failed'; result.error=e.code;continue}
      // Block dynamic loading. Link only the statically provisioned library modules.
      if(/\b(?:import\s*\(|eval\s*\(|new\s+(?:Function|Worker)|while\s*\(\s*(?:1|true)\s*\)|for\s*\(\s*;\s*;|location\s*=|window\.open|fetch\s*\(|XMLHttpRequest|WebSocket|innerHTML\s*=)/.test(moduleText)){
        result.status='unsupported_source';continue
      }
      const missing=[]
      moduleText=moduleText.replace(/(^import\s+(?:[^\n;]+?\s+from\s+)?)(["'])([^"'\n]+)\2/gm,(s,start,q,p)=>{
        if(!Object.hasOwn(paths,p)){missing.push(p);return s}
        return start+q+paths[p]+q
      })
      if(missing.length){result.status='unsupported_import';result.missing=missing;continue}
      result.views=await Promise.all([1440,390].flatMap(w=>[false,true].map(m=>check(browser,moduleText,w,m,stage==='orbit'))))
      result.status=result.views.every(v=>v.ok)?'smoke_pass':'smoke_failed'
      console.log(stage,id,result.status,result.views[0].errors[0]||'')
    }
  } finally{await browser.close()}
  const [ok,overflow,broken,compileFail,missing,motion]=rows
  if(ok.status!=='smoke_pass'||!ok.views.every(v=>v.clicked)||!overflow.views.every(v=>v.after.overflow>0)
    ||!broken.views.every(v=>v.errors.some(e=>e.includes('broken')))||compileFail.status!=='compile_failed'
    ||!missing.views.every(v=>v.errors.some(e=>e.includes('nonexistent')))||!motion.views.every(v=>v.ok!==v.reduced))
      throw Error('Browser controls failed: '+JSON.stringify(rows.slice(0,6).map(r=>[r.status,r.views[0]?.errors])))
  if(graphics&&!(rows[6].views.length===4&&rows[6].views.every(v=>v.ok&&(v.reduced?(v.graphics?.poster&&!v.graphics.draws):v.graphics?.pixelVariation))))
    throw Error('WebGL positive control failed '+JSON.stringify(rows[6]))
  fs.writeFileSync(process.argv[3],JSON.stringify({chromium:browser.version(),rows},null,2)+'\n')
}
run().catch(e=>{console.error(e);process.exitCode=1})
