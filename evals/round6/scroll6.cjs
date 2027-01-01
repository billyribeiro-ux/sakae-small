// Measure the moving subject independently of parallax and background pixels.
// Only local reviewed examples are allowed here.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {chromium,webkit,firefox}=require('../../toolchains/v4/web/node_modules/playwright');
const root=__dirname;
const checks=[
  ['sail','pairs/sail.html','#boat','e',136,619,'#distance'],
  ['ascent','../round5/studies/ascent.html','#ship','f',370,-260,'#weather'],
  ['shaft','followup/shaft.html','#lift','f',0,324,null],
  ['terrain','repairs/terrain.html','#scan rect','height',130,270,null]
];
const hash=s=>crypto.createHash('sha256').update(s).digest('hex');
const output=process.argv[2];
async function inspect(engine) {
  const browser=await engine.launch({headless:true});
  try {
    const records=[];
    for(const [key,file,selector,metric,initial,distance,decor] of checks){
      const source=fs.readFileSync(path.join(root,file),'utf8');
      const variants=key==='sail'?[source,source.replace('const x=136+619*p;','const x=136+619*Math.floor(p);')]:[source];
      for(const [variant,html] of variants.entries()){
        for(const width of [360,1280]) for(const reduced of [false,true]){
          const page=await browser.newPage({viewport:{width,height:820},offline:true,serviceWorkers:'block',
            reducedMotion:reduced?'reduce':'no-preference'});
          const errors=[];
          page.on('pageerror',e=>errors.push(e.message));
          page.on('request',req=>errors.push(req.url().slice(0,100)));
          await page.setContent(html);
          const samples=await page.evaluate(async ({selector,metric,decor})=>{
            const values=[];
            const node=document.querySelector(selector),box=node.ownerSVGElement;
            const pos=(el,a)=>el.transform.baseVal.consolidate()?.matrix[a]??0;
            for(const progress of [0,.17,.39,.61,.83,1,.5,0]){
              const extent=document.documentElement.scrollHeight-innerHeight;
              window.scrollTo({top:extent*progress,behavior:'instant'});
              await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
              const rect=box.getBoundingClientRect();
              const main=metric==='height'?node.height.baseVal.value:pos(node,metric);
              values.push({p:scrollY/extent,value:main,decoration:decor?pos(document.querySelector(decor),'e'):0,
                pinned:rect.y>=-1&&rect.bottom<=innerHeight+1&&rect.width>0&&rect.height>0,extent});
            }
            return values;
          },{selector,metric,decor});
          if(errors.length)throw Error(key+JSON.stringify(errors));
          const passed=samples.every((s,i)=>s.pinned&&s.extent>=1640&&Math.abs(s.value-(initial+s.p*distance))<1.2&&
            (!reduced||Math.abs(s.decoration)<.01)&&Math.abs(s.p-[0,.17,.39,.61,.83,1,.5,0][i])<.01);
          records.push({key,source:hash(html),variant,width,reduced,samples,passed});
          console.log(engine.name(),key,variant,width,reduced,passed);
          await page.close();
        }
      }
    }
    fs.writeFileSync(path.join(output,engine.name()+'.json'),JSON.stringify(records,null,2)+'\n');
  }finally{await browser.close()}
}
(async()=>{for(const e of [chromium,webkit,firefox]) await inspect(e)})().catch(e=>{console.error(e);process.exitCode=1});
