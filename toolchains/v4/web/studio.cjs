const {chromium}=require('playwright')
const {pathToFileURL}=require('node:url')
const assert=require('node:assert/strict')
const [file,dir]=process.argv.slice(2)
async function run(){
 const browser=await chromium.launch()
 try {
   const errors=[]
   const page=await browser.newPage({viewport:{width:320,height:760},reducedMotion:'reduce'})
   page.on('pageerror',e=>errors.push(e.message))
   await page.goto(pathToFileURL(file).href)
   await page.waitForFunction(()=>window.show)
   const results=await page.evaluate(async()=>{
     const rows=[]
     window.operate=async(kind,n)=>{
       const input=document.querySelector('input,select')
       if(input){
         input.value=String(n)
         input.dispatchEvent(new Event(kind===2?'change':'input',{bubbles:true}))
       }else if(kind===3){
         document.querySelectorAll('button')[1].click()
       }else{
         Array.from(document.querySelectorAll('button')).find(b=>b.textContent.trim()===n+'%').click()
       }
       await window.flush()
     }
     for(const s of window.specs){
       await window.show(s.key)
       const el=document.querySelector('svg')
       const initial=el.innerHTML
       const flags=[]
       if(document.documentElement.scrollWidth>innerWidth) flags.push('overflow')
       if(!initial || /NaN|Infinity/.test(initial))throw Error(s.key+' geometry')
       const values=[]
       let mismatch=false,changed=false
       for(const n of s.kind===3?[50,75,100]:[63,0,100]){
         await window.operate(s.kind,n)
         const read=parseFloat(document.querySelector('output').innerText)
         values.push(read)
         if(!Number.isFinite(read)||read!==Math.round(100*s.map(n/100)))mismatch=true
         if(el.innerHTML!==initial)changed=true
       }
       if(mismatch)flags.push('position')
       if(!changed)flags.push('static')
       const expected=['static','position','position','position','overflow'][s.fault]
       if(s.fault<0?flags.length:!flags.includes(expected)){
         throw Error(JSON.stringify({s,flags,values,changed,expected}))
       }
       rows.push({key:s.key,values,flags,changed})
     }
     return rows
   })
   const captures=await page.evaluate(()=>window.specs.filter(s=>s.capture).map(s=>s.key))
   await page.setViewportSize({width:640,height:740})
   for(const key of captures){
     await page.evaluate(k=>window.show(k),key)
     await page.locator('section').screenshot({path:dir+'/'+key.slice(1,-4)+'.png'})
   }
   // Check that each original drawing also moves under a normal motion preference.
   await page.emulateMedia({reducedMotion:'no-preference'})
   const moving=await page.evaluate(async()=>{
     let count=0
     for(const s of window.specs.filter(s=>s.key.endsWith('_0good'))){
       await window.show(s.key)
       const el=document.querySelector('svg')
       const seen=new Set([el.innerHTML])
       await window.operate(s.kind,100)
       for(let i=0;i<5;i++){
         await new Promise(requestAnimationFrame)
         seen.add(el.innerHTML)
       }
       if(seen.size<3)throw Error('no motion '+s.key)
       count++
     }
     return count
   })
   assert.equal(moving,20)
   assert.deepEqual(errors,[])
   console.log(JSON.stringify({chromium:browser.version(),correct:results.filter(r=>r.flags.length===0).length,
            detected:results.filter(r=>r.flags.length).length,captures:captures.length,moving,results}))
 }finally{await browser.close()}
}
run().catch(e=>{console.error(e);process.exitCode=1})
