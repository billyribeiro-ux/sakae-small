import { error,json,type RequestHandler } from '@sveltejs/kit'
import { and,eq,sql } from 'drizzle-orm'
import { db,events,jobs } from './connection.ts'

export const POST:RequestHandler=async({locals,params,request})=>{
  const actor=locals.user
  if(!actor)error(401,'Sign in')
  if(actor.role!=='editor')error(403,'Editor required')
  const token=request.headers.get('if-match')
  if(token===null)error(428,'Revision required')
  if(!/^"[1-9]\d{0,8}"$/.test(token))error(400,'Invalid revision')
  if(!params.id || !/^[1-9]\d{0,8}$/.test(params.id))error(400,'Invalid id')
  const revision=Number(token.slice(1,-1))
  const id=Number(params.id)
  const saved=await db.transaction(async tx=>{
    const [row]=await tx.update(jobs).set({phase:'published',revision:sql`${jobs.revision} + 1`})
      .where(and(eq(jobs.id,id),eq(jobs.tenant,actor.tenant),eq(jobs.owner,actor.id),
                 eq(jobs.phase,'draft'),eq(jobs.revision,revision)))
      .returning({id:jobs.id,revision:jobs.revision})
    if(!row)error(412,'Draft changed or unavailable')
    await tx.insert(events).values({key:[actor.tenant,id,revision,'publish'].join('/'),
      tenant:actor.tenant,actor:actor.id,action:'publish'})
    return row
  })
  return json(saved,{headers:{etag:'"'+saved.revision+'"'}})
}
