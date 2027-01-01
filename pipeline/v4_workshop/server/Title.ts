import { error,fail,type Actions } from '@sveltejs/kit'
import { and,eq,sql } from 'drizzle-orm'
import { db,jobs } from './connection.ts'

export const actions={
  rename:async({locals,params,request})=>{
    const actor=locals.user
    if(!actor)error(401,'Sign in')
    if(actor.role!=='editor')error(403,'Forbidden')
    const fields=await request.formData()
    const titles=fields.getAll('title')
    const value=titles[0]
    if(titles.length!==1||typeof value!=='string')return fail(400,{invalid:'title'})
    const title=value.normalize('NFC').trim()
    if(!title||[...title].length>64||/[\u0000-\u001f]/u.test(title))return fail(422,{invalid:'title'})
    const token=fields.get('revision')
    if(typeof token!=='string'||!/^[1-9]\d{0,8}$/.test(token)||fields.getAll('revision').length!==1)
      return fail(400,{invalid:'revision'})
    if(!params.id||!/^[1-9]\d{0,8}$/.test(params.id))return fail(400,{invalid:'id'})
    const [saved]=await db.update(jobs).set({title,revision:sql`${jobs.revision}+1`})
      .where(and(eq(jobs.tenant,actor.tenant),eq(jobs.owner,actor.id),eq(jobs.phase,'draft'),
                 eq(jobs.id,Number(params.id)),eq(jobs.revision,Number(token))))
      .returning({title:jobs.title,revision:jobs.revision})
    if(!saved)return fail(409,{conflict:true})
    return {ok:true,...saved}
  }
} satisfies Actions
