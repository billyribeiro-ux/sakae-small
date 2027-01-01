import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import {client,db,jobs} from './connection.ts'
const tasks=JSON.parse(readFileSync('./tasks.json','utf8'))
const result={checked:0,controls:0,rollbacks:0,races:0,tenant:0,stale:0,denied:0}
const query=async()=> (await client`select * from jobs order by tenant`).map(r=>({...r}))
const records=async()=> (await client`select * from outbox order by event`).map(r=>({...r}))
const fixture=async state=>{
 await client`delete from jobs`
 await client`delete from outbox`
 const rows=['red','teal'].map(tenant=>({...state,tenant,id:3,revision:7}))
 await db.insert(jobs).values(rows)
 return rows
}
try{
 await client`create table jobs(tenant text,id int,revision int,phase text,votes int,warnings int,retries int,preview text,assignee text,owner text,pinned boolean,priority int, primary key(tenant,id))`
 await client`create table outbox(event text primary key,tenant text,id int,actor text,action text)`
 for (const {key,allowed,denied,after,action,scenario} of tasks){
  const good=(await import('./'+key+'g.ts'))[action]
  const bad=(await import('./'+key+'b.ts'))[action]
  const call=(f,event='first',rev=7)=>f('red',3,rev,'ash',event)
  const changed=[{...after,tenant:'red',id:3,revision:8},{...allowed,tenant:'teal',id:3,revision:7}]
  const log=[{event:'first',tenant:'red',id:3,actor:'ash',action}]
  const original=await fixture(allowed)
  assert.equal(await call(good,'stale',5),null)
  assert.deepEqual(await query(),original)
  result.stale++
  assert.equal(await call(good),8,key)
  assert.deepEqual(await query(),changed,key)
  assert.deepEqual(await records(),log)
  result.tenant++
  const unavailable=await fixture(denied)
  assert.equal(await call(good),null,key)
  assert.deepEqual(await query(),unavailable)
  assert.deepEqual(await records(),[])
  result.denied++
  await fixture(allowed)
  await client`insert into outbox(event) values ('used')`
  await assert.rejects(call(good,'used'),e=>(e.cause??e).code==='23505')
  assert.deepEqual(await query(),original)
  assert.equal((await records()).length,1)
  result.rollbacks++
  await fixture(allowed)
  const race=await Promise.all([call(good,'left'),call(good,'right')])
  assert.equal(race.filter(n=>n===8).length,1)
  assert.equal(race.filter(n=>n===null).length,1)
  assert.deepEqual(await query(),changed)
  assert.equal((await records()).length,1)
  result.races++
  result.checked++
  await fixture(scenario===2?denied:allowed)
  assert.equal(await call(bad,'first',scenario===1?5:7),8)
  if(scenario===0)assert.equal((await query())[1].revision,8)
  else if(scenario===3)assert.deepEqual(await records(),[])
  else assert.equal((await query())[0].revision,8)
  result.controls++
 }
 console.log(JSON.stringify(result))
} finally{await client.end()}
