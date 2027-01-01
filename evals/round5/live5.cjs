// Bundle only the six hand-authored studies. Never compile generated answers here.
const path=require('node:path');
const fs=require('node:fs');
const root=path.resolve(__dirname,'../..');
const modules=path.join(root,'toolchains/v4/web/node_modules');
const esbuild=require(path.join(modules,'../../study/node_modules/.pnpm/esbuild@0.28.2/node_modules/esbuild'));
const {chromium,webkit,firefox}=require(path.join(modules,'playwright'));
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const read=file=>fs.readFileSync(file,'utf8');
const output=path.join(root,'reports/round5/studies.html');
const keys=['radio','lotus','loom','ascent','wall','press'];
const escapeScript=s=>s.replace(/<\/script/gi,'<\\/script');
function bundle(){
  const docs=keys.map((name,i)=>{
    const src=read(path.join(__dirname,'studies',name+'.html'));
    const title=src.match(/<title>(.*?)<\/title>/)[1];
    let doc=src;
    if(i<2){
      const license=read(path.join(modules,'three/LICENSE'));
      doc=doc.replace(/<script type="module">([\s\S]*?)<\/script>/,(_,script)=>{
        const result=esbuild.buildSync({stdin:{contents:script,resolveDir:modules},bundle:true,format:'iife',
          target:'es2022',minify:true,write:false,legalComments:'inline',logLevel:'silent'});
        return '<script>/*! '+license+' */\n'+escapeScript(result.outputFiles[0].text)+'</script>';
      });
    }
    if(i===1||i===2){
      const lib=read(path.join(modules,'gsap/dist/gsap.min.js'));
      doc=doc.replace('</head>',()=>'<script>'+escapeScript(lib)+'</script></head>');
    }
    return {title,doc};
  });
  const html=`<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-src 'self' about:; img-src data:">
<title>Sakae Mini · Interaction studies</title>
<style>
body{margin:0;background:#171a1b;color:white;height:100dvh;display:grid;grid-template-rows:auto minmax(0,1fr);font:14px system-ui}
nav{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;padding:8px 14px;gap:8px}
b{letter-spacing:.12em;font-size:12px}div{display:flex;align-items:center;gap:6px}
select,button{color:inherit;background:#252a2d;border:1px solid #717777;cursor:pointer;min-height:44px;font:inherit;padding:4px 12px}
button{min-width:44px;font-size:20px}
:focus-visible{outline:2px solid #f0be70;outline-offset:2px}
iframe{width:100%;height:100%;border:0}
@media(max-width:640px){b{display:none}nav{justify-content:center;padding:6px}}
</style></head><body>
<nav aria-label="Visual studies"><b>SAKAE MINI &nbsp; / &nbsp; VISUAL STUDIES</b>
<div><button aria-label="Previous example">←</button>
<select aria-label="Choose a study"></select><button aria-label="Next example">→</button></div>
</nav>
<iframe sandbox="allow-scripts allow-modals" title="Study"></iframe>
<script>
const studies=${JSON.stringify(docs).replaceAll('<','\\u003c')};
const stage=document.querySelector('iframe'),menu=document.querySelector('select');
studies.forEach(({title},i)=>menu.add(new Option('0'+(i+1)+'  /  '+title,i)));
function show(i){
  const page=studies[i];
  menu.selectedIndex=i;
  stage.title=page.title;
  stage.srcdoc=page.doc;
}
menu.onchange=()=>show(menu.selectedIndex);
document.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>show((menu.selectedIndex+studies.length+2*i-1)%studies.length));
show(0);
</script></body></html>`;
  fs.writeFileSync(output,html);
}
async function inspect(engine){
  const browser=await engine.launch({headless:true,...(engine===chromium?{args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']}:{})});
  try{
    for(const width of [320,1280]){
      const page=await browser.newPage({viewport:{width,height:820},reducedMotion:width===320?'reduce':'no-preference',offline:true});
      const errors=[];
      page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('external request')});
      page.on('pageerror',e=>errors.push(e.message));
      await page.goto(pathToFileURL(output).href);
      const f=page.frameLocator('iframe');
      for(const [i,title] of ['Shortwave','Night bloom','Flying shuttle','Balloon log','The traverse','Edition 08'].entries()){
        if(i<2&&engine!==chromium)continue;
        await page.locator('select').selectOption(String(i));
        await f.getByRole('heading',{level:1,name:title,exact:true}).waitFor({timeout:6000});
        const btn=f.getByRole('button').first();
        assert(await btn.isVisible());
        assert(await f.locator('body').evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
        await btn.focus();await page.keyboard.press('Enter');
        if(i<4){
          const expected=['Layers separated','In flower','Weft inserted','Altitude visible'][i];
          await f.getByText(expected,{exact:true}).waitFor({timeout:4000});
          if(i<2)assert(await f.locator('canvas').evaluate(c=>!!c.getContext('webgl2')));
          if(i===3)await f.locator('body').evaluate(()=>scrollTo(0,1000));
          await page.waitForTimeout(width===320?160:780);
        }else{
          await f.getByRole('dialog').waitFor({timeout:3000});
          await page.keyboard.press('Escape');
          await f.getByRole('dialog').waitFor({state:'hidden',timeout:3000});
        }
        assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
        console.log(engine.name(),width,title);
      }
      assert.deepEqual(errors,[]);
      await page.close();
    }
  }finally{await browser.close()}
}
bundle();
(async()=>{for(const engine of [chromium])await inspect(engine)})().catch(e=>{console.error(e);process.exitCode=1});
