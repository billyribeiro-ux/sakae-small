// Compare actual responsive controls and the wrong implementation against an independent oracle.
const {chromium}=require('playwright')
const {pathToFileURL}=require('node:url')
const {createHash}=require('node:crypto')
const fs=require('node:fs')
const assert=require('node:assert/strict')
const dir=process.argv[2]
async function check(){
 const browser=await chromium.launch({chromiumSandbox:true})
 const errors=[],results=[]
 try{
  const tabs=[]
  for(const [url,width,mode] of [['field',390,'reduce'],['field',1440,'no-preference'],['fault',390,'reduce']]){
   const p=await browser.newPage({viewport:{width,height:860},offline:true,reducedMotion:mode})
   p.on('pageerror',e=>errors.push(String(e)))
   await p.goto(pathToFileURL(dir+'/'+url+'.html').href)
   tabs.push(p)
  }
  const tasks=await tabs[0].evaluate(()=>window.plan)
  for(const [i,m] of tasks.entries()){
   const run=async (p,k)=>{
    await p.evaluate(i=>window.openStudy(i),i)
    const input=p.locator('main input'),select=p.locator('main select')
    const names=()=>p.locator('main li').evaluateAll(nodes=>nodes.map(x=>x.dataset.name))
    const before=await names()
    const summary=async()=>Number((await p.locator('main output').textContent()).split('·').pop())
    const first=await summary()
    const btn=p.locator('main button').first()
    switch(m.control){
     case 'jump':await select.selectOption({index:2});break
     case 'sort':await select.selectOption('high');break
     case 'search':await input.fill(' '+m.search.toUpperCase()+' ');break
     case 'low':await input.press('Space');break
     case 'range':await input.fill(String(m.limit));break
     default:await btn.press('Enter')
    }
    const value=await names()
    const total=await summary()
    const success=JSON.stringify(value)===JSON.stringify(m.expected)&&total===m.summary
    assert.equal(success,k!==2,JSON.stringify({i,k,m,value,total}))
    const layout=await p.evaluate(()=>({
      overflow:document.documentElement.scrollWidth>innerWidth,
      incomplete:Array.from(document.querySelectorAll('main button,main select,main input:not([type=checkbox])')).some(x=>x.getBoundingClientRect().height<44),
      animated:!!document.querySelector('main li')&&getComputedStyle(document.querySelector('main li')).animationName!=='none'
    }))
    assert.deepEqual(layout,{overflow:false,incomplete:false,animated:k===1})
    if(k!==2){
      switch(m.control){
        case 'more':
          await btn.press('Enter')
          assert.equal(new Set(await names()).size,6)
          assert.deepEqual((await names()).slice(0,4),value)
          assert(await btn.isDisabled())
          break
        case 'search':
          await input.fill('no such record')
          assert.equal((await names()).length,0)
          assert.equal(await summary(),0)
          await btn.press('Enter')
          break
        case 'hold':{
          const undo=p.locator('main button').last()
          for(let j=1;j<before.length;j++){
            await btn.press('Enter')
            assert.deepEqual(await names(),before.slice(j+1))
          }
          assert(await btn.isDisabled())
          assert.equal(await summary(),0)
          for(let j=before.length-1;j>=0;j--){
            await undo.press('Enter')
            assert.deepEqual(await names(),before.slice(j))
          }
          assert(await undo.isDisabled())
          break
        }
        case 'next':
          await btn.press('Enter')
          assert.equal(new Set([...before,...value,...await names()]).size,6)
          await btn.press('Enter')
          break
        case 'rotate':
          for(let j=2;j<=6;j++){
            await btn.press('Enter')
            assert.deepEqual(await names(),[...before.slice(j),...before.slice(0,j)])
          }
          break
        case 'range':
          await input.fill(String(m.limit*2))
          assert.deepEqual(await names(),[before[3]])
          await input.fill('0')
          break
        case 'sort':case 'jump':await select.selectOption({index:0});break
        case 'low':await input.press('Space');break
        case 'toggle':await btn.press('Enter');break
        default:throw Error('missing control test '+m.control)
      }
      if(m.control!=='more'){
        assert.deepEqual(await names(),before)
        assert.equal(await summary(),first)
      }
    }
    return {before,value,total}
   }
   const [phone,wide,fault]=await Promise.all(tabs.map(run))
   assert.deepEqual(phone,wide)
   results.push({i,phone,fault,cycle:m.control})
   if([0,1,3,5,9,11].includes(i)){
    await tabs[1].waitForTimeout(270)
    for(const [k,w] of [[0,390],[1,1440]])await tabs[k].screenshot({path:dir+'/panel-'+i+'-'+w+'.png'})
   }
  }
  assert.deepEqual(errors,[])
  const bundle=createHash('sha256').update(fs.readFileSync(dir+'/field.html')).digest('hex')
  fs.writeFileSync(dir+'/panels.json',JSON.stringify({engine:browser.version(),bundle,results,errors}))
  console.log('Verified',results.length,'panels, cycles and faults on two viewports')
 }finally{await browser.close()}
}
check().catch(e=>{console.error(e);process.exitCode=1})

