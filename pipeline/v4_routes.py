"""Train from complete route pairs. Build and replay the very same source."""
from pathlib import Path
import json,subprocess,shutil,tempfile,time,urllib.request
from v4_diversity import supervised,fence
from v4_quality import ROOT,verify_inputs,fingerprint
from v4_showcase import DATA,WEB,ART,run
from v4_e2e_browser_build_gate import free_port
APPS=ROOT/'pipeline/v4_apps'
BRIEFS={
 'current':'Design a two-route SvelteKit print archive called Current. Give Tide tables a cream editorial spread with large serif lettering, an original cobalt and coral tidal print and a sticky scroll sequence that reverses, respects reduced motion and releases listeners. Link to /edition for the registration detail and print specs. Allow saving and removing a print locally across reloads. Report storage failures.',
 'beacon':'Build Beacon, a compact dark production monitor in SvelteKit with a 48-minute p95 trace. Use mint and amber, show the 400 ms threshold, a keyboard timeline and the 889 ms peak at 09:31. Link the queue incident to /incident with a chronology and editable session handoff. Disable blank and unchanged submissions. Preserve saved text on refresh, support discarding edits and allow retry after failed storage.'
}
CONFIG="""import adapter from '@sveltejs/adapter-node';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite-plus';
export default defineConfig({plugins:[sveltekit({adapter:adapter(),compilerOptions:{runes:true}})]});
"""
def examples():
    for name,brief in BRIEFS.items():
        files=sorted((APPS/name).rglob('*.svelte'))
        assert len(files)==2
        src='\n\n'.join('src/routes/'+str(p.relative_to(APPS/name))+'\n'+fence('svelte',p.read_text().strip()) for p in files)
        yield supervised('v4_routes_'+name,brief+' Support 320px through desktop with visible keyboard focus. Supply both complete +page.svelte files with their paths. Use Svelte 5 runes and TypeScript.',src,'sveltekit_routes')

def build(name):
    with tempfile.TemporaryDirectory() as td:
        work=Path(td)
        for f in ('package.json','pnpm-lock.yaml','pnpm-workspace.yaml'):shutil.copyfile(WEB/f,work/f)
        (work/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        (work/'vite.config.ts').write_text(CONFIG)
        (work/'tsconfig.json').write_text(json.dumps(dict(extends='$app/tsconfig',
           contentMappers=[dict(package='@sveltejs/ts-content-mapper')],compilerOptions=dict(strict=True,skipLibCheck=True))))
        shutil.copytree(APPS/name,work/'src/routes')
        (work/'src/app.html').write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">%sveltekit.head%</head><body><div style="display:contents">%sveltekit.body%</div></body></html>')
        bin=WEB/'node_modules/.bin'
        for cmd in [['svelte-kit','sync'],['tsc','--noEmit','--runExternalCode'],['svelte-check','--tsconfig','./tsconfig.json','--fail-on-warnings'],['vp','build']]:
            run([bin/cmd[0],*cmd[1:]],work)
        port=free_port()
        with subprocess.Popen([bin/'vp','preview','--host','127.0.0.1','--port',str(port),'--strictPort'],cwd=work,stdout=subprocess.DEVNULL) as server:
            try:
                url=f'http://127.0.0.1:{port}/'
                for _ in range(65):
                    try:
                        with urllib.request.urlopen(url,timeout=2) as res:
                            if res.status==200:break
                    except OSError:time.sleep(.2)
                else:raise RuntimeError(name)
                return json.loads(run(['node','routes.cjs',name,url,ART],WEB))
            finally:server.terminate()

def main():
    verify_inputs(DATA,DATA.parent/'rlvr_v3_prompts.jsonl')
    actual={r['id']:r for r in map(json.loads,(DATA/'sft_train.jsonl').read_text().splitlines()) if r['id'].startswith('v4_routes_')}
    if actual!={r['id']:r for r in examples()}:raise ValueError('Source drift in multi-route examples')
    results={name:build(name) for name in BRIEFS}
    shots={p.name:fingerprint(p) for name in BRIEFS for p in ART.glob(name+'-*.png')}
    if len(shots)!=12 or any(len(v)!=9 for v in results.values()):raise ValueError(results)
    report=dict(receipt=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json'),apps=results,shots=shots,
                lock=fingerprint(WEB/'pnpm-lock.yaml'),driver=fingerprint(WEB/'routes.cjs'),passed=True)
    (ROOT/'reports/v4_routes.json').write_text(json.dumps(report,indent=2)+'\n')
    print(results)
if __name__=='__main__':main()
