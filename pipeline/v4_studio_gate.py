"""Compile the exact interactive corpus, replay input traces and capture visual references."""
from pathlib import Path
import json,shutil,subprocess,tempfile,sys
import v4_studio as studio
from v4_quality import ROOT, fingerprint, image_manifest
from v4_showcase import WEB

ART=ROOT/'reports/v4_references'
def main():
    ART.mkdir(parents=True,exist_ok=True)
    rows=[r for r in studio.studies() if (r['curve'],r['scene'])!=(14,16)]
    with tempfile.TemporaryDirectory() as temp:
        src=Path(temp)
        (src/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        shutil.copyfile(WEB/'package.json',src/'package.json')
        (src/'vite.config.ts').write_text("""
import {defineConfig} from 'vite-plus'
import {svelte} from '@sveltejs/vite-plugin-svelte'
export default defineConfig({plugins:[svelte()],build:{modulePreload:false,minify:false,rolldownOptions:{output:{codeSplitting:false}}}})
""")
        (src/'tsconfig.json').write_text(json.dumps({'contentMappers':[{'package':'@sveltejs/ts-content-mapper'}],
             'compilerOptions':{'module':'esnext','target':'es2023','strict':True,'moduleResolution':'bundler',
                                'skipLibCheck':True,'verbatimModuleSyntax':True}}))
        (src/'index.html').write_text('<!doctype html><html lang="en"><title>Print check</title><style>body{margin:0}main{max-width:900px;margin:auto}</style><main></main><script type="module" src="/app.js"></script></html>')
        imports=[]
        keys=[]
        specs=[]
        for row in rows:
            for side in (['good','bad'] if row['curve']<15 or row['curve']>=22 else ['good']):
                key='C'+row['key']+side
                keys.append(key)
                (src/(key+'.svelte')).write_text(row[side])
                imports.append("import "+key+" from './"+key+".svelte'")
                # All curves are vetted expressions from MAPS. Never evaluate model output.
                specs.append("{key:'"+key+"',kind:"+str(row['kind'])+",map:x=>("+row['mapping']+"),fault:"+
                      str(row['fault'] if side=='bad' else -1)+",capture:"+str(15<=row['curve']<20).lower()+"}")
        (src/'app.js').write_text('\n'.join(imports)+'\nconst components={'+','.join(keys)+'}\nwindow.specs=['+','.join(specs)+']\n'+"""
import {mount,unmount,flushSync,tick} from 'svelte'
let handle
window.show=async name=>{
  if(handle)await unmount(handle)
  handle=mount(components[name],{target:document.querySelector('main')})
  flushSync()
}
window.flush=async()=>{await tick();flushSync()}
""")
        for command in [['tsc','--noEmit','--runExternalCode'],['vp','build']]:
            res=subprocess.run([WEB/'node_modules/.bin'/command[0],*command[1:]],cwd=src,capture_output=True,text=True,timeout=300)
            if res.returncode:raise RuntimeError(res.stdout[:1700]+res.stderr[:900])
            print(command[0],'passed',flush=True)
        js,=(src/'dist/assets').glob('*.js')
        css,=(src/'dist/assets').glob('*.css')
        (src/'view.html').write_text('<!doctype html><html lang="en"><title>Print check</title><style>body{margin:0}main{max-width:900px;margin:auto}\n'+css.read_text()+
              '</style><main></main><script type="module">'+js.read_text().replace('</script','<\\/script')+'</script>')
        res=subprocess.run(['node','studio.cjs',src/'view.html',ART],cwd=WEB,capture_output=True,text=True,timeout=400)
        if res.returncode:raise RuntimeError(res.stderr[:1600]+res.stdout[:900])
        result=json.loads(res.stdout)
        if result['correct']!=599 or result['detected']!=459 or result['captures']!=100:
            raise RuntimeError(result)
        result.update(references=image_manifest(ART),web_lock=fingerprint(WEB/'pnpm-lock.yaml'),
                      source=fingerprint(ROOT/'pipeline/v4_studio.py'),driver=fingerprint(WEB/'studio.cjs'),passed=True)
        if len(result['references'])!=100 or len(set(result['references'].values()))<80:
            raise ValueError('Missing or repetitive renders')
        (ROOT/'reports/v4_studio.json').write_text(json.dumps(result,indent=2)+'\n')
        print({k:v for k,v in result.items() if k not in ('references','results')})
if __name__=='__main__':main()
