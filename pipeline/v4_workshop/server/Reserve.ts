import { error,json,type RequestHandler } from '@sveltejs/kit'
import { and,eq,gte,sql } from 'drizzle-orm'
import { db,events,jobs } from './connection.ts'

export const PATCH:RequestHandler=async({locals,params,request})=>{
  const actor=locals.user
  if(!actor)error(401,'Authentication required')
  if(actor.role!=='editor')error(403,'Editor required')
  const id=params.id
  if(!id||!/^[1-9]\d{0,8}$/.test(id))error(400,'Invalid job')
  if(request.headers.get('content-type')?.split(';')[0].trim()!=='application/json')
    error(415,'Expected JSON')
  const body:unknown=await request.json().catch(()=>null)
  if(typeof body!=='object'||!body||!('quantity' in body))error(400,'Invalid body')
  const amount=body.quantity
  if(typeof amount!=='number'||!Number.isInteger(amount)||amount<1||amount>100)error(422,'Invalid quantity')
  const remaining=await db.transaction(async tx=>{
    const [saved]=await tx.update(jobs).set({credits:sql`${jobs.credits} - ${amount}`})
      .where(and(eq(jobs.tenant,actor.tenant),eq(jobs.id,Number(id)),eq(jobs.owner,actor.id),
           eq(jobs.phase,'draft'),gte(jobs.credits,amount))).returning({credits:jobs.credits})
    if(!saved)error(409,'Reservation declined')
    await tx.insert(events).values({key:crypto.randomUUID(),actor:actor.id,tenant:actor.tenant,action:'reserve'})
    return saved.credits
  })
  return json({remaining})
}
