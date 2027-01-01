const {chromium}=require('playwright')
const {pathToFileURL}=require('node:url')
const {createHash}=require('node:crypto')
const fs=require('node:fs')
const assert=require('node:assert/strict')
const dir=process.argv[2]
const hash=x=>createHash('sha256').update(x).digest('hex')
async function run(){
 const browser=await chromium.launch({chromiumSandbox:true})
 try{
  const errors=[]
  const tabs=await Promise.all([[1280,false,'field'],[320,true,'field'],[320,true,'fault']].map(async([width,reduced,name])=>{
    const p=await browser.newPage({viewport:{width,height:900},offline:true,reducedMotion:reduced?'reduce':'no-preference'})
    p.on('pageerror',e=>errors.push(String(e)))
    await p.goto(pathToFileURL(dir+'/'+name+'.html').href)
    return p
  }))
  async function state(p,i,reduced,fault){
    const v=await p.evaluate(async({i,reduced,fault})=>{
      await window.openStudy(i)
      const root=document.querySelector('main')
      const sel=s=>root.querySelector(s)
      const svg=sel('svg')
      const frame=()=>svg.innerHTML
      const old=frame()
      const seen=new Set([old])
      const observer=new MutationObserver(()=>{if(seen.size<5)seen.add(frame())})
      observer.observe(svg,{attributes:true,subtree:true,childList:true})
      const {target,action,genre}=window.plan[i]
      const input=sel('input,select')
      const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))
      if(action==='select'){
        assertSelection(input,'25','Proof')
        function assertSelection(s,value,label){
          if(s.value!==value||s.selectedOptions[0]?.text!==label)throw Error('missing stage '+i+' '+label)
        }
        input.value=String(target)
        input.dispatchEvent(new Event('change',{bubbles:true}))
      }else if(action==='check'){input.click()}
      else if(['range','form','square'].includes(action)){
        input.valueAsNumber=action==='square'?Math.sqrt(target):target
        input.dispatchEvent(new Event('input',{bubbles:true}))
        if(action==='form')sel('form').requestSubmit()
      }else [...root.querySelectorAll('button')].at(action==='last'?-1:0).click()
      // Sample a real paint after the 320ms clock. Timers can fire while a RAF
      // callback is still queued under CPU load. Keep the stable-frame and oracle checks.
      const paint=()=>new Promise(resolve=>requestAnimationFrame(resolve))
      const start=performance.now()
      await wait(reduced?32:340)
      await paint()
      await paint()
      if(performance.now()-start>1200)throw Error('late frame '+i)
      const settled=frame()
      if(action==='select'&&(input.value!==String(target)||input.selectedOptions[0]?.text!=='Press'))throw Error('blank stage '+i)
      await wait(reduced?28:85)
      observer.disconnect()
      const last=frame()
      const box=svg.getBBox()
      if(sel('output').textContent!==target+'%' || settled!==last || (reduced?(fault?seen.size>2:seen.size!==2):seen.size<3) ||
         /NaN|Infinity|undefined/.test(last) || document.documentElement.scrollWidth>innerWidth ||
         svg.children.length<(genre==='mesh'?512:48)||Math.min(box.width,box.height)<8)
        throw Error(JSON.stringify({i,reduced,size:svg.children.length,box:[box.width,box.height],overflow:document.documentElement.scrollWidth,frames:seen.size,stable:settled===last}))
      return {old,last}
    },{i,reduced,fault})
    return {before:hash(v.old),end:hash(v.last)}
  }
  const plan=await tabs[0].evaluate(()=>window.plan)
  const runs=[]
  for(let i=0;i<plan.length;i++){
    const [wide,narrow,bad]=await Promise.all(tabs.map((p,k)=>state(p,i,k!==0,k===2)))
    assert.deepEqual(wide,narrow,'motion endpoints '+i)
    assert.equal(wide.before,bad.before)
    assert.notEqual(wide.end,wide.before,'silent '+i)
    assert.notEqual(wide.end,bad.end,'missed fault '+i)
    const frames=[]
    for(const [k,width] of [[0,1280],[1,320]]){
      const shot=await tabs[k].screenshot()
      frames.push(hash(shot))
      if([0,1,3,4,12,18,23,30].includes(i))fs.writeFileSync(dir+'/field-'+i+'-'+width+'.png',shot)
    }
    runs.push({index:i,...wide,mutant:bad.end,frames})
    if(i%25===0)console.log(i,plan[i].title)
  }
  assert.deepEqual(errors,[])
  assert.equal(new Set(runs.map(r=>r.end)).size,runs.length)
  fs.writeFileSync(dir+'/field.json',JSON.stringify({bundle:hash(fs.readFileSync(dir+'/field.html')),negative:hash(fs.readFileSync(dir+'/fault.html')),engine:browser.version(),runs,errors}))
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
