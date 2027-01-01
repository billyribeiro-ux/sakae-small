"""Test exact sources before constructing the training files. All test programs are local authored fixtures."""
from pathlib import Path
import json, tempfile, subprocess, shutil, sys, os
from v4_quality import ROOT,fingerprint
from v4_workshop_cases import HERE,FRONT
WEB=ROOT/'toolchains/v4/web'
STUDY=WEB.parent/'study'
REPORT=ROOT/'reports'
def run(dir,*cmd,env=None,timeout=240):
    proc=subprocess.run(cmd,cwd=dir,capture_output=True,text=True,timeout=timeout,env=env)
    if proc.returncode:
        print(proc.stdout[-2600:],proc.stderr[-8000:],flush=True)
        raise RuntimeError('Failed '+str(cmd))
    return proc.stdout
def variants(items):
    for u in items:
        yield u.name,u.source
        for i,(key,*_) in enumerate(u.tests):yield u.name+'_'+key,u.mutated(i)
def web(d,build=True):
    if not (d/'node_modules').exists():(d/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
    shutil.copyfile(WEB/'package.json',d/'package.json')
    shutil.copyfile(HERE/'probes/entry.ts',d/'entry.ts')
    imports=[]
    names=[]
    for name,source in variants(FRONT):
        (d/(name+'.svelte')).write_text(source+'\n')
        imports.append(f"import {name} from './{name}.svelte'")
        names.append(name)
    (d/'cases.ts').write_text('\n'.join(imports)+'\nexport const cases={'+','.join(names)+'}\n')
    (d/'index.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Studio</title><style>body{margin:0}*{box-sizing:border-box}</style><div id="work"></div><script type="module" src="/entry.ts"></script></html>')
    (d/'vite.config.ts').write_text("""import {defineConfig} from 'vite-plus'
import {svelte} from '@sveltejs/vite-plugin-svelte'
export default defineConfig({plugins:[svelte({compilerOptions:{runes:true}})]})""")
    (d/'tsconfig.json').write_text(json.dumps(dict(contentMappers=[dict(package='@sveltejs/ts-content-mapper')],
        compilerOptions=dict(module='esnext',target='es2023',strict=True,moduleResolution='bundler',skipLibCheck=True,
            allowImportingTsExtensions=True,noEmit=True,verbatimModuleSyntax=True),include=['*.svelte','entry.ts','cases.ts'])))
    if build:
        run(d,WEB/'node_modules/.bin/tsc','--noEmit','--runExternalCode')
        print(run(d,WEB/'node_modules/.bin/svelte-check','--tsconfig','./tsconfig.json','--fail-on-warnings')[-200:],flush=True)
        print(run(d,WEB/'node_modules/.bin/vp','build')[-280:],flush=True)
    (d/'spec.json').write_text(json.dumps({u.name:[r[0] for r in u.tests] for u in FRONT}))
    if (HERE/'probes/views.cjs').is_file():
        shutil.copyfile(HERE/'probes/views.cjs',d/'views.cjs')
        result=run(d,'node','views.cjs',str(REPORT/'v4_browser'),timeout=600)
        print(result[-500:],flush=True)
        return json.loads((d/'out.json').read_text())

if __name__=='__main__':
    d=Path(sys.argv[2]).resolve()
    d.mkdir(exist_ok=True,parents=True)
    if sys.argv[1] in ('web','replay'):
        web(d,sys.argv[1]=='web')


def database(dest):
    from v4_workshop_cases import BACK
    with tempfile.TemporaryDirectory(dir='/private/tmp' if Path('/private/tmp').is_dir() else '/tmp',prefix='studio-') as t:
        d=Path(t)
        (d/'node_modules').symlink_to(STUDY/'node_modules',target_is_directory=True)
        (d/'package.json').write_text('{"type":"module"}')
        shutil.copyfile(HERE/'server/connection.ts',d/'connection.ts')
        shutil.copyfile(HERE/'probes/server.mjs',d/'server.mjs')
        for name,body in variants(BACK):(d/(name+'.ts')).write_text(body+'\n')
        (d/'spec.json').write_text(json.dumps({u.name:[r[0] for r in u.tests] for u in BACK}))
        (d/'tsconfig.json').write_text(json.dumps(dict(compilerOptions=dict(target='es2023',module='esnext',
            moduleResolution='bundler',types=['node'],allowImportingTsExtensions=True,noEmit=True,strict=True,skipLibCheck=True))))
        run(d,WEB/'node_modules/.bin/tsc','--pretty','false')
        version=run(d,'postgres','--version').strip()
        run(d,'initdb','-D','db','-A','trust','-U','fixture','--encoding=UTF8','--no-locale')
        run(d,'pg_ctl','-D','db','-l','log','-o',f"-c listen_addresses='' -k {d} -c unix_socket_permissions=0700 -p 54562",'-w','start')
        try:
            run(d,'node','server.mjs',env=dict(os.environ,TEST_SOCKET=str(d)),timeout=100)
            records=json.loads((d/'result.json').read_text())
        finally:run(d,'pg_ctl','-D','db','-m','fast','-w','stop')
        result=dict(engine=version,records=records,assertions=sum(i['checks'] for i in records))
        print(version,'checks',result['assertions'])
        (dest/'db.json').write_text(json.dumps(result))
        return result
if __name__=='__main__' and sys.argv[1]=='database':database(d)


def systems(dest):
    from v4_workshop_cases import SYSTEMS
    src=[]
    for name,source in variants(SYSTEMS):
        src.append(f'mod {name} {{\n'+source+'\n}')
    (dest/'regress.rs').write_text('\n'.join(src))
    run(dest,'rustc','--edition=2024','--test','-Dwarnings','regress.rs','-o','regress')
    records=[]
    for u in SYSTEMS:
        for mutation in [None]+[t[0] for t in u.tests]:
            prefix=u.name+('_'+mutation if mutation else '')+'::'
            r=subprocess.run([dest/'regress','--exact',*[prefix+item[0] for item in u.tests]],capture_output=True,text=True,timeout=8)
            if mutation:
                if r.returncode!=101 or f'test {prefix}{mutation} ... FAILED' not in r.stdout:raise RuntimeError(r.stdout)
            elif r.returncode or '2 passed; 0 failed' not in r.stdout:raise RuntimeError(r.stdout)
            records.append(dict(name=u.name,mutation=mutation,run=2,failures=r.stdout.count(' ... FAILED')))
    print(len(records),'modules')
    (dest/'rust.json').write_text(json.dumps(dict(records=records,version=run(dest,'rustc','--version').strip())))
if __name__=='__main__' and sys.argv[1]=='systems':systems(d)

def engine(dest):
    from v4_engine_units import ENGINES
    d=dest/'engine'
    d.mkdir(exist_ok=True)
    if not (d/'node_modules').exists():(d/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
    (d/'package.json').write_text('{"type":"module"}')
    (d/'tsconfig.json').write_text(json.dumps(dict(compilerOptions=dict(target='es2023',module='esnext',
            moduleResolution='bundler',noEmit=True,strict=True,skipLibCheck=True))))
    for name,body in variants(ENGINES):(d/(name+'.ts')).write_text(body+'\n')
    run(d,WEB/'node_modules/.bin/tsc','--pretty','false')
    src=["import * as THREE from 'three'","import assert from 'node:assert/strict'","const records=[]"]
    for u in ENGINES:
        for mutation in [None]+[t[0] for t in u.tests]:
            mod=u.name+('_'+mutation if mutation else '')
            src.append("{const m=await import('./"+mod+".ts'); const failures=[]")
            for key,_,_,_,test in u.tests:
                src.append("try {"+test+"}catch(e){if(e.code!=='ERR_ASSERTION')throw e;failures.push('"+key+"')}")
            src.append("assert("+("failures.includes('"+mutation+"')" if mutation else "failures.length===0")+",'"+mod+"');records.push({name:'"+u.name+"',mutation:"+json.dumps(mutation)+",failures})}")
    src.append("console.log(JSON.stringify(records))")
    (d/'run.mjs').write_text('\n'.join(src))
    records=json.loads(run(d,'node','run.mjs'))
    (dest/'engine.json').write_text(json.dumps(dict(records=records)))
    print('Engine checks',len(records)*2)
if __name__=='__main__' and sys.argv[1]=='engine':engine(d)

def inventory():
    sources=[HERE.parent/f for f in ['v4_workshop_gate.py','v4_workshop_cases.py','v4_engine_units.py']]
    sources+=list(f for f in HERE.rglob('*') if f.is_file())
    sources+=[ROOT/'runtime/references/Orbit.svelte',WEB/'pnpm-lock.yaml',STUDY/'pnpm-lock.yaml']
    return {str(f.relative_to(ROOT)):fingerprint(f) for f in sorted(sources)}

def validate(data):
    from v4_workshop_cases import BACK,SYSTEMS
    from v4_engine_units import ENGINES
    if data['sources']!=inventory():raise ValueError('Workshop source changed')
    for group,units in [('web',FRONT),('server',BACK),('systems',SYSTEMS),('engine',ENGINES)]:
        expected={(u.name,k) for u in units for k in [None]+[row[0] for row in u.tests]}
        observed=set()
        for r in data[group]['records']:
            fault=r.get('fault') if group=='web' else r['mutation']
            errors=r[dict(web='failed',systems='failures',engine='failures',server='defects')[group]]
            if group=='systems':
                if r['run']!=2 or bool(errors)!=bool(fault):raise ValueError('Invalid Rust result')
            elif (fault and fault not in errors) or (not fault and errors):
                raise ValueError((group,r))
            key=(r['name'],fault)
            if group=='web' and not fault:
                if r['name'] in ('Mineral','Orbit','Reef') and not r['reduced'] and r['draws']<1:raise ValueError('no draws')
                key=(*key,r['width'],r['reduced'])
            if key in observed:raise ValueError('Duplicated case')
            observed.add(key)
        if group=='web':
            expected={k for k in expected if k[1]}|{(u.name,None,w,m) for u in units for w in (390,1280) for m in (True,False)}
        if expected!=observed:raise ValueError((group,expected^observed))
    expected={f'workshop-{u.name}-{w}.png' for u in FRONT for w in (390,1280)}
    if set(data['images'])!=expected or any(fingerprint(REPORT/'v4_browser'/f)!=v for f,v in data['images'].items()):
        raise ValueError('Screen capture changed')

def certify(d):
    sources=inventory()
    dest=d/'web'
    dest.mkdir(exist_ok=True)
    visual=web(dest)
    database(d)
    systems(d)
    engine(d)
    data=dict(sources=sources,web=visual,images={p.name:fingerprint(p) for p in (REPORT/'v4_browser').glob('workshop-*.png')})
    for tag,key in [('server','db'),('systems','rust'),('engine','engine')]:data[tag]=json.loads((d/(key+'.json')).read_text())
    validate(data)
    (REPORT/'v4_workshop_checks.json').write_text(json.dumps(data,indent=2,sort_keys=True)+'\n')
if __name__=='__main__' and sys.argv[1]=='certify':certify(d)

