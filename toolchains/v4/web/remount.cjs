const fs=require('node:fs')
const path=require('node:path')
const {chromium}=require('playwright')
const dist=path.resolve('dist')
const origin='https://viewer.invalid'
async function series(browser,name,mode='normal'){
  const records=[],errors=[]
  const page=await browser.newPage({offline:true,viewport:{width:560,height:820}})
  page.on('pageerror',err=>errors.push(err.message))
  page.setDefaultTimeout(5500)
  await page.route('**/*',route=>{
    const url=new URL(route.request().url())
    const file=path.resolve(dist,'.'+(url.pathname==='/'?'/index.html':url.pathname))
    if(url.origin!==origin||!file.startsWith(dist+'/')||!fs.existsSync(file))return route.abort()
    return route.fulfill({path:file})
  })
  await page.addInitScript(mode=>{
    const proto=WebGL2RenderingContext.prototype
    const types=['Program','Shader','Buffer','VertexArray','Texture','Framebuffer','Renderbuffer']
    const state=window.tracker={created:{},outstanding:{},draws:0,released:0,lost:0}
    const contexts=new Map()
    window.settle=()=>{
      for(const [gl,refs] of contexts){
        if(!gl.isContextLost())continue
        for(const type of refs.values()){
          state.outstanding[type]--
          state.released++
        }
        state.lost++
      }
      contexts.clear()
    }
    for(const type of types){
      const seen=new WeakSet()
      state.created[type]=state.outstanding[type]=0
      const create=proto['create'+type],remove=proto['delete'+type]
      proto['create'+type]=function(...args){
        const obj=create.apply(this,args)
        if(obj){
          if(!contexts.has(this))contexts.set(this,new Map())
          contexts.get(this).set(obj,type)
          seen.add(obj);state.created[type]++;state.outstanding[type]++
        }
        return obj
      }
      proto['delete'+type]=function(obj){
        if(seen.delete(obj)){contexts.get(this)?.delete(obj);state.outstanding[type]--}
        return remove.call(this,obj)
      }
    }
    for(const op of ['drawElements','drawArrays','drawElementsInstanced','drawArraysInstanced']){
      const orig=proto[op]
      proto[op]=function(...args){state.draws++;return orig.apply(this,args)}
    }
    if(mode==='unavailable'){
      const context=HTMLCanvasElement.prototype.getContext
      HTMLCanvasElement.prototype.getContext=function(...args){return args[0]==='webgl2'?null:context.apply(this,args)}
    }
    if(mode==='shader'){
      const source=proto.shaderSource
      proto.shaderSource=function(shader){source.call(this,shader,'invalid fixture')}
    }
  },mode)
  await page.goto(origin)
  await page.waitForFunction(()=>typeof window.startCase==='function')
  for(let iteration=0;iteration<(mode==='normal'?5:1);iteration++){
    const start=await page.evaluate(()=>window.tracker)
    await page.evaluate(name=>window.startCase(name),name)
    if(mode==='normal')await page.waitForFunction(n=>window.tracker.draws>n,start.draws)
    else await page.waitForFunction(()=>document.querySelectorAll('svg circle').length===432||
      [...document.images].some(i=>i.checkVisibility()&&i.naturalWidth>0))
    await page.waitForTimeout(130)
    const fallback=await page.evaluate(()=>document.querySelectorAll('svg circle').length===432||
      [...document.images].some(i=>i.checkVisibility()&&i.naturalWidth>0))
    await page.evaluate(()=>window.endCase())
    const end=await page.evaluate(()=>window.tracker.draws)
    await page.waitForTimeout(180)
    await page.evaluate(()=>window.settle())
    const after=await page.evaluate(()=>({...window.tracker,children:document.querySelector('main').children.length}))
    const created=Object.fromEntries(Object.keys(start.created).map(k=>[k,after.created[k]-start.created[k]]))
    records.push({name,mode,iteration,created,draws:end-start.draws,late:after.draws-end,errors:errors.slice(),
      contextReleased:after.lost-start.lost,objectsAtLoss:after.released-start.released,outstanding:after.outstanding,children:after.children,fallback})
  }
  await page.close()
  return records
}
async function main(){
  const browser=await chromium.launch({chromiumSandbox:true})
  try{
    const records=[]
    for(const name of ['Reef','Orbit','Mineral'])records.push(...await series(browser,name))
    for(const name of ['Reef','Orbit'])records.push(...await series(browser,name,'unavailable'))
    records.push(...await series(browser,'Orbit','shader'))
    console.log(JSON.stringify({version:browser.version(),records}))
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

