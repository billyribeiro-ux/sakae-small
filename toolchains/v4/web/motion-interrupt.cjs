// Rapid input and navigation. Compare final geometry, check cleanup and keyboard reachability.
const fs=require('node:fs'),assert=require('node:assert/strict')
const {chromium}=require('playwright')
const {pathToFileURL}=require('node:url')
const {createHash}=require('node:crypto')
const dir=process.argv[2]
async function main(){
 const browser=await chromium.launch({chromiumSandbox:true})
 try{
  const {runs}=JSON.parse(fs.readFileSync(dir+'/field.json'))
  const errors=[],results=[]
  const page=await browser.newPage({offline:true,viewport:{width:768,height:1024}})
  page.on('pageerror',e=>errors.push(String(e)))
  await page.goto(pathToFileURL(dir+'/field.html').href)
  const tasks=await page.evaluate(()=>window.plan)
  for(const [i,task] of tasks.entries()){
   const data=await page.evaluate(async i=>{
    await window.openStudy(i)
    const root=document.querySelector('main')
    const svg=root.querySelector('svg')
    const trigger=root.querySelector('button,input,select')
    trigger.focus()
    if(document.activeElement!==trigger)throw Error('not focusable '+i)
    const {action,target}=window.plan[i]
    const wait=n=>new Promise(resolve=>setTimeout(resolve,n))
    const input=root.querySelector('input')
    if(['range','square','form'].includes(action)){
     function go(v){
      input.valueAsNumber=v
      input.dispatchEvent(new Event('input',{bubbles:true}))
      if(action==='form')root.querySelector('form').requestSubmit()
     }
     go(0)
     await wait(70)
     go(action==='square'?Math.sqrt(target):target)
     await wait(360)
     await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))
     return {end:svg.innerHTML,output:root.querySelector('output').textContent,overflow:document.documentElement.scrollWidth>innerWidth}
    }
    if(action==='select'){
     trigger.value=String(target)
     trigger.dispatchEvent(new Event('change',{bubbles:true}))
    }else if(action==='check')input.click()
    else root.querySelectorAll('button')[action==='last'?root.querySelectorAll('button').length-1:0].click()
    await wait(45)
    const overflow=document.documentElement.scrollWidth>innerWidth
    await window.openStudy(i)
    const old=svg.innerHTML
    await wait(52)
    return {restored:root.querySelector('svg').innerHTML,stopped:old===svg.innerHTML,overflow}
   },i)
   const hash=s=>createHash('sha256').update(s).digest('hex')
   assert(!data.overflow,'overflow '+i)
   if(data.end){
     assert.equal(data.output,task.target+'%')
     assert.equal(hash(data.end),runs[i].end,'interrupt '+i)
     results.push('interrupted')
   }else{
     assert(data.stopped,'stale writes '+i)
     assert.equal(hash(data.restored),runs[i].before,'remount '+i)
     results.push('remounted')
   }
  }
  assert.deepEqual(errors,[])
  const summary={focus:results.length,interrupted:results.filter(s=>s==='interrupted').length,remounted:results.filter(s=>s==='remounted').length,errors}
  fs.writeFileSync(dir+'/interrupt.json',JSON.stringify(summary))
  console.log(summary)
 }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1})

