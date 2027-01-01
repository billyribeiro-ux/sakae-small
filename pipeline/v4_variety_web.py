"""V4 browser and database exercises. Reference modules use the same exports as the trained code."""
from pathlib import Path
import json, itertools, math, re, tempfile, shutil, os
from v4_quality import ROOT
from v4_workshop_gate import WEB, STUDY, run
import v4_integrations as integration
import v4_capabilities as cap

# Typed query results have different disclosure contracts. Every query is tested against PostgreSQL.
VIEWS=[
 ('low-latency overview','id and duration in elapsed','id:events.id,elapsed:events.elapsed',['id','elapsed']),
 ('slow request console','path and elapsed time','path:events.path,elapsed:events.elapsed',['path','elapsed']),
 ('latest activity list','id, path and HTTP status','id:events.id,path:events.path,status:events.status',['id','path','status']),
 ('history export','id and cache state','id:events.id,cached:events.cached',['id','cached']),
 ('bandwidth inspector','id, path and bytes','id:events.id,path:events.path,bytes:events.bytes',['id','path','bytes']),
 ('small response chart','bytes and cache state','bytes:events.bytes,cached:events.cached',['bytes','cached']),
 ('status drilldown','id, status and bytes','id:events.id,status:events.status,bytes:events.bytes',['id','status','bytes']),
 ('status histogram input','status and elapsed','status:events.status,elapsed:events.elapsed',['status','elapsed']),
 ('alphabetical index','path and cache state','path:events.path,cached:events.cached',['path','cached']),
 ('reverse directory','path, status and elapsed','path:events.path,status:events.status,elapsed:events.elapsed',['path','status','elapsed'])]
PRED=[lambda e:e['status']<300,lambda e:e['status']>=500,lambda e:e['status']==429,
      lambda e:e['finished'] is None,lambda e:e['finished'] is not None,lambda e:e['elapsed']>400,
      lambda e:not e['cached'],lambda e:e['cached'],lambda e:400<=e['status']<=499,
      lambda e:e['bytes']>0,lambda e:e['bytes']==0,lambda e:300<=e['status']<=399]

