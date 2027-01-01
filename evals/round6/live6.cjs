// Bundle only the reviewed studies and independent repairs. Never compile generated answers here.
const path=require('node:path');
const fs=require('node:fs');
const root=path.resolve(__dirname,'../..');
const modules=path.join(root,'toolchains/v4/web/node_modules');
const esbuild=require(path.join(modules,'../../study/node_modules/.pnpm/esbuild@0.28.2/node_modules/esbuild'));
const {chromium,webkit,firefox}=require(path.join(modules,'playwright'));
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const read=file=>fs.readFileSync(file,'utf8');
const output=path.join(root,'reports/round6/preview.html');
const escapeScript=s=>s.replace(/<\/script/gi,'<\\/script');
const labels=JSON.parse(fs.readFileSync(0,'utf8'));
const keys=Object.keys(labels);
assert.equal(keys.length,42);
const glKeys=new Set(['radio','lotus','fan','beacon','rail','vault','steps3','cargo','scope','pages','glasshouse']);
function getSource(name,ext) {
  const item=labels[name];
  assert(['evals/round5/studies','evals/round6/repairs','evals/round6/followup','evals/round6/pairs'].includes(item.folder));
  assert(/^[a-z0-9]+$/.test(name));
  const text=read(path.join(root,item.folder,name+ext));
  assert.equal(require('node:crypto').createHash('sha256').update(text).digest('hex'),item.checksum);
  return text;
}
async function component(name) {
  const {compile}=require(path.join(modules,'svelte/compiler'));
  const src=getSource(name,'.svelte');
  const built=compile(src,{filename:name+'.svelte',generate:'client',dev:false,css:'injected'});
  assert.deepEqual(built.warnings,[]);
  const code="import {mount} from 'svelte'; import App from 'component:preview'; mount(App,{target:document.body});";
  const out=await esbuild.build({stdin:{contents:code,resolveDir:modules},conditions:['browser','svelte'],
    bundle:true,format:'iife',target:'es2022',minify:true,write:false,legalComments:'inline',logLevel:'silent',
    plugins:[{name:'component',setup(build){
      build.onResolve({filter:/^component:preview$/},()=>({path:name+'.js',namespace:'memory'}));
      build.onLoad({filter:/.*/,namespace:'memory'},()=>({contents:built.js.code,resolveDir:modules,loader:'js'}));
    }}]});
  const licenses=['svelte','three'].map(n=>read(path.join(modules,n,n==='svelte'?'LICENSE.md':'LICENSE'))).join('\n');
  const doc='<!doctype html><html lang="en"><meta charset="utf-8"><style>body{margin:0}</style>'+
     '<body><script>/*! '+licenses+' */\n'+escapeScript(out.outputFiles[0].text)+'</script></body></html>';
  return {title:labels[name].title,doc};
}
async function bundle(){
  const docs=await Promise.all(keys.map(async (name,i)=>{
    if(labels[name].component)return component(name);
    const src=getSource(name,'.html');
    const title=src.match(/<title>(.*?)<\/title>/)[1];
    let doc=src;
    if(glKeys.has(name)){
      const license=read(path.join(modules,'three/LICENSE'));
      doc=doc.replace(/<script type="module">([\s\S]*?)<\/script>/,(_,script)=>{
        const result=esbuild.buildSync({stdin:{contents:script,resolveDir:modules},bundle:true,format:'iife',
          target:'es2022',minify:true,write:false,legalComments:'inline',logLevel:'silent'});
        return '<script>/*! '+license+' */\n'+escapeScript(result.outputFiles[0].text)+'</script>';
      });
    }
    if(src.includes('gsap')){
      const lib=read(path.join(modules,'gsap/dist/gsap.min.js'));
      doc=doc.replace('</head>',()=>'<script>'+escapeScript(lib)+'</script></head>');
    }
    return {title,doc};
  }));
  docs.forEach((doc,i)=>{doc.group=labels[keys[i]].group});
  const html=`<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-src 'self' about:; img-src data:">
<title>Sakae Mini · Interaction studies</title>
<style>
body{margin:0;background:#171a1b;color:white;height:100dvh;display:grid;grid-template-rows:auto minmax(0,1fr);font:14px system-ui}
nav{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;padding:8px 14px;gap:8px}
b{letter-spacing:.12em;font-size:12px}div{display:flex;align-items:center;gap:6px}
select{max-width:calc(100vw - 120px)}select,button{color:inherit;background:#252a2d;border:1px solid #717777;cursor:pointer;min-height:44px;font:inherit;padding:4px 12px}
button{min-width:44px;font-size:20px}
:focus-visible{outline:2px solid #f0be70;outline-offset:2px}
iframe{width:100%;height:100%;border:0}
@media(max-width:770px){b{display:none}nav{justify-content:center;padding:6px}}
</style></head><body>
<nav aria-label="Visual studies"><b>SAKAE MINI &nbsp; / &nbsp; <span>STUDIES</span></b>
<div><button aria-label="Previous example">←</button>
<select aria-label="Choose a study"></select><button aria-label="Next example">→</button></div>
</nav>
<iframe sandbox="allow-scripts allow-modals" title="Study"></iframe>
<script>
const studies=${JSON.stringify(docs).replaceAll('<','\\u003c')};
const stage=document.querySelector('iframe'),menu=document.querySelector('select');
let group;
studies.forEach(({title,group:name},i)=>{
  if(group?.label!==name){group=document.createElement('optgroup');group.label=name;menu.append(group)}
  group.append(new Option(String(i+1).padStart(2,'0')+'  /  '+title,i));
});
function show(i){
  const page=studies[i];
  menu.selectedIndex=i;
  document.querySelector('b span').textContent=page.group.toUpperCase();
  stage.title=page.title;
  stage.srcdoc=page.doc;
}
menu.onchange=()=>show(menu.selectedIndex);
document.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>show((menu.selectedIndex+studies.length+2*i-1)%studies.length));
show(Math.max(0,studies.findIndex((s,i)=>String(i+1)===location.hash.slice(1))));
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
      for(const [i,k] of keys.entries()){
        const {title,button,output:expected,details}=labels[k];
        const gl=glKeys.has(k);
        if(gl&&engine!==chromium)continue;
        await page.locator('select').selectOption(String(i));
        await f.getByRole('heading',{level:1,name:title,exact:true}).waitFor({timeout:6000});
        const btn=f.getByRole('button',{name:button,exact:true});
        assert(await btn.isVisible());
        assert(await f.locator('body').evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
        await btn.focus();await page.keyboard.press('Enter');
        if(!details?.length){
          await f.getByText(expected,{exact:true}).waitFor({timeout:4000});
          if(gl)assert(await f.locator('canvas').evaluate(c=>!!c.getContext('webgl2')));
          if(labels[k].kind==='scroll')await f.locator('body').evaluate(()=>scrollTo(0,1000));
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
(async()=>{await bundle();for(const engine of [chromium,webkit,firefox])await inspect(engine)})().catch(e=>{console.error(e);process.exitCode=1});
