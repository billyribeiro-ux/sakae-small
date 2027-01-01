"""Replay stack-specific executable targets with independent oracles."""
from pathlib import Path
import sys, tempfile, subprocess, json, math, shutil, os
from v4_quality import ROOT,verify_inputs,fingerprint
from v4_showcase import DATA,WEB
from v4_capabilities import gpu

def wgsl():
    samples=[((i%11-5)/5,(i%5-2)/2,(i%7-3)/4,[-.4,.25,.5,.75,1.,1.3,.125,0.,.625][i%9]) for i in range(67)]
    cases=[]
    for row,good,bad,clock,xyz in gpu():
        want=[]
        for x,y,z,p in samples:
            t=clock(min(1,max(0,p)))
            want.extend((*xyz(x,y,z,t),t))
        cases.append(dict(id=row['id'],good=good,bad=bad,expected=want))
    payload=json.dumps(dict(inputs=[a for s in samples for a in s],examples=cases))
    res=subprocess.run(['node','gpu.cjs'],cwd=WEB,input=payload,capture_output=True,text=True,timeout=300)
    if res.returncode:raise ValueError(res.stderr[-1050:])
    a=json.loads(res.stdout)
    if len(a)!=2 or any(r['checked']!=256 or r['detected']!=256 for r in a):raise ValueError(a)
    print(a,flush=True)
    return a

STUDY=WEB.parent/'study'
CONNECTION="""import postgres from 'postgres';
import { drizzle } from 'drizzle-orm/postgres-js';
import { pgTable,text,integer,boolean } from 'drizzle-orm/pg-core';
export const client=postgres({host:process.env.TEST_SOCKET!,port:54556,database:'postgres',user:'fixture',max:3,onnotice:()=>{}});
export const db=drizzle(client);
export const jobs=pgTable('jobs',{tenant:text().notNull(),id:integer().notNull(),revision:integer().notNull(),
 phase:text(),votes:integer(),warnings:integer(),retries:integer(),preview:text(),assignee:text(),owner:text(),pinned:boolean(),priority:integer()});
export const outbox=pgTable('outbox',{event:text().primaryKey(),tenant:text(),id:integer(),actor:text(),action:text()});
"""
def postgres():
    from v4_capabilities import writes
    with tempfile.TemporaryDirectory(dir='/private/tmp',prefix='sakae-') as temp:
        work=Path(temp)
        (work/'node_modules').symlink_to(STUDY/'node_modules',target_is_directory=True)
        (work/'connection.ts').write_text(CONNECTION)
        (work/'package.json').write_text('{"type":"module"}')
        shutil.copyfile(STUDY/'transactions.mjs',work/'transactions.mjs')
        tasks=[]
        for row,good,bad,contract in writes():
            for suffix,src in [('g',good),('b',bad)]:
                (work/(row['id']+suffix+'.ts')).write_text(src)
            tasks.append(dict(key=row['id'],**contract))
        (work/'tasks.json').write_text(json.dumps(tasks))
        def run(*args):
            p=subprocess.run(args,cwd=work,env=dict(os.environ,TEST_SOCKET=str(work)),text=True,capture_output=True,timeout=120)
            if p.returncode:raise ValueError(p.stdout[:800]+p.stderr[-1200:])
            return p.stdout
        (work/'tsconfig.json').write_text(json.dumps(dict(compilerOptions=dict(target='es2023',module='esnext',
             moduleResolution='bundler',types=['node'],allowImportingTsExtensions=True,noEmit=True,strict=True,skipLibCheck=True))))
        run(WEB/'node_modules/.bin/tsc','--pretty','false')
        version=run('postgres','--version').strip()
        run('initdb','-D','db','-A','trust','-U','fixture','--encoding=UTF8','--no-locale')
        run('pg_ctl','-D','db','-l','log','-o',f"-c listen_addresses='' -k {work} -c unix_socket_permissions=0700 -p 54556",'-w','start')
        try:
            result=json.loads(run('node','transactions.mjs'))
            if not result or any(n!=len(tasks) for n in result.values()):raise ValueError(result)
            result['engine']=version
            print(result,flush=True)
            return result
        finally:
            run('pg_ctl','-D','db','-m','fast','-w','stop')

