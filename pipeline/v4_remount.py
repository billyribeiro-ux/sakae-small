"""Repeatedly mount the actual graphics components and account for their GL calls."""
import tempfile, json, shutil, sys
from pathlib import Path
from v4_workshop_gate import WEB, REPORT, FRONT, run, fingerprint, inventory
from v4_quality import ROOT

OUT=REPORT/'v4_remount.json'
DRIVER=WEB/'remount.cjs'
CASES=[u for u in FRONT if u.name in ('Orbit','Reef','Mineral')]

def inputs():
    return dict(workshop=fingerprint(REPORT/'v4_workshop_checks.json'),suite=fingerprint(Path(__file__)),
                driver=fingerprint(DRIVER),sources=inventory())

def generate():
    locked=inputs()
    with tempfile.TemporaryDirectory() as t:
        d=Path(t)
        (d/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        shutil.copyfile(WEB/'package.json',d/'package.json')
        (d/'vite.config.ts').write_text("import {defineConfig} from 'vite-plus';import {svelte} from '@sveltejs/vite-plugin-svelte';export default defineConfig({plugins:[svelte({compilerOptions:{runes:true}})]})")
        (d/'index.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><title>Stage</title><style>body{margin:0}*{box-sizing:border-box}</style><main></main><script type="module" src="/entry.ts"></script></html>')
        imports=[]
        for unit in CASES:
            (d/(unit.name+'.svelte')).write_text(unit.source+'\n')
            imports.append(f"import {unit.name} from './{unit.name}.svelte'")
        (d/'entry.ts').write_text('\n'.join(imports)+"""
import {mount,unmount} from 'svelte'
const views={Orbit,Mineral,Reef}
let instance
window.startCase=name=>{ instance=mount(views[name],{target:document.querySelector('main')}) }
window.endCase=async()=>{await unmount(instance);instance=null}
""")
        run(d,WEB/'node_modules/.bin/vp','build')
        evidence=json.loads(run(d,'node',DRIVER))
    result=dict(inputs=locked,**evidence)
    validate(result)
    OUT.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    print('Repeated mount tests passed',len(result['records']))

def validate(result):
    if result['inputs']!=inputs():raise ValueError('Stale GL checks')
    records=result['records']
    expected={(u.name,i,'normal') for u in CASES for i in range(5)}
    expected.update({('Orbit',0,'shader'),('Orbit',0,'unavailable'),('Reef',0,'unavailable')})
    if len(records)!=len(expected) or {(r['name'],r['iteration'],r['mode']) for r in records}!=expected:
        raise ValueError('Missing mount')
    for r in records:
        if r['errors'] or r['late'] or r['children'] or ((r['mode']=='normal')!=(r['draws']>0)):
            raise ValueError(r)
        if r['mode']!='normal' and not r['fallback']:raise ValueError('Missing still view')
        if r['mode']=='normal' and (r['created']['Program']<1 or r['created']['Shader']<1):
            raise ValueError('Missing GL instrumentation')
        if r['mode']=='shader' and (r['created']['Shader']<1 or r['created']['Program']<1):raise ValueError('Shader fault never exercised')
        if any(r['outstanding'].values()):raise ValueError(r)
        if r['name']=='Reef' and r['mode']=='normal' and r['contextReleased']!=1:
            raise ValueError('Exclusive context remained live')

if __name__=='__main__':
    if sys.argv[1:]==['--check']:validate(json.loads(OUT.read_text()))
    else:generate()

