const {chromium}=require('playwright')
const {pathToFileURL}=require('node:url')
const {join,dirname}=require('node:path')
const assert=require('node:assert/strict')
const file=process.argv[2]
async function audit(){
 const browser=await chromium.launch()
 const errors=[], sizes=[],shots=[]
 try{
  for(const width of [1280,390]){
   const page=await browser.newPage({viewport:{width,height:width===390?844:830},offline:true})
   page.on('pageerror',err=>errors.push(err.message))
   page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push(r.url())})
   await page.goto(pathToFileURL(file).href)
   await page.waitForSelector('main svg',{timeout:3500})
   const result=await page.evaluate(async()=>{
    const pause=()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
    const el=s=>document.querySelector('main '+s)
    const pct=()=>parseFloat(el('header span:last-child').textContent)
    let checked=0,caught=0
    const mappings=[x=>Math.max(0,(x-.25)/.75),x=>3*x*x-2*x*x*x,x=>x*x,x=>Math.min(1,x*4/3)]
    let ticker
    for(let i=0;i<8;i++)for(let j=0;j<4;j++)for(const side of ['S','C','R']){
     const name=side+i+'_'+j
     await window.render(name)
     await pause()
     const curve=side==='S'?x=>x:mappings[(i+j)%4]
     const section=el('section'), pin=el('section>div')
     if(document.documentElement.scrollWidth>innerWidth||pin.offsetHeight>innerHeight+1)throw Error('layout '+name+' '+pin.offsetHeight)
     if((j>=2)!==document.documentElement.classList.contains('lenis'))throw Error('Lenis ownership '+name)
     let miss=false
     const frames=new Set()
     for(const x of [.25,.75,1,.25,0]){
      scrollTo(0,(section.offsetHeight-pin.offsetHeight)*x)
      await pause()
      const actual=pct(), expected=curve(x)*100
      frames.add(el('svg').innerHTML)
      if(!Number.isFinite(actual))throw Error('no progress '+name)
      if(Math.abs(expected-actual)>1){
        miss=true
        if(side!=='R')throw Error([name,expected,actual,scrollY].join(' '))
      }
     }
     if(side==='R'){
      if(!miss)throw Error('undetected '+name)
      caught++
     }else{
      if(frames.size<3)throw Error('static geometry '+name)
      checked++
     }
     const [triggers,lenis,count]=await window.dispose()
     if(triggers||lenis)throw Error('disposal '+name)
     if(j===3){
       if(ticker!==undefined&&count!==ticker)throw Error('leaked ticker '+name)
       ticker=count
     }
    }
    return {width:innerWidth,checked,caught,ticker}
   })
   assert.equal(result.checked,64)
   assert.equal(result.caught,32)
   sizes.push(result)
   for(let j=0;j<4;j++){
    const name='S'+(width===390?6:2)+'_'+j
    await page.evaluate(name=>window.render(name),name)
    const get=()=>page.evaluate(()=>parseFloat(document.querySelector('header span:last-child').textContent))
    const wait=async n=>page.waitForFunction(n=>Math.abs(parseFloat(document.querySelector('header span:last-child').textContent)-n)<1.1,n,{timeout:2400})
    await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
    await page.mouse.move(180,340)
    await page.mouse.wheel(0,360)
    await page.waitForFunction(()=>scrollY>24,undefined,{timeout:2200}).catch(async e=>{
      console.error({name,width,errors,state:await page.evaluate(()=>[scrollY,document.documentElement.className,document.documentElement.scrollHeight])})
      throw e
    })
    await page.getByRole('button',{name:'Middle',exact:true}).focus()
    await page.keyboard.press('Enter')
    await wait(50)
    await page.setViewportSize({width,height:780})
    await page.waitForFunction(()=>Math.abs(parseFloat(document.querySelector('header span:last-child').textContent)-100*scrollY/(document.querySelector('section').offsetHeight-document.querySelector('section div').offsetHeight))<1.2,undefined,{timeout:2200})
    if(j===3){
     const shot='travel-'+width+'.png'
     await page.screenshot({path:join(dirname(file),shot)})
     shots.push(shot)
    }
    await page.emulateMedia({reducedMotion:'reduce'})
    await wait(100)
    assert(await page.evaluate(()=>document.querySelector('section').offsetHeight<=innerHeight+1&&!document.documentElement.classList.contains('lenis')))
    await page.getByRole('button',{name:'Start',exact:true}).click()
    await wait(0)
    await page.getByRole('button',{name:'Middle',exact:true}).click()
    assert.equal(await get(),50)
    await page.emulateMedia({reducedMotion:'no-preference'})
    // The navigation below the story can retain a nonzero scroll offset.
    await page.waitForFunction(()=>{
     const section=document.querySelector('section')
     const travel=section.offsetHeight-section.querySelector('div').offsetHeight
     return travel>0 && Math.abs(parseFloat(document.querySelector('header span:last-child').textContent)-100*scrollY/travel)<1.2
    },undefined,{timeout:2400})
    await page.keyboard.press('Home')
    await wait(0)
    await page.setViewportSize({width,height:width===390?844:830})
   }
   await page.getByRole('button',{name:'Tidal',exact:true}).click()
   assert.equal(await page.textContent('h2'),'Approach the wave')
   await page.close()
  }
  assert.deepEqual(errors,[])
  console.log(JSON.stringify({passed:true,sizes,shots,errors}))
 }finally{await browser.close()}
}
audit().catch(e=>{console.error(e);process.exitCode=1})
