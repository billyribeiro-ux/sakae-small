"""Execute published integration targets. No real database, network, or training job."""
from pathlib import Path
import tempfile,json,subprocess,re,shutil
import v4_integrations as gen
from v4_quality import ROOT, fingerprint, verify_inputs
from v4_showcase import WEB
from v4_diversity import F

DATA=ROOT/'data/sakae_mini_v4_apex'
def code(row):
    return row['messages'][-1]['content'].split('\n',1)[1].rsplit('\n'+F,1)[0]
def kit(rows):
    with tempfile.TemporaryDirectory() as td:
        src=Path(td)
        (src/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        (src/'connection.ts').write_text("""
import { drizzle } from 'drizzle-orm/pg-proxy'
import { integer, pgTable, text, boolean, timestamp } from 'drizzle-orm/pg-core'
export const events=pgTable('events',{
 id:integer('id').notNull(),path:text('path').notNull(),tenant:text('tenant').notNull(),
 status:integer('status').notNull(),elapsed:integer('elapsed').notNull(),bytes:integer('bytes').notNull(),
 finished:timestamp('finished'),created:timestamp('created').notNull(),cached:boolean('cached').notNull()
})
export const queries:{sql:string,args:unknown[]}[]=[]
export const db=drizzle(async (sql,args)=>{
 queries.push({sql,args})
 return {rows:[[5,'/home']]}
})
""")
        specs=[]
        for expected,_,check in gen.routes():
            key=expected['id']
            (src/(key+'.ts')).write_text(code(rows[key]))
            specs.append([key,*check])
        (src/'tsconfig.json').write_text(json.dumps({'compilerOptions':{
          'target':'es2023','module':'esnext','moduleResolution':'bundler','strict':True,'types':['node'],
          'noEmit':True,'skipLibCheck':True,'allowImportingTsExtensions':True}}))
        p=subprocess.run([WEB/'node_modules/.bin/tsc','--noEmit','--pretty','false'],cwd=src,text=True,capture_output=True,timeout=120)
        if p.returncode:raise ValueError(p.stdout[:1200]+p.stderr[:300])
        (src/'check.mjs').write_text("""
import {queries} from './connection.ts'
import assert from 'node:assert/strict'
for(const [id,filter,param,order] of SPECS){
 const {GET}=await import('./'+id+'.ts')
 queries.length=0
 for(const [locals,q,status] of [[{},'',401],[{tenant:'a'},'?limit=0',400],[{tenant:'a'},'?limit=01',400],[{tenant:'a'},'?limit=81',400],[{tenant:'a'},'?limit=1e1',400]]){
   await assert.rejects(GET({locals,url:new URL('https://local.test/'+q)}),e=>e.status===status)
 }
 assert.equal(queries.length,0)
 for(const [q,n] of [['',20],['?limit=80',80],['?limit=1',1]]){
   const response=await GET({locals:{tenant:'org-a'},url:new URL('https://local.test/'+q)})
   assert.deepEqual(await response.json(),[{id:5,path:'/home'}])
   const {sql,args}=queries.at(-1)
   const short=sql.replaceAll('"events".','')
   assert(short.includes('where ("tenant" = $1 and '+filter),id+' '+short)
   assert(short.includes('order by '+order+', "id" asc'),id+' '+short)
   assert.equal(args[0],'org-a')
   if(param!==null)assert.equal(args[1],param)
   assert.equal(args.at(-1),n)
 }
}
""".replace('SPECS',json.dumps(specs)))
        subprocess.run(['node','check.mjs'],cwd=src,check=True,timeout=120)
        return len(specs)
def kernels(rows):
    with tempfile.TemporaryDirectory() as td:
        src=Path(td)
        canon=ROOT/'toolchains/v4/wasm32_canon'
        for f in ('Cargo.lock','Cargo.toml'):shutil.copyfile(canon/f,src/f)
        (src/'src').mkdir()
        blocks=['pub mod '+r['id']+' {\n'+code(rows[r['id']])+'\n}' for r in gen.kernels()]
        (src/'src/lib.rs').write_text('\n'.join(blocks))
        cmd=['cargo','test','--lib','--locked','--offline']
        tests=subprocess.check_output(cmd,cwd=src,text=True,timeout=180)
        if '60 passed; 0 failed' not in tests:raise RuntimeError(tests[-500:])
        subprocess.run(['cargo','build','--target','wasm32-unknown-unknown','--lib','--locked','--offline'],cwd=src,check=True,timeout=180)
        return len(blocks)
def main():
    verify_inputs(DATA,DATA.parent/'rlvr_v3_prompts.jsonl')
    items={}
    for split,expected in zip(['train','valid'],gen.rows(),strict=True):
        rows={r['id']:r for r in map(json.loads,(DATA/f'sft_{split}.jsonl').open())}
        for r in expected:
            if rows[r['id']]!=r:raise ValueError(r['id'])
            items[r['id']]=r
    routes=kit(items)
    print('Kit',routes,flush=True)
    wasm=kernels(items)
    print('WASM',wasm,flush=True)
    programs=[(r['id'],code(items[r['id']])) for r,_ in gen.shaders()]
    doc=json.loads(subprocess.check_output(['node','shaders.cjs'],input=json.dumps(programs),cwd=WEB,text=True,timeout=150))
    doc.update(kit=routes,wasm=wasm,shaders=len(programs),passed=True,receipt=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json'))
    print('Shaders',len(programs))
    (ROOT/'reports/v4_integrations.json').write_text(json.dumps(doc,indent=2)+'\n')
if __name__=='__main__':main()
