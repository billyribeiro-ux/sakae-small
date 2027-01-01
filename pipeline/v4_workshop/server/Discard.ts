import { error,type RequestHandler } from '@sveltejs/kit'
import { and,eq } from 'drizzle-orm'
import { db,jobs } from './connection.ts'

export const DELETE:RequestHandler=async({locals,params,request})=>{
  const principal=locals.user
  if(!principal)error(401,'Sign in')
  if(principal.role!=='editor')error(403,'Editing denied')
  if(!params.id||!/^[1-9]\d{0,8}$/.test(params.id))error(400,'Invalid route')
  const tag=request.headers.get('if-match')
  if(!tag)error(428,'Missing precondition')
  if(!/^"[1-9]\d{0,8}"$/.test(tag))error(400,'Expected a single strong validator')
  const removed=await db.delete(jobs)
    .where(and(eq(jobs.tenant,principal.tenant),eq(jobs.owner,principal.id),
      eq(jobs.phase,'draft'),eq(jobs.id,Number(params.id)),eq(jobs.revision,Number(tag.slice(1,-1)))))
    .returning({id:jobs.id})
  if(removed.length!==1)error(412,'Resource changed or unavailable')
  return new Response(null,{status:204})
}
