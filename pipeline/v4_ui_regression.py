"""Run paired UI behaviors from the actual DPO payloads against headless Chromium."""
import json
import re
import shutil
import tempfile
from pathlib import Path

from v4_quality import ROOT, fingerprint, preference_repairs
from v4_showcase import WEB, DATA, run


def build(src, pairs):
    (src/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
    shutil.copyfile(WEB/'package.json',src/'package.json')
    (src/'vite.config.ts').write_text("""
import {defineConfig} from 'vite-plus'
import {svelte} from '@sveltejs/vite-plugin-svelte'
export default defineConfig({plugins:[svelte()],build:{modulePreload:false,rolldownOptions:{output:{codeSplitting:false}}}})
""")
    imports=[]
    keys=[]
    for row in pairs:
        for side in ['chosen','rejected']:
            code,=re.findall(r'^\x60\x60\x60svelte\n(.*?)\n\x60\x60\x60$',row[side],re.S|re.M)
            key=row['id'][7:] if side=='rejected' else row['id'][7:].rsplit('_',1)[0]
            if key in keys:
                continue
            keys.append(key)
            if key.startswith('Optic'):
                # Test-only hooks count render requests and pause initialisation at the
                # import boundary to deterministically exercise mid-import navigation.
                for text,replacement in [
                    ('const renderer = new T.WebGLRenderer','window.stats.attempts++; const renderer = new T.WebGLRenderer'),
                    ("import('gsap/ScrollTrigger')]);","import('gsap/ScrollTrigger')]); if (window.delay) await window.delay;"),
                    ('frame=requestAnimationFrame(draw)','frame=window.track(draw)')]:
                    if code.count(text)!=1:
                        raise ValueError(text)
                    code=code.replace(text,replacement)
            (src/f'{key}.svelte').write_text(code)
            imports.append(f"import {key} from './{key}.svelte'")
    (src/'index.html').write_text('<!doctype html><meta charset="utf-8"><style>body{margin:0}</style><div id="app"></div><script type="module" src="/app.js"></script>')
    (src/'app.js').write_text('\n'.join(imports)+'\nconst components={'+','.join(keys)+'}\n'+"""
import {mount,unmount} from 'svelte'
import {ScrollTrigger} from 'gsap/ScrollTrigger'
window.triggers=()=>ScrollTrigger.getAll().length
window.stats={attempts:0,frames:0,calls:0}
window.track=cb=>{window.stats.frames++;return requestAnimationFrame(cb)}
const [key,mode]=location.search.slice(1).split('&')
if(mode==='delay') window.delay=new Promise(resolve=>window.release=resolve)
const props=key.startsWith('Recovery')?{submit:(_,signal)=>new Promise((resolve,reject)=>{
  window.stats.calls++
  window.signal=signal
  window.fulfill=resolve
  window.rejectSave=reject
})}:{}
const app=mount(components[key],{target:document.getElementById('app'),props})
window.removeView=()=>unmount(app)
""")
    run([WEB/'node_modules/.bin/vp','build'],src)
    js,=(src/'dist/assets').glob('*.js')
    css,=(src/'dist/assets').glob('*.css')
    (src/'fixture.html').write_text('<!doctype html><meta charset="utf-8"><style>body{margin:0}\n'+css.read_text()+
        '</style><div id="app"></div><script type="module">'+js.read_text().replace('</script','<\\/script')+'</script>')


def main():
    pairs=[row for row in map(json.loads,(DATA/'dpo_v4_train.jsonl').read_text().splitlines()) if row['id'].startswith('dpo_ui_')]
    expected={row['id']:row for row in preference_repairs()}
    from v4_curate import reconstruct
    pairs=[reconstruct(row) for row in pairs]
    if len(pairs)!=len(expected) or any(any(row[k]!=v for k,v in expected[row['id']].items()) for row in pairs):
        raise ValueError('UI preference drift')
    with tempfile.TemporaryDirectory() as tmp:
        src=Path(tmp)
        build(src,pairs)
        result=json.loads(run(['node','mutations.cjs',src/'fixture.html',json.dumps([p['id'][7:] for p in pairs])],WEB))
    result['receipt']=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json')
    result['lock']=fingerprint(WEB/'pnpm-lock.yaml')
    result['passed']=len(result['results'])==len(expected) and all(
        item['chosen']['ok'] is True and item['rejected']['ok'] is False for item in result['results'])
    print(json.dumps(result,indent=2))
    if not result['passed']:
        raise ValueError('UI negative control escaped or correct behavior failed')
    (ROOT/'reports/v4_ui_regression.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    main()
