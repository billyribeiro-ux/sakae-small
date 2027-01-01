"""Drizzle ORM tenant analytics and transactional job state transitions."""
from v4_patterns import WEB,require,digest,fence,run,tag
from v4_patterns_fragments import pack
from v4_capabilities import RULES,ACTIONS,WRITE
from v4_capability_gate import STUDY, CONNECTION
from v4_variety_web import fixtures
from v4_patterns_kernels import compose
import itertools, tempfile, os, json, shutil, collections
from pathlib import Path

AGG=[
 ('hit count','count(*)',len),
 ('uncached hits','count(*) filter (where not ${events.cached})',lambda a:sum(not e['cached'] for e in a)),
 ('latest creation bucket','max(${events.created})',lambda a:max(e['created'] for e in a)),
 ('duration range','max(${events.elapsed}) - min(${events.elapsed})',lambda a:max(e['elapsed'] for e in a)-min(e['elapsed'] for e in a)),
 ('total traffic','sum(${events.bytes})',lambda a:sum(e['bytes'] for e in a)),
 ('distinct path count','count(distinct ${events.path})',lambda a:len({e['path'] for e in a})),
 ('slowest completed duration or zero','coalesce(max(${events.elapsed}) filter (where ${events.finished} is not null),0)',lambda a:max([e['elapsed'] for e in a if e['finished'] is not None]+[0])),
 ('traffic sent for cached requests','sum(case when ${events.cached} then ${events.bytes} else 0 end)',lambda a:sum(e['bytes'] for e in a if e['cached'])),
 ('mean latency rounded down','floor(avg(${events.elapsed}))',lambda a:sum(e['elapsed'] for e in a)//len(a)),
 ('storage in 1 KiB blocks rounding the total up','ceil(sum(${events.bytes})/1024.0)',lambda a:(sum(e['bytes'] for e in a)+1023)//1024),
 ('sum of time over 400ms per sample','sum(greatest(0,${events.elapsed}-400))',lambda a:sum(max(0,e['elapsed']-400) for e in a)),
 ('number of distinct HTTP statuses','count(distinct ${events.status})',lambda a:len({e['status'] for e in a}))]
RESTRICT=[
 ('completed only','isNotNull(events.finished)',lambda e:e['finished']!=None),
 ('downloads only','gt(events.bytes,0)',lambda e:e['bytes']>0),
 ('without /b and /c',"notInArray(events.path,['/b','/c'])",lambda e:e['path'] not in ('/b','/c')),
 ('through creation bucket 38 inclusive','lte(events.created,38)',lambda e:e['created']<=38),
 ('zero through 400 ms inclusive','between(events.elapsed,0,400)',lambda e:0<=e['elapsed']<=400),
 ('client or server errors','gte(events.status,400)',lambda e:e['status']>=400),
 ('slow requests or empty transfers','or(gt(events.elapsed,400),eq(events.bytes,0))',lambda e:e['elapsed']>400 or e['bytes']==0),
 ('without redirects','or(lt(events.status,300),gte(events.status,400))',lambda e:e['status']<300 or e['status']>=400)]
def queries():
    seed=fixtures()
    seen=set()
    for column,(rule,condition,apply),(first,x,f),(second,y,g) in compose((['path','status','created'],RESTRICT,AGG,AGG),31):
        if first==second:continue
        want={}
        for tenant in ('north','south'):
            groups=collections.defaultdict(list)
            for row in seed:
                if row['tenant']==tenant and apply(row):groups[row[column]].append(row)
            want[tenant]=[dict(bucket=k,primary=f(groups[k]),secondary=g(groups[k])) for k in sorted(groups)]
        sig=digest(want)
        if sig in seen or min(len(allrows) for allrows in want.values())<2:continue
        if any(len({r[k] for allrows in want.values() for r in allrows})<2 for k in ['primary','secondary']):continue
        seen.add(sig)
        task=(f'For the SvelteKit telemetry page, write one PostgreSQL Drizzle select using db and events. Scope to tenant, {rule}. '
              f'Group by {column} ascending. Return {column} as bucket, {first} as primary and {second} as secondary. '
              'Map both aggregates to numbers. Fields are tenant and path (text), cached (boolean), finished (nullable integer), and integer created, bytes, elapsed and status. Return the query expression only.')
        expr=f"""db.select({{
    bucket:events.{column},
    primary:sql<number>`{x}`.mapWith(Number),
    secondary:sql<number>`{y}`.mapWith(Number)
  }}).from(events)
    .where(and(eq(events.tenant,tenant),{condition}))
    .groupBy(events.{column})
    .orderBy(asc(events.{column}))"""
        yield task,expr,expr.replace('eq(events.tenant,tenant)','eq(events.tenant,events.tenant)'),want

def writes():
    for (rule,guard,yes,no),(name,desc,change,calc),(name2,desc2,change2,calc2) in compose((RULES,ACTIONS,ACTIONS),501):
        if set(k.split(':')[0] for k in change.split(','))&set(k.split(':')[0] for k in change2.split(',')):continue
        seed=dict(phase='draft',votes=3,warnings=1,retries=2,preview='proof',assignee='bee',owner='kai',pinned=False,priority=6)
        row=seed|yes
        a=calc(row) if callable(calc) else calc
        b=calc2(row) if callable(calc2) else calc2
        if all(row[k]==v for k,v in a.items()) or all(row[k]==v for k,v in b.items()):continue
        fn=name+'And'+name2.title()
        spec=(f'Inside a Drizzle PostgreSQL transaction, implement the conditional update after tx.update(jobs). '
              f'For the supplied tenant, id and revision, {desc} and {desc2} {rule}. Both changes and the guard use the original row. '
              'Increase revision by one. The current user is actor. Return just the .set and .where chain, before .returning.')
        code=WRITE.replace('NAME',fn).replace('MUTATION',change+','+change2).replace('GUARD',guard)
        bad=code.replace(','+guard+'))\n','))\n')
        if code==bad:continue
        expected=dict(allowed=row,denied=seed|no,after=row|a|b,action=fn,scenario=2)
        if all(expected['denied'][k]==row[k] for k in yes):continue
        yield spec,code,bad,expected

def fill(order,gate,fresh,ledger):
    pools={'write':enumerate(writes()),'rollup':enumerate(queries())}
    selected=[]
    for r in order:
        kind='write' if tag(r) in ('dpo_transaction','refit_drizzle_write') else 'rollup'
        for index,(q,good,bad,want) in pools[kind]:
            def serialize(c):
                if kind=='write':
                    start=c.index('.set(')
                    end=c.index('\n      .returning')
                    block=c[start:end]
                    require(good[:good.index('.set(')]+block+good[good.index('\n      .returning'):]==c,'transaction host')
                    return fence('ts',block)
                return fence('ts',c)
            row=pack(r,q,serialize(good),serialize(bad),'drizzle_'+kind)
            if gate.accept(row):
                fresh[r['id']]=row
                ledger[r['id']]=dict(kind=kind,index=index,source=digest(good),negative=digest(bad),oracle=digest(want))
                selected.append((kind,good,bad,want))
                break
        require(r['id'] in fresh,'database coverage')
    return selected

def exercise(items):
    with tempfile.TemporaryDirectory(dir='/private/tmp' if Path('/private/tmp').exists() else '/tmp',prefix='patpg-') as tmp:
        d=Path(tmp)
        (d/'node_modules').symlink_to(STUDY/'node_modules',target_is_directory=True)
        (d/'connection.ts').write_text(CONNECTION+"""
export const events=pgTable('events',{tenant:text().notNull(),id:integer().notNull(),elapsed:integer().notNull(),
 path:text().notNull(),bytes:integer().notNull(),status:integer().notNull(),created:integer().notNull(),cached:boolean().notNull(),finished:integer()})
""")
        (d/'package.json').write_text('{"type":"module"}')
        (d/'tsconfig.json').write_text(json.dumps(dict(compilerOptions=dict(module='esnext',target='es2023',moduleResolution='bundler',
                    types=['node'],strict=True,noEmit=True,skipLibCheck=True,allowImportingTsExtensions=True))))
        tasks=[]
        analytics={}
        for i,(kind,good,bad,want) in enumerate(items):
            key='job'+str(i)
            for suffix,src in [('g',good),('b',bad)]:
                if kind=='rollup':
                    src="""import {and,eq,or,lt,lte,gt,gte,between,isNotNull,notInArray,asc,sql} from 'drizzle-orm'
import {db,events} from './connection.ts'
export const query=(tenant:string)=>"""+src
                (d/(key+suffix+'.ts')).write_text(src)
            if kind=='rollup':analytics[key]=want
            else:tasks.append(dict(key=key,**want))
        (d/'tasks.json').write_text(json.dumps(tasks))
        (d/'seed.json').write_text(json.dumps([fixtures(),analytics]))
        shutil.copyfile(STUDY/'transactions.mjs',d/'transactions.mjs')
        (d/'report.mjs').write_text("""import {client} from './connection.ts'
import fs from 'node:fs'
import assert from 'node:assert/strict'
const [data, expected]=JSON.parse(fs.readFileSync('seed.json'))
await client`create table events (id integer, tenant text, path text collate "C", status integer, finished integer,
  bytes integer, elapsed integer, cached boolean, created integer)`
await client`insert into events ${client(data)}`
for(const [key,tenants] of Object.entries(expected)){
 const {query}=await import('./'+key+'g.ts')
 const bad=(await import('./'+key+'b.ts')).query
 for(const [t,rows] of Object.entries(tenants))assert.deepEqual(await query(t),rows,key)
 assert.deepEqual(await query('missing'),[])
 assert.notDeepEqual(await bad('missing'),[])
}
await client.end()
console.log(Object.keys(expected).length)
""")
        run(d,WEB/'node_modules/.bin/tsc','--pretty','false')
        run(d,'initdb','-D','db','-A','trust','-U','fixture','--encoding=UTF8','--no-locale')
        run(d,'pg_ctl','-D','db','-l','log','-o',f"-c listen_addresses='' -k {d} -c unix_socket_permissions=0700 -p 54556",'-w','start')
        try:
            env=dict(os.environ,TEST_SOCKET=str(d))
            queries=int(run(d,'node','report.mjs',env=env))
            writes=json.loads(run(d,'node','transactions.mjs',env=env))
            require(queries==len(analytics) and all(n==len(tasks) for n in writes.values()),'missing query or mutation')
            return dict(queries=queries,writes=writes)
        finally:run(d,'pg_ctl','-D','db','-m','fast','-w','stop')

