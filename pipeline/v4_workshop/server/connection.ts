import postgres from 'postgres'
import { drizzle } from 'drizzle-orm/postgres-js'
import { pgTable,text,integer,primaryKey } from 'drizzle-orm/pg-core'

declare global {
  namespace App {
    interface Locals { user?:{tenant:string;id:string;role:'reader'|'editor'} }
  }
}
export const jobs=pgTable('jobs',{
  tenant:text().notNull(),id:integer().notNull(),owner:text().notNull(),
  title:text().notNull(),phase:text().notNull(),revision:integer().notNull(),credits:integer().notNull()
},t=>[primaryKey({columns:[t.tenant,t.id]})])
export const events=pgTable('events',{
  key:text().primaryKey(),tenant:text().notNull(),actor:text().notNull(),action:text().notNull()
})
const host=process.env.TEST_SOCKET
if(!host || !host.startsWith('/'))throw Error('This isolated fixture requires a Unix socket')
export const sqlClient=postgres({host,port:54562,database:'postgres',user:'fixture',max:4,onnotice:()=>{}})
export const db=drizzle(sqlClient)
