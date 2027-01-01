import {sqlClient as sql} from './connection.ts'
import assert from 'node:assert/strict'
import fs from 'node:fs'
const specs=JSON.parse(fs.readFileSync('spec.json'))
const admin={tenant:'p',id:'writer',role:'editor'}
async function reset(){
  await sql`truncate jobs,events`
  await sql`insert into jobs(tenant,id,owner,title,phase,revision,credits) values
    ('p',1,'writer','First','draft',3,6),('q',1,'writer','Offsite','draft',3,6),
    ('p',2,'other','Private','draft',3,6),('p',3,'writer','Third','published',4,6),
    ('p',4,'writer','Fourth','published',2,6),('p',5,'writer','Fifth','published',1,6),
    ('q',8,'other','Eighth','published',2,6)`
}
const all=async()=>JSON.stringify(await sql`select * from jobs order by tenant,id`)
async function test(name,mutation){
  const id=name+(mutation?'_'+mutation:'')
  const module=await import('./'+id+'.ts')
  const verb={Publish:'POST',Reserve:'PATCH',Discard:'DELETE',Digest:'GET',Title:'POST'}[name]
  const handler=name==='Title'?module.actions.rename:module[verb]
  async function call({user=admin,tag='"3"',job='1',body,query='',format}={}){
    const url=new URL('https://studio.invalid/jobs/'+job+query)
    const headers=new Headers()
    if(tag!==null)headers.set('if-match',tag)
    if(verb==='PATCH'){
      headers.set('content-type',format??'application/json')
      body=body??'{"quantity":4,"tenant":"q"}'
    }
    if(name==='Title')body=new URLSearchParams(body??'title=A%CC%81gua&revision=3&tenant=q&owner=other')
    const request=new Request(url,{method:verb,headers,body})
    try{
      const res=await handler({locals:{user},url,request,params:{id:job}})
      if(res instanceof Response)return {status:res.status,headers:res.headers,data:res.status===204?null:await res.json()}
      return {status:res.status??200,data:res}
    }catch(e){
      if(e.status)return {status:e.status}
      if(mutation&&e.cause?.code==='22P02')return {status:500}
      if(e.cause?.code==='23514'||e.code==='23514')return {status:503}
      throw e
    }
  }
  const defects=new Set()
  let checks=0
  const verify=(condition,label)=>{checks++;if(!condition)defects.add(label)}
  await reset()
  const original=await all()
  verify((await call({user:null,body:verb==='PATCH'?'{':undefined})).status===401,'login')
  const reader={...admin,role:'reader'}
  if(name==='Digest'){
    const a=await call({user:reader,query:'?size=2&tenant=q'})
    verify(a.status===200&&a.data.next===4&&a.data.items.map(x=>x.id).join(',')==='3,4','page')
    verify(a.headers.get('cache-control')==='private, no-store','caching')
    const b=await call({query:'?size=2&after=4'})
    verify(b.data.items.map(x=>x.id).join(',')==='5'&&b.data.next===null,'isolation')
    for(const q of ['?size=2&size=3','?size=01','?size=-1','?size=41','?after=1.2'])
      verify((await call({query:q})).status===400,'query')
  }else{
    verify((await call({user:reader})).status===403,'role')
    verify((await call({job:'01'})).status===400,'route')
    const conflict=['Title','Reserve'].includes(name)?409:412
    verify((await call({job:'2'})).status===conflict,'owner')
    verify((await call({job:'3',tag:'"4"',body:name==='Title'?'revision=4&title=Edited':undefined})).status===conflict,'phase')
    if(['Publish','Discard'].includes(name)){
      verify((await call({tag:null})).status===428,'required')
      verify((await call({tag:'W/"3"'})).status===400,'strong')
      verify((await call({tag:'"9"'})).status===412,'stale')
    }
    if(name==='Title'){
      verify((await call({body:'revision=3&title=+'})).status===422,'blank')
      verify((await call({body:'revision=3&title=one&title=two'})).status===400,'duplicate')
      verify((await call({body:'revision=1&title=Old'})).status===409,'stale')
    }
    if(name==='Reserve'){
      verify((await call({format:'text/plain'})).status===415,'type')
      verify((await call({body:'{'})).status===400,'parse')
      for(const quantity of [0,-1,1.5,'4',101])verify((await call({body:JSON.stringify({quantity})})).status===422,'quantity')
    }
    if(!defects.size)verify(await all()===original,'no_write')
    await reset()
    if(['Reserve','Publish'].includes(name)){
      await sql`alter table events add constraint fail_event check (action='suspend')`
      verify((await call()).status===503&&await all()===original,'rollback')
      await sql`alter table events drop constraint fail_event`
      await reset()
    }
    const pair=await Promise.all([call(),call()])
    const expected=name==='Discard'?204:200
    verify(pair.filter(r=>r.status===expected).length===1&&pair.some(r=>r.status===conflict),'race')
    const [foreign]=await sql`select count(*)::int as n from jobs where tenant='q' and title='Offsite' and revision=3 and credits=6 and phase='draft'`
    verify(foreign.n===1,'tenant')
    const result=pair.find(r=>r.status===expected)
    if(name==='Title')verify(result?.data.title==='Água'&&result.data.revision===4,'normalization')
    if(name==='Publish')verify(result?.headers.get('etag')==='"4"','etag')
    if(name==='Reserve')verify(result?.data.remaining===2,'balance')
    if(name==='Discard')verify((await sql`select id from jobs where tenant='p' and id=1`).length===0,'deleted')
    if(['Publish','Reserve'].includes(name))verify((await sql`select * from events where actor='writer' and tenant='p'`).length===1,'ledger')
  }
  if(mutation)assert(defects.has(mutation),id+' unexpectedly passed '+[...defects])
  else assert.deepEqual([...defects],[],id)
  return {name,mutation,checks,defects:[...defects]}
}
try{
  await sql`create table jobs(tenant text,id int,owner text,title text,phase text,revision int,credits int,primary key(tenant,id))`
  await sql`create table events(key text primary key,tenant text,actor text,action text)`
  const records=[]
  for(const [name,keys] of Object.entries(specs))for(const mutation of [null,...keys])records.push(await test(name,mutation))
  fs.writeFileSync('result.json',JSON.stringify(records))
}finally{await sql.end()}
