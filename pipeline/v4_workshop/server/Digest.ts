import { error,json,type RequestHandler } from '@sveltejs/kit'
import { and,asc,eq,gt } from 'drizzle-orm'
import { db,jobs } from './connection.ts'

export const GET:RequestHandler=async({url,locals})=>{
  const actor=locals.user
  if(!actor)error(401,'Sign in')
  function integer(field:string,fallback:string){
    const values=url.searchParams.getAll(field)
    const raw=values[0]??fallback
    if(values.length>1||!/^(0|[1-9]\d{0,8})$/.test(raw))error(400,'Invalid '+field)
    return Number(raw)
  }
  const after=integer('after','0')
  const size=integer('size','12')
  if(size<1||size>40)error(400,'Invalid size')
  const rows=await db.select({id:jobs.id,title:jobs.title})
    .from(jobs).where(and(eq(jobs.tenant,actor.tenant),eq(jobs.phase,'published'),gt(jobs.id,after)))
    .orderBy(asc(jobs.id)).limit(size+1)
  const items=rows.slice(0,size)
  return json({items,next:rows.length>size?items[size-1].id:null},
    {headers:{'cache-control':'private, no-store'}})
}
