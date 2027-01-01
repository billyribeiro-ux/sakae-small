"""Production build of the trusted Svelte sources. No model output runs on the host."""
from base6 import *

import re
import shutil
import subprocess
import socket
import tempfile
import urllib.request
import time
def build(base,followup=False):
    tooling=ROOT/'toolchains/v4/web'
    programs=tooling/'node_modules/.bin'
    files=sorted((HERE/('followup' if followup else 'repairs')).glob('*.svelte'))
    old=read((HERE if followup else PREV)/'private.json')
    out=base/('extra-build' if followup else 'renders')
    out.mkdir(exist_ok=True)
    src=DATA/'sft_train.jsonl'
    config=next(r['messages'][-1]['content'] for r in map(json.loads,src.read_bytes().splitlines())
                if r.get('id','').startswith('v4_sk37_') and 'defineConfig' in r['messages'][-1]['content'])
    vite=re.search(r'```ts\s*\n(.*?)```',config,re.S)[1]
    with tempfile.TemporaryDirectory(prefix="sakae-v4-build-") as name:
        app=Path(name)
        (app/'node_modules').symlink_to(tooling/'node_modules',target_is_directory=True)
        for file in ['package.json','pnpm-lock.yaml','pnpm-workspace.yaml']:shutil.copyfile(tooling/file,app/file)
        (app/'.gitignore').write_text('node_modules/\nbuild/\n.svelte-kit/\n')
        (app/'vite.config.ts').write_text(vite)
        (app/'tsconfig.json').write_text(json.dumps({'extends':'$app/tsconfig','contentMappers':[{'package':'@sveltejs/ts-content-mapper'}],'compilerOptions':{'strict':True,'skipLibCheck':True}}))
        routes=app/'src/routes'
        routes.mkdir(parents=True)
        (app/'src/app.html').write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">%sveltekit.head%</head><body><div style="display:contents">%sveltekit.body%</div></body></html>')
        (routes/'+page.svelte').write_text('<h1>Local interaction checks</h1>')
        (routes/'+layout.svelte').write_text('''<script lang="ts">
 import { onMount, type Snippet } from 'svelte'
 let { children }:{ children: Snippet }=$props()
 onMount(()=>{document.documentElement.dataset.ready='yes'})
</script>
{@render children()}
''')
        manifest=[]
        for p in files:
            k=p.stem
            directory=routes/k
            directory.mkdir()
            shutil.copyfile(p,directory/'+page.svelte')
            button,output=(old[k]['button'],old[k]['output'])
            manifest.append(dict(id=k,sha256=sha(p.read_bytes()),button=button,output=output))
        commands=[]
        for prog,*args in [('svelte-kit','sync'),('svelte-check','--tsconfig','tsconfig.json','--fail-on-warnings'),('vp','lint','src','vite.config.ts'),('vp','build')]:
            step=subprocess.run([programs/prog,*args],cwd=app,capture_output=True,text=True,timeout=180)
            print(prog,args,step.returncode,flush=True)
            if step.returncode:
                print(step.stdout[-1600:],step.stderr[-1300:])
                raise RuntimeError(prog)
            if args[0]=='lint':print(step.stdout[-440:],flush=True)
            commands.append([prog,*args])
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=str(sock.getsockname()[1])
        origin='http://127.0.0.1:'+port
        proc=subprocess.Popen([programs/'vp','preview','--host','127.0.0.1','--port',port,'--strictPort'],cwd=app,stdout=subprocess.DEVNULL)
        try:
            for _ in range(80):
                try:
                    with urllib.request.urlopen(origin+'/',timeout=1) as res:
                        if res.status==200:break
                except OSError:time.sleep(.15)
            else:raise RuntimeError('preview unavailable')
            result=subprocess.run(['node',PREV.parent/'round4/preview.cjs'],input=json.dumps(dict(origin=origin,manifest=manifest,out=str(out.resolve()))),
                                  text=True,stdout=subprocess.PIPE,check=True,timeout=150)
            data=json.loads(result.stdout)
        finally:
            proc.terminate()
            try:proc.wait(timeout=8)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        require(len(data)==len(files)*5 and len(files)==7,'incomplete build')
        (out/'production.json').write_text(json.dumps(dict(steps=commands,config=sha(vite.encode()),files=manifest,runs=data),indent=2)+'\n')
        print(len(files),'routes',len(data),'interactions verified')


if __name__=='__main__':build(Path(sys.argv[1]))

