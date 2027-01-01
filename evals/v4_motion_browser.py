"""Build trusted libraries only. Send model source to Svelte and then a network-denied Chromium context."""
from pathlib import Path
import json, shutil, subprocess, tempfile, sys
from v4_score_pilot import historical, MOTION, ROOT, bench, sha
WEB=ROOT/'toolchains/v4/web'

def inputs(folder,stages):
    for stage in stages:
        if stage=='original':
            answers=[r for r in historical().values() if r['track']==MOTION]
        else:
            src=folder/('motion.jsonl' if stage=='long' else stage+'-'+MOTION+'.jsonl')
            answers=list(map(json.loads,src.read_text().splitlines()))
        if len(answers)!=25 or len({r['id'] for r in answers})!=25: raise ValueError(stage)
        for r in answers:
            source=bench.extract_code_block(r['text'],('svelte','html'))
            yield dict(stage=stage,id=r['id'],content=source,response=sha(r['text'].encode()))

def main(folder,stages):
    orbit=stages in (['orbit'],['orbit-replay'])
    graphics=stages==['canvas'] or orbit
    if graphics:
        items=[]
        for r in map(json.loads,(folder/'example-webgpu_shaders_wasm.jsonl').read_text().splitlines()):
            if r['subtrack']=='svelte5_webgl_canvas':
                items.append(dict(stage='canvas',id=r['id'],content=bench.extract_code_block(r['text'],('svelte','html')),response=sha(r['text'].encode())))
        if len(items)!=5:raise ValueError('Incomplete WebGL set')
        if orbit:
            code=(ROOT/'runtime/references/Orbit.svelte').read_text()
            items=[dict(stage='orbit',id='reference',content=code,response=sha(code.encode()))]
            if stages==['orbit-replay']:
                for r in map(json.loads,(folder/'orbit.jsonl').read_text().splitlines()):
                    items.append(dict(stage='orbit-replay',id=r['id'],content=bench.extract_code_block(r['text'],('svelte','html')),response=sha(r['text'].encode())))
                if len(items)!=6:raise ValueError('Missing reference replay')
    else:items=list(inputs(folder,stages))
    packages=['svelte','svelte/attachments','svelte/motion','svelte/transition','svelte/store',
        'svelte/internal/init-operations','svelte/internal/disclose-version','svelte/internal/flags/async',
        'svelte/internal/client','gsap','gsap/Flip','gsap/ScrollTrigger','lenis']
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        (tmp/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        shutil.copyfile(WEB/'package.json',tmp/'package.json')
        # No generated input is evaluated in the build or read by the module resolver.
        (tmp/'index.html').write_text('<script type="module" src="/libraries.js"></script>')
        code=[f"import * as m{i} from '{path}';" for i,path in enumerate(packages)]
        code+=['globalThis.registry={'+','.join(f'"{path}":m{i}' for i,path in enumerate(packages))+'};']
        (tmp/'libraries.js').write_text('\n'.join(code))
        subprocess.run([WEB/'node_modules/.bin/vp','build'],cwd=tmp,check=True,timeout=120)
        js,=(tmp/'dist/assets').glob('*.js')
        output=folder/('guard-browser.json' if stages==['guard'] else 'browser.json')
        if graphics:output=folder/(stages[0]+'-browser.json')
        subprocess.run(['node','pilot-browser.cjs',str(js),str(output)],cwd=WEB,
            input=json.dumps(dict(packages=packages,items=items,graphics=graphics)),text=True,timeout=480,check=True)

if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2:])
