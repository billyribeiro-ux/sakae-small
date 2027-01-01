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
  const answer=JSON.parse(fs.readFileSync(file('combined/pasta.answer.json')))
  assert.equal(hash(answer.text),'3a7884e2baecf2a3fe85b2cd2194547c3c72c924f4c9c45f38be88663c8893fd')
  assert.ok(JSON.parse(fs.readFileSync(file('combined/pasta.grade.json'))).grade.passed)
  const source=answer.text.split('\n').slice(1,-1).join('\n')+'\n'
  fs.writeFileSync(file('Pasta.svelte'),source)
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
  const html='<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="'+csp+'"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pasta night · Qwen pilot</title></head><body><script>'+js+'</script></body></html>'
  fs.writeFileSync(file('Pasta.html'),html)
  const checks=[]
  for(const name of ['chromium','firefox','webkit']){
    const browser=await pw[name].launch({headless:true})
    try{
      for(const width of [360,1280]){
        const page=await browser.newPage({viewport:{width,height:820},offline:true})
        page.setDefaultTimeout(3000)
        const problems=[]
        page.on('pageerror',e=>problems.push(String(e)))
        page.on('request',r=>{if(!r.url().startsWith('file:'))problems.push(r.url())})
        await page.goto(pathToFileURL(file('Pasta.html')).href)
        const plus=page.getByRole('button',{name:'Add guest'}), minus=page.getByRole('button',{name:'Remove guest'})
        const states=[]
        async function expect(n){
          const t=await page.locator('output').innerText()
          assert.equal(t,n+' guests · '+90*n+' g')
          assert.equal(await plus.isDisabled(),n===8)
          assert.equal(await minus.isDisabled(),n===1)
          assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
          states.push(t)
        }
        await expect(2)
        await minus.press('Enter')
        await expect(1)
        for(let i=2;i<=8;i++){await plus.click();await expect(i)}
        for(let i=7;i>=2;i--){await minus.press('Space');await expect(i)}
        await page.waitForTimeout(120)
        assert.deepEqual(problems,[])
        checks.push({name,width,states,problems})
        await page.close()
      }
    }finally{await browser.close()}
  }
  fs.writeFileSync(file('demo.json'),JSON.stringify({answer:hash(answer.text),source:hash(source),html:hash(html),checks},null,2)+'\n')
  console.log('Verified offline demo on',checks.length,'browser/width combinations')
}
main().catch(e=>{console.error(e);process.exitCode=1})
