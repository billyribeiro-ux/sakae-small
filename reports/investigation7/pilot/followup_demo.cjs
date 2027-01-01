// Build the reviewed, hash-pinned answer with the same local Svelte compiler as the test harness.
const fs=require('node:fs'), path=require('node:path'), assert=require('node:assert/strict')
const {createHash}=require('node:crypto'),{pathToFileURL}=require('node:url')
const root=path.resolve(__dirname,'../../..'), web=path.join(root,'toolchains/v4/web')
const load=name=>require(path.join(web,'node_modules',name))
const {compile}=load('svelte/compiler'),pw=load('playwright')
const esbuild=require(path.resolve(web,'../study/node_modules/.pnpm/esbuild@0.28.2/node_modules/esbuild'))
const hash=text=>createHash('sha256').update(text).digest('hex')
const file=name=>path.join(__dirname,name)
async function main(){
  const answer=JSON.parse(fs.readFileSync(file('transfer/combined/pack.answer.json')))
  assert.equal(hash(answer.text),'ebfdf7560de415a2d2339e6361f090bb9e96bae0755185d9c0a92ce22acc5891')
  assert.ok(JSON.parse(fs.readFileSync(file('transfer/combined/pack.grade.json'))).grade.passed)
  const source=answer.text.split('\n').slice(1,-1).join('\n')+'\n'
  fs.writeFileSync(file('Carry.svelte'),source)
  const built=compile(source,{filename:'Candidate.svelte',generate:'client',dev:false,css:'injected'})
  assert.deepEqual(built.warnings,[])
  const bundle=await esbuild.build({stdin:{contents:"import {mount} from 'svelte'; import App from 'candidate:component'; mount(App,{target:document.body})",resolveDir:web},
    conditions:['browser','svelte'],bundle:true,platform:'browser',write:false,logLevel:'silent',minify:true,plugins:[
    {name:'svelte',setup(build){
      build.onResolve({filter:/^candidate:component$/},()=>({path:'Candidate.svelte.js',namespace:'memory'}))
      build.onLoad({filter:/.*/,namespace:'memory'},()=>({contents:built.js.code,resolveDir:web,loader:'js'}))
    }}]})
  const js=bundle.outputFiles[0].text
  assert.ok(!/<\/script/i.test(js))
  const csp="default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-"+createHash('sha256').update(js).digest('base64')+"'; base-uri 'none'; form-action 'none'"
  const html='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+csp+'"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Carry on · Qwen pilot</title></head><body><script>'+js+'</script></body></html>'
  fs.writeFileSync(file('Carry.html'),html)
  const builds={Carry:{answer:hash(answer.text),source:hash(source),html:hash(html)}}
  for(const [key,name,pin] of [['fox','Fox','b38851b6cb97b12f338b35e192cad9d644b86f24f0e8273577660c818a16e660'],['supper','Supper','05207bb1504786f611eba37828f22964a138cdeaf592f1914e3066266188d732']]){
    const a=JSON.parse(fs.readFileSync(file('transfer/combined/'+key+'.answer.json')))
    assert.equal(hash(a.text),pin)
    assert.ok(JSON.parse(fs.readFileSync(file('transfer/combined/'+key+'.grade.json'))).grade.passed)
    const h=a.text.split('\n').slice(1,-1).join('\n')+'\n'
    fs.writeFileSync(file(name+'.html'),h)
    builds[name]={answer:hash(a.text),html:hash(h)}
  }
  const axe=fs.readFileSync(path.join(web,'node_modules/axe-core/axe.min.js'),'utf8')
  const browser=await pw.chromium.launch({headless:true})
  const checks=[]
  try{
    for(const width of [360,1280]){
      for(const [key,button] of Object.entries({Print:'Opening hours',Pasta:'Add guest',Fox:'Read field note',Supper:'Show menu',Carry:'Pack camera'})){
        const page=await browser.newPage({viewport:{width,height:820},offline:true})
        const issues=[]
        page.setDefaultTimeout(4000)
        page.on('request',r=>{if(!r.url().startsWith('file:'))issues.push(r.url())})
        page.on('pageerror',e=>issues.push(String(e)))
        await page.goto(pathToFileURL(file(key+'.html')).href)
        const trigger=page.getByRole('button',{name:button,exact:true})
        await trigger.press('Enter')
        await page.waitForTimeout(400)
        const modal=await page.locator('dialog[open]').count()
        assert.equal(modal,Number(['Print','Supper','Fox'].includes(key)))
        if(!modal)assert.equal(await page.locator('output').innerText(),key==='Pasta'?'3 guests · 270 g':'4 kg packed')
        await page.evaluate(axe)
        const result=await page.evaluate(async()=>{
          const findings=await axe.run(document,{runOnly:{type:'rule',values:['color-contrast']}})
          const compact=v=>v.nodes.map(n=>({element:n.target,checks:n.any.map(c=>c.data)}))
          return {violations:findings.violations.flatMap(compact),incomplete:findings.incomplete.flatMap(compact)}
        })
        if(modal){
          await page.keyboard.press('Escape')
          await page.waitForTimeout(300)
          assert.ok(await trigger.evaluate(e=>document.activeElement===e))
        }else if(key==='Carry'){
          assert.ok(await trigger.isDisabled())
          await page.getByRole('button',{name:'Unpack camera'}).click()
          assert.equal(await page.locator('output').innerText(),'3 kg packed')
        }
        assert.deepEqual(issues,[])
        checks.push({width,key,issues,...result})
        console.log(width,key,result.violations.map(v=>[v.element,v.checks.map(x=>x?.contrastRatio)]),result.incomplete.length)
        await page.close()
      }
    }
  }finally{await browser.close()}
  fs.writeFileSync(file('open_state.json'),JSON.stringify({builds,checks},null,2)+'\n')
}
main().catch(e=>{console.error(e);process.exitCode=1})