def fixtures():
    import random
    rng=random.Random(3001)
    return [dict(id=i,tenant='north' if i%5 else 'south',path='/'+rng.choice(['a','b','c','d','e']),
          status=rng.choice([200,204,302,307,400,403,429,500,503]),finished=None if i%3 else 1,
          bytes=rng.choice([0,0,0,1,205,610,1234,3800]),elapsed=rng.choice([0,20,105,400,401,650,985]),
          cached=bool(i%2),created=i//4) for i in range(1,245)]

def endpoint(key):
    i,j=divmod(int(key.split('_')[-1]),12)
    what,condition,*_=integration.FILTERS[i]
    order,sorting,_=integration.SORTS[j]
    title,cols,select,fields=VIEWS[j]
    # Cross-cutting scope changes which data may reach the UI, not just its presentation.
    rules=[
        ('exclude zero-duration samples','gt(events.elapsed,0)',lambda e:e['elapsed']>0),
        ('require a nonnegative duration below 650 ms','between(events.elapsed,0,649)',lambda e:0<=e['elapsed']<650),
        ('omit path /a',"ne(events.path,'/a')",lambda e:e['path']!='/a'),
        ('ignore transfers above 1 KiB','lte(events.bytes,1024)',lambda e:e['bytes']<=1024),
        ('omit diagnostic paths /c and /e',"notInArray(events.path,['/c','/e'])",lambda e:e['path'] not in ('/c','/e')),
        ('use only path /d',"eq(events.path,'/d')",lambda e:e['path']=='/d'),
        ('include only paths /a and /b',"inArray(events.path,['/a','/b'])",lambda e:e['path'] in ('/a','/b')),
        ('exclude the first ten creation buckets','gte(events.created,10)',lambda e:e['created']>=10),
        ('restrict creation bucket to 5 through 38','between(events.created,5,38)',lambda e:5<=e['created']<=38),
        ('skip paths /b and /d',"notInArray(events.path,['/b','/d'])",lambda e:e['path'] not in ('/b','/d')),
        ('drop response times exactly equal to the 400 ms threshold','ne(events.elapsed,400)',lambda e:e['elapsed']!=400),
        ('restrict to recent creation buckets above 28','gt(events.created,28)',lambda e:e['created']>28)]
    for offset in range(len(rules)):
        rule,where,predicate=rules[(i+5*j+offset+(4 if (i,j)==(11,1) else 0))%len(rules)]
        def selected(e):return PRED[i](e) and predicate(e)
        data=fixtures()
        if all(any(selected(e) and e['tenant']==tenant for e in data) for tenant in ('north','south')) and any(PRED[i](e) and not predicate(e) for e in data):break
    else: raise ValueError(key)
    imports=', '.join(sorted({'and','asc','eq'}|set(re.findall(r'(\w+)\(',condition+where+sorting))))
    q=(f'SvelteKit GET for the {title}. Return a JSON list of {what}, {order} first (tie by ascending id), '
       f'and {rule}. Expose only {cols}. Use Drizzle db and events from ./connection.ts. '
       'Scope to locals.tenant or throw 401. Require one canonical limit from 1 to 80 if supplied (400 otherwise), default 20. Disable caching.')
    body="""import { error, json, type RequestHandler } from '@sveltejs/kit'
import { IMPORTS } from 'drizzle-orm'
import { db, events } from './connection.ts'

export const GET: RequestHandler = async ({ locals, url }) => {
  const tenant = locals.tenant
  if (!tenant) error(401, 'Authentication required')
  const limits = url.searchParams.getAll('limit')
  const raw = limits[0] ?? '20'
  if (limits.length > 1 || !/^[1-9][0-9]?$/.test(raw) || Number(raw)>80) error(400,'Invalid limit')
  const records = await db.select({SELECT}).from(events)
    .where(and(eq(events.tenant,tenant), CONDITION, SCOPE))
    .orderBy(ORDER,asc(events.id))
    .limit(Number(raw))
  return json(records,{headers:{'cache-control':'private, no-store'}})
}"""
    for k,v in [('IMPORTS',imports),('SELECT',select),('CONDITION',condition),('SCOPE',where),('ORDER',sorting)]:body=body.replace(k,v)
    order_key=['elapsed','created','bytes','status','path'][j//2]
    def expected(tenant):
        items=[e for e in data if selected(e) and e['tenant']==tenant]
        items.sort(key=lambda e:e[order_key],reverse=j in (1,2,4,6,9))
        return [{f:e[f] for f in fields} for e in items]
    return q,body,body.replace('eq(events.tenant,tenant)','eq(events.tenant,events.tenant)'),{t:expected(t) for t in ('north','south')}

def check_endpoints(keys):
    with tempfile.TemporaryDirectory(dir='/private/tmp' if Path('/private/tmp').is_dir() else '/tmp',prefix='v4q-') as tmp:
        d=Path(tmp)
        (d/'node_modules').symlink_to(STUDY/'node_modules',target_is_directory=True)
        (d/'connection.ts').write_text("""import postgres from 'postgres'
import {drizzle} from 'drizzle-orm/postgres-js'
import {boolean,integer,text,pgTable} from 'drizzle-orm/pg-core'
declare global { namespace App { interface Locals { tenant?:string } } }
export const client=postgres({host:process.env.TEST_SOCKET!,user:'fixture',database:'postgres',port:54567,max:2})
export const db=drizzle(client)
export const events=pgTable('events',{tenant:text().notNull(),id:integer().notNull(),elapsed:integer().notNull(),
  path:text().notNull(),bytes:integer().notNull(),status:integer().notNull(),created:integer().notNull(),cached:boolean().notNull(),finished:integer()})
""")
        (d/'package.json').write_text('{"type":"module"}')
        (d/'tsconfig.json').write_text(json.dumps(dict(compilerOptions=dict(module='esnext',target='es2023',moduleResolution='bundler',
            types=['node'],strict=True,noEmit=True,skipLibCheck=True,allowImportingTsExtensions=True))))
        cases={}
        for key in keys:
            _,good,bad,expected=endpoint(key)
            (d/(key+'.ts')).write_text(good)
            (d/(key+'bad.ts')).write_text(bad)
            cases[key]=expected
        if len(set(json.dumps(v) for v in cases.values()))!=len(keys):raise ValueError('Equivalent database cases')
        (d/'rows.json').write_text(json.dumps([fixtures(),cases]))
        (d/'run.mjs').write_text("""import {client} from './connection.ts'
import fs from 'node:fs'
import assert from 'node:assert/strict'
const [data, cases]=JSON.parse(fs.readFileSync('rows.json'))
await client`create table events (id integer, tenant text, path text collate "C", status integer, finished integer,
  bytes integer, elapsed integer, cached boolean, created integer)`
await client`insert into events `.replace_during_build
let passed=0,caught=0,checks=0
for(const [name,expect] of Object.entries(cases)){
 const {GET}=await import('./'+name+'.ts')
 const bad=(await import('./'+name+'bad.ts')).GET
 const event=(tenant,query)=>({locals:{tenant},url:new URL('https://local.invalid/feed'+query)})
 for(const [tenant,search,status] of [[null,'',401],['north','?limit=81',400],['north','?limit=0',400],['south','?limit=01',400],['north','?limit=1&limit=3',400],['north','?limit=1e1',400]]){
   await assert.rejects(GET(event(tenant,search)),e=>e.status===status)
   checks++
 }
 let found=false
 for(const tenant of ['north','south']){
   for(const [query,n] of [['',20],['?limit=1',1],['?limit=80',80]]){
     const response=await GET(event(tenant,query))
     assert.equal(response.status,200)
     assert.equal(response.headers.get('cache-control'),'private, no-store')
     assert.deepEqual(await response.json(),expect[tenant].slice(0,n),name)
     checks++
   }
   const wrong=await bad(event(tenant,'?limit=80'))
   if(JSON.stringify(await wrong.json())!==JSON.stringify(expect[tenant].slice(0,80)))found=true
 }
 passed++
 if(found)caught++
}
await client.end()
console.log(JSON.stringify({passed,caught,checks}))
""".replace('events `.replace_during_build','events '+chr(36)+'{client(data)}`'))
        run(d,WEB/'node_modules/.bin/tsc','--pretty','false')
        run(d,'initdb','-D','db','-A','trust','-U','fixture','--encoding=UTF8','--no-locale')
        run(d,'pg_ctl','-D','db','-l','log','-o',f"-c listen_addresses='' -k {d} -c unix_socket_permissions=0700 -p 54567",'-w','start')
        try:
            result=json.loads(run(d,'node','run.mjs',env=dict(os.environ,TEST_SOCKET=str(d))))
            if result!=dict(passed=len(keys),caught=len(keys),checks=len(keys)*12):raise ValueError(result)
            return result
        finally:run(d,'pg_ctl','-D','db','-m','fast','-w','stop')

def transactions():
    for row,good,_,spec in cap.writes():
        if 'messages' not in row:continue
        start=good.index('.set(')
        end=good.index('\n      .returning')
        q=(f"Drizzle {spec['action']}. "+row['messages'][0]['content'].split('On jobs, ')[1].split(' Return null')[0]+
           '. Increment revision. Write the .set and .where chain after tx.update(jobs) using tenant, id, revision, actor.')
        snippet=good[start:end]
        if good.count(snippet)!=1:raise ValueError(row['id'])
        yield row['id'],(q,snippet)

def compute():
    for row,good,_,_,_ in cap.gpu():
        if 'messages' not in row:continue
        desc=row['messages'][0]['content'].split('threads. ')[1].split(' Group')[0]
        q='WGSL kernel tail. Given v:vec3f and x:f32 already clamped from w, '+desc.replace('Map clamped w to t','map x to t')+' Store vec4f(point,t) in outputData[i]. Return the statements after bounds validation.'
        if 'sqrt(x)' in good:q+=' A quarter input must produce half progress, including during reverse scrubbing.'
        yield row['id'],(q,good.split('  let t = ',1)[0],good[good.index('let t = '):].rsplit('}',1)[0].strip())


def query(key):
    q,code,_,_=endpoint(key)
    brief=q.split(' Use Drizzle')[0]
    if 'list of redirects' in brief:brief+=' Include both endpoints of the HTTP redirect status band, 300 through 399.'
    return (brief+' Write the Drizzle query expression using db, events, tenant and the validated decimal limit string raw. Restrict to tenant.',
            code.split('const records = await ')[1].split('\n  return json')[0])

# Deliberately legible processing across aspect ratios. Each mix changes the emitted pixels.
INK=[
('a diagonal sunset wash','clamp(.5+.6*(p.x+p.y),0.,1.)','vec3(.69,.12,.19)','vec3(1.,.83,.42)'),
('a moving interference pattern','(.5+.5*sin(26.*p.x+phase)*cos(16.*p.y))','vec3(.52,.36,.84)','vec3(.99,.96,.77)'),
('a luminous edge over wine enamel','exp(-12.*abs(d))','vec3(.6,.05,.19)','vec3(1.,.89,.73)'),
('radial copper rings','(.5+.5*cos(length(p)*35.-phase))','vec3(.53,.23,.12)','vec3(.96,.74,.46)'),
('a horizontal scanning beam','exp(-32.*abs(p.y-.18*sin(phase)))','vec3(.52,.69,.69)','vec3(1.,1.,.81)'),
('a woven textile check','step(0.,cos(p.x*32.)*sin(p.y*30.))','vec3(.48,.35,.39)','vec3(.94,.64,.43)'),
('a sharp horizontal horizon','smoothstep(-.03,.03,p.y)','vec3(.62,.8,.85)','vec3(.92,.24,.12)'),
('a moving pool of light','1.-smoothstep(.05,.58,length(p-.23*vec2(cos(phase),sin(phase))))','vec3(.61,.45,.78)','vec3(1.,.91,.41)'),
('a stepped print gradient','floor(4.*clamp(.5+.7*p.y,0.,1.))/4.','vec3(.51,.36,.68)','vec3(1.,.79,.47)'),
('diagonal silver filaments','pow(abs(sin(23.*(p.x-p.y))),8.)','vec3(.48,.57,.64)','vec3(.96,.99,.99)'),
('a pair of split-color panels','smoothstep(-.01,.01,p.x+.12*p.y)','vec3(.98,.3,.17)','vec3(.54,.9,.88)'),
('a reflective moving band','smoothstep(.4,.94,cos(11.*(p.y+.22*p.x)-phase))','vec3(.48,.39,.78)','vec3(.97,.93,.86)')]

def shader(key):
    i,j=divmod(int(key.split('_')[-1]),12)
    name,field=integration.FIELDS[i]
    motion,warp=integration.WARPS[j]
    brief,mix,c0,c1=INK[(i+5*j)%len(INK)]
    q=f'GLSL ES 3.00 motion study. Draw a {name} using {brief} on ink black, then {motion}. Antialias with derivatives. Use uniforms vec2 resolution and float phase, preserving aspect ratio.'
    code=f"""#version 300 es
precision highp float;
uniform vec2 resolution;
uniform float phase;
out vec4 result;
void main() {{
    vec2 p=(2.*gl_FragCoord.xy-resolution)/max(1.,min(resolution.x,resolution.y));
    {warp}
    float d={field};
    float band=max(fwidth(d),.0001);
    vec3 ink=mix({c0},{c1},{mix});
    result=vec4(mix(ink,vec3(.039,.045,.075),smoothstep(-band,band,d)),1.);
}}"""
    return q,code

def check_glsl(keys):
    programs=[[key,shader(key)[1]] for key in keys]
    import subprocess
    driver=(WEB/'shaders.cjs').read_text()
    if driver.count('assert.equal(results.length,144)')!=1:raise ValueError('Shader driver changed')
    driver=driver.replace('assert.equal(results.length,144)','assert.equal(results.length,programs.length)')
    data=json.loads(subprocess.check_output(['node','-e',driver],input=json.dumps(programs),text=True,cwd=WEB,timeout=160))
    if [r['id'] for r in data['results']]!=list(keys) or len({str(r['frames']) for r in data['results']})!=len(keys):
        raise ValueError('Missing or duplicate render')
    return data

