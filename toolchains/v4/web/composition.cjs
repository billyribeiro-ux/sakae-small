// Measure settled hit areas, clipping and control grouping in the actual compiled components.
const {chromium,firefox,webkit}=require('playwright')
const {pathToFileURL}=require('node:url')
const fs=require('node:fs')
const assert=require('node:assert/strict')
const [scenes,panels,output,mode,engine='chromium']=process.argv.slice(2)
async function verify(){
 const driver={chromium,firefox,webkit}[engine]
 const browser=await driver.launch(driver===chromium?{chromiumSandbox:true}:{})
 const report={engine:browser.version(),cases:0,errors:[],runs:[]}
 try{
  for(const [type,file,count] of [['scenes',scenes,215],['panels',panels,54]]){
   const tab=await browser.newPage({offline:true,reducedMotion:'reduce'})
   tab.on('pageerror',e=>report.errors.push(String(e)))
   await tab.goto(pathToFileURL(file).href)
   for(const [width,font] of [[320,16],[390,16],[768,16],[900,16],[1440,16],[320,20],[900,20]]){
    await tab.setViewportSize({width,height:900})
    const result=await tab.evaluate(async({font,type})=>{
     document.documentElement.style.fontSize=font+'px'
     await document.fonts.ready
     const problems={}
     for(const i of window.plan.keys()){
      await window.openStudy(i)
      const root=document.querySelector('main')
      const controls=[...root.querySelectorAll('button,select,input')]
      const boxes=controls.map(el=>(el.type==='checkbox'?el.closest('label'):el).getBoundingClientRect())
      const bad=k=>(problems[k]??=[]).push(i)
      if(controls.some(el=>el.tagName==='SELECT'&&!el.selectedOptions[0]?.text.trim()))bad('emptySelect')
      if(!boxes.length||boxes.some(b=>b.width<43.99||b.height<43.99))bad('small')
      if(document.documentElement.scrollWidth>innerWidth+1||boxes.some(b=>b.left<0||b.right>innerWidth+1))bad('overflow')
      if(boxes.some((a,x)=>boxes.slice(x+1).some(b=>Math.min(a.right,b.right)>Math.max(a.left,b.left)+1&&Math.min(a.bottom,b.bottom)>Math.max(a.top,b.top)+1)))bad('collision')
      if(type==='scenes'&&boxes.some(b=>Math.abs((b.top+b.bottom-boxes[0].top-boxes[0].bottom)/2)>1))bad('split')
      if(controls.some(el=>el.tagName==='BUTTON'&&el.scrollWidth>el.clientWidth+1))bad('clipped')
      if(type==='panels'&&controls.some(el=>el.type!=='checkbox'&&el.closest('label')&&(()=>{
        const range=document.createRange()
        range.selectNodeContents(el.closest('label').firstChild)
        const text=range.getBoundingClientRect(), b=el.getBoundingClientRect()
        return Math.max(b.left-text.right,b.top-text.bottom)<6
      })()))bad('inlineLabel')
     }
     return {count:window.plan.length,problems}
    },{font,type})
    assert.equal(result.count,count)
    report.cases+=count
    report.runs.push({type,width,font,...result})
    console.log(type,width,font,Object.fromEntries(Object.entries(result.problems).map(([k,v])=>[k,v.length])))
   }
   await tab.close()
  }
  fs.writeFileSync(output,JSON.stringify(report,null,2)+'\n')
  assert.deepEqual(report.errors,[])
  if(mode!=='baseline')for(const r of report.runs)assert.deepEqual(r.problems,{})
 }finally{await browser.close()}
}
verify().catch(e=>{console.error(e);process.exitCode=1})