HTTP_HARNESS="""#![forbid(unsafe_code)]
use axum::{body::{Body,Bytes,to_bytes},http::{Request,HeaderMap},response::Response,extract::State,Router,routing::post};
use tower::ServiceExt;
type Handle = fn(HeaderMap,Bytes)->std::pin::Pin<Box<dyn std::future::Future<Output=Response>+Send>>;
async fn dispatch(State(f):State<Handle>,headers:HeaderMap,body:Bytes)->Response {
    f(headers,body).await
}
async fn verify(f:Handle,case:&serde_json::Value)->usize {
    let app=Router::new().route("/jobs",post(dispatch)).with_state(f);
    let header=case["header"].as_str().unwrap();
    let data=case["source"].as_str().unwrap().as_bytes();
    let good:Vec<_>=case["valid"].as_array().unwrap().iter().map(|s|s.as_str().unwrap()).collect();
    let bad:Vec<_>=case["invalid"].as_array().unwrap().iter().map(|s|s.as_str().unwrap()).collect();
    let mut mismatches=0;
    for (v,body,status) in [(Some(good[0]),data,200),(Some(good[1]),data,200),
        (None,data,412),(Some(bad[0]),data,412),(Some(bad[1]),data,412),
        (Some(good[0]),&[255][..],400),(None,&[255][..],412)] {
        let mut req=Request::post("/jobs");
        if let Some(value)=v {req=req.header(header,value);}
        let res=app.clone().oneshot(req.body(Body::from(body.to_vec())).unwrap()).await.unwrap();
        let code=res.status().as_u16();
        let bytes=to_bytes(res.into_body(),4096).await.unwrap();
        if code!=status || (status==200 && bytes!=case["want"].as_str().unwrap()) {mismatches+=1;}
    }
    mismatches
}
MODS
#[tokio::test]
async fn compare_http(){
    let cases:Vec<serde_json::Value>=serde_json::from_str(include_str!("cases.json")).unwrap();
    let checks:Vec<(Handle,Handle)>=vec![ALL];
    assert_eq!(checks.len(),cases.len());
    for (i,(good,bad)) in checks.into_iter().enumerate(){
        assert_eq!(verify(good,&cases[i]).await,0,"HTTP case {}",i);
        assert!(verify(bad,&cases[i]).await>0,"mutant survived {}",i);
    }
}
"""
def http():
    from v4_capabilities import handlers
    from v4_apex_compiler_gate import check_rust_static
    with tempfile.TemporaryDirectory() as tmp:
        app=Path(tmp)
        canon=ROOT/'toolchains/v4/rust_2024_canon'
        for f in ('Cargo.toml','Cargo.lock'):shutil.copyfile(canon/f,app/f)
        with (app/'Cargo.toml').open('a') as h:h.write('\n[lib]\nname="sakae_http"\n')
        src=app/'src'
        src.mkdir()
        cases=[]
        mods=[]
        checks=[]
        for i,(r,good,bad,case) in enumerate(handlers()):
            if check_rust_static(good):raise ValueError((r['id'],check_rust_static(good)))
            cases.append(case)
            for k,code in [('g',good),('b',bad)]:
                name=k+str(i)
                (src/(name+'.rs')).write_text(code)
                mods.append(f'mod {name};')
            checks.append(f'(|h,b| Box::pin(g{i}::handle(h,b)),|h,b| Box::pin(b{i}::handle(h,b)))')
        (src/'cases.json').write_text(json.dumps(cases))
        (src/'lib.rs').write_text(HTTP_HARNESS.replace('MODS','\n'.join(mods)).replace('ALL',',\n'.join(checks)))
        res=subprocess.run(['cargo','test','--lib','--offline','--locked'],cwd=app,
          env=dict(os.environ,CARGO_INCREMENTAL='0',CARGO_TARGET_DIR=str(canon/'target')),text=True,capture_output=True,timeout=360)
        if res.returncode:raise ValueError(res.stderr[:1000]+res.stdout[-650:])
        if 'test compare_http ... ok' not in res.stdout:raise RuntimeError(res.stdout[-450:])
        out=dict(correct=len(cases),controls=len(cases),requests=14*len(cases))
        print(out,flush=True)
        return out

