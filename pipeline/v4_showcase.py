"""Build a portable offline demo from the same Svelte targets used by V4."""
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from v4_quality import ROOT, fingerprint

WEB=ROOT/'toolchains/v4/web'
ART=ROOT/'reports/v4_browser'
DATA=ROOT/'data/sakae_mini_v4_apex'


def run(command,cwd):
    p=subprocess.run(command,cwd=cwd,text=True,capture_output=True,timeout=180)
    if p.returncode:
        raise RuntimeError(p.stdout[-1800:]+p.stderr[-1400:])
    return p.stdout


def build():
    with tempfile.TemporaryDirectory() as tmp:
        src=Path(tmp)
        (src/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        shutil.copyfile(WEB/'package.json',src/'package.json')
        for name in ['Pulse','Optic','Dispatch']:
            shutil.copyfile(ROOT/f'pipeline/v4_examples/{name}.svelte',src/f'{name}.svelte')
        (src/'vite.config.ts').write_text("""
import {defineConfig} from 'vite-plus'
import {svelte} from '@sveltejs/vite-plugin-svelte'
export default defineConfig({plugins:[svelte()],build:{modulePreload:false,rolldownOptions:{output:{codeSplitting:false}}}})
""")
        (src/'tsconfig.json').write_text(json.dumps({'contentMappers':[{'package':'@sveltejs/ts-content-mapper'}],
             'compilerOptions':{'module':'esnext','target':'es2022','strict':True,'moduleResolution':'bundler',
                                'skipLibCheck':True,'verbatimModuleSyntax':True}}))
        (src/'index.html').write_text("""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Forma · Ferrovia · Relay</title><style>body{margin:0;background:#e3e2dc}h1{position:absolute;width:1px;height:1px;clip-path:inset(50%);overflow:hidden}</style></head>
<body><main><h1>Forma, Ferrovia and Relay</h1><div id="optic"></div><div id="rail"></div><div id="pulse"></div></main>
<script type="module" src="/app.ts"></script></body></html>""")
        (src/'app.ts').write_text("""
import {mount,unmount} from 'svelte'
import Optic from './Optic.svelte'
import Dispatch from './Dispatch.svelte'
import Pulse from './Pulse.svelte'
const camera=mount(Optic,{target:document.getElementById('optic')!})
mount(Dispatch,{target:document.getElementById('rail')!})
mount(Pulse,{target:document.getElementById('pulse')!})
window.addEventListener('dispose-view',()=>{void unmount(camera)},{once:true})
""")
        run([WEB/'node_modules/.bin/tsc','--noEmit','--runExternalCode'],src)
        run([WEB/'node_modules/.bin/svelte-check','--tsconfig','./tsconfig.json'],src)
        run([WEB/'node_modules/.bin/vp','build'],src)
        js,=(src/'dist/assets').glob('*.js')
        css,=(src/'dist/assets').glob('*.css')
        doc=(src/'dist/index.html').read_text()
        doc=re.sub('<script[^>]+></script>','',doc)
        doc=re.sub('<link[^>]+stylesheet[^>]+>',lambda m:'<style>'+css.read_text()+'</style>',doc)
        doc=doc.replace('</body>','<script type="module">'+js.read_text().replace('</script','<\\/script')+'</script></body>')
        (ART/'index.html').write_text(doc)


if __name__=='__main__':
    ART.mkdir(exist_ok=True,parents=True)
    build()
    result=json.loads(run(['node','showcase.cjs',str(ART)],WEB))
    result['files']={p.name:fingerprint(p) for p in (ROOT/'pipeline/v4_examples').glob('*.svelte')}
    result['html']=fingerprint(ART/'index.html')
    (ROOT/'reports/v4_motion.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
