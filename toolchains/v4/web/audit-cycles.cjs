// Independent browser checks on the 16 additional review exercises.
const {chromium}=require('playwright')
const fs=require('node:fs'),assert=require('node:assert/strict')
const {pathToFileURL}=require('node:url')
const dir=process.argv[2]
async function test(){
 const browser=await chromium.launch({chromiumSandbox:true})
 const errors=[]
 try {
  async function run(name,motion){
   const page=await browser.newPage({offline:true,viewport:{width:motion?1280:320,height:930},reducedMotion:motion?'no-preference':'reduce'})
   page.on('pageerror',e=>errors.push(String(e)))
   await page.goto(pathToFileURL(dir+'/'+name+'.html').href)
   return page.evaluate(async motion=>{
    const results=[]
    for(const [i,m] of window.plan.entries()){
     await window.openStudy(i)
     const root=document.querySelector('main')
     const el=root.querySelector('svg')
     const initial=el.innerHTML, values=[]
     const overflow=document.documentElement.scrollWidth>innerWidth
     const seen=new Set([initial])
     const watcher=new MutationObserver(()=>{if(seen.size<4)seen.add(el.innerHTML)})
     watcher.observe(el,{subtree:true,childList:true,attributes:true})
     const paint=()=>new Promise(resolve=>requestAnimationFrame(resolve))
     for(const value of (motion?m.steps.slice(0,1):m.steps)){
       const input=root.querySelector('input,select')
       if(input){
        input.value=String(value)
        input.dispatchEvent(new Event(m.control===2?'change':'input',{bubbles:true}))
       }else if(m.control===3)root.querySelectorAll('button')[1].click()
       else Array.from(root.querySelectorAll('button')).find(b=>b.textContent.trim()===value+'%').click()
       if(motion){await new Promise(resolve=>setTimeout(resolve,340));await paint();await paint()}
       else await Promise.resolve()
       const read=parseFloat(root.querySelector('output').textContent)
       if(!Number.isFinite(read)||/Infinity|NaN/.test(el.innerHTML))throw Error('invalid geometry '+i)
       values.push(read)
     }
     await Promise.resolve()
     watcher.disconnect()
     results.push({i,values,overflow,animated:seen.size>=3,changed:seen.size>1,match:values.every((n,j)=>n===m.expected[j]),fault:m.fault})
    }
    return results
   },motion)
  }
  const [good,bad,moving]=await Promise.all([run('field',false),run('fault',false),run('field',true)])
  assert.equal(good.length,16)
  for(const r of good)assert(r.match && r.changed && !r.overflow,JSON.stringify(r))
  for(const r of bad)assert(r.fault===4?r.overflow:r.fault===0?!r.changed:!r.match,JSON.stringify(r))
  for(const r of moving)assert(r.match && r.animated && !r.overflow,JSON.stringify(r))
  assert.deepEqual(errors,[])
  fs.writeFileSync(dir+'/rollouts.json',JSON.stringify({good,bad,moving,errors,engine:browser.version()}))
  console.log('16 moving, 16 reduced, 16 detected defects')
 } finally {await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1})