def release_checks():
    from v4_capabilities import releases
    from v4_quality import apply_patch
    sys.path.insert(0,str(ROOT/'evals'))
    from grade_ship_auditor import validate_auditor_response
    with tempfile.TemporaryDirectory() as tmp:
        work=Path(tmp)
        checks=[]
        for row,good,bad,answer in releases():
            if row['id'].endswith('_pass'):
                assert good in row['messages'][1]['content']
                continue
            item=json.loads(answer)
            if validate_auditor_response(item):raise ValueError(row['id'])
            prompt=(row.get('prompt_messages') or row['messages'])[1]['content']
            if apply_patch(prompt,item)!=good:raise ValueError(row['id'])
            for side,src in [('g',good),('b',bad)]:
                (work/(row['id']+side+'.ts')).write_text(src+'\n'+item['regression_test_patch'])
            checks.append(row['id'])
        (work/'tsconfig.json').write_text(json.dumps(dict(compilerOptions=dict(target='es2023',
            module='esnext',moduleResolution='bundler',strict=True,types=[],noEmit=True,skipLibCheck=True))))
        (work/'run.mjs').write_text("""
for(const id of IDS) {
  await import('./'+id+'g.ts')
  let caught=false
  try { await import('./'+id+'b.ts') } catch(error) {
    if(!error.message.startsWith('incorrect '))throw error
    caught=true
  }
  if (!caught) throw Error('undetected '+id)
}""".replace('IDS',json.dumps(checks)))
        subprocess.run([WEB/'node_modules/.bin/tsc','--pretty','false'],cwd=work,timeout=100,check=True)
        subprocess.run(['node','run.mjs'],cwd=work,timeout=90,check=True)
        return dict(patched=len(checks),caught=len(checks))

def main():
    from v4_capabilities import extra_sft,extra_pairs
    from v4_curate import counts
    verify_inputs(DATA,DATA.parent/'rlvr_v3_prompts.jsonl')
    coverage={}
    for name,source in [('sft_train',extra_sft),('dpo_v4_train',extra_pairs)]:
        actual=[]
        pool={r['id']:r for r in source()}
        for row in map(json.loads,(DATA/(name+'.jsonl')).read_text().splitlines()):
            if row['id'].split('_')[1:2] in (['transaction'],['release'],['http'],['gpu']) and row['id'].split('_')[-1].isdigit() and row['id'] not in pool and 'drizzle' not in row['id']:
                raise ValueError(row['id'])
            if row['id'] in pool:
                if row!=pool[row['id']]:raise ValueError(row['id'])
                actual.append(row)
        coverage[name]=counts(actual)
        if name=='sft_train' and len(actual)!=len(pool):raise ValueError(coverage)
    report=dict(published=coverage,receipt=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json'),
        drivers={str(p.relative_to(ROOT)):fingerprint(p) for p in [Path(__file__).resolve(),ROOT/'pipeline/v4_capabilities.py',
            STUDY/'transactions.mjs',WEB/'gpu.cjs',WEB/'pnpm-lock.yaml',STUDY/'pnpm-lock.yaml']},
        shipping=release_checks(),wgsl=wgsl(),postgres=postgres(),axum=http(),passed=True)
    print(coverage)
    (ROOT/'reports/v4_capabilities.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':main()
