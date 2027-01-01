"""Run actual scroll stories and negative controls in a production bundle."""
import json,tempfile,shutil
from pathlib import Path
from v4_scroll import examples
from v4_showcase import DATA,ART,WEB,run
from v4_quality import verify_inputs,fingerprint,ROOT

def check():
    verify_inputs(DATA,DATA.parent/'rlvr_v3_prompts.jsonl')
    with tempfile.TemporaryDirectory() as td:
        app=Path(td)
        (app/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        shutil.copyfile(WEB/'package.json',app/'package.json')
        (app/'vite.config.ts').write_text("""
import {defineConfig} from 'vite-plus'
import {svelte} from '@sveltejs/vite-plugin-svelte'
export default defineConfig({plugins:[svelte()],build:{modulePreload:false,rolldownOptions:{output:{codeSplitting:false}}}})
""")
        (app/'tsconfig.json').write_text(json.dumps({'contentMappers':[{'package':'@sveltejs/ts-content-mapper'}],
             'compilerOptions':{'module':'esnext','target':'es2023','strict':True,'moduleResolution':'bundler',
                                'skipLibCheck':True,'verbatimModuleSyntax':True}}))
        page="""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Field notes · Sakae Mini</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0}nav{background:#121313;color:white;display:flex;flex-wrap:wrap;gap:8px;padding:18px}
nav button{font:500 15px system-ui;color:inherit;border:1px solid #666;background:none;min-height:44px;padding:0 16px;cursor:pointer}
nav button[aria-current=true]{background:#fff;color:#121313}</style></head><body><main></main><nav aria-label="Next study"></nav>"""
        (app/'index.html').write_text(page+'<script type="module" src="/app.js"></script></body></html>')
        rows={r['id']:r for file in ['sft_train','dpo_v4_train'] for r in map(json.loads,(DATA/(file+'.jsonl')).open()) if '_travel_' in r['id']}
        keys=[]
        imports=[]
        for row,pair,curve in examples():
            if rows.pop(row['id'])!=row or rows.pop(pair['id'])!=pair:
                raise ValueError('Example mismatch')
            for stage,src in [('S',row['messages'][-1]['content']),('C',pair['chosen']),('R',pair['rejected'])]:
                key=stage+row['id'][10:]
                keys.append(key)
                (app/(key+'.svelte')).write_text(src.split('</think>')[-1].strip().split('\n',1)[1].rsplit('\n',1)[0])
                imports.append(f"import {key} from './{key}.svelte'")
        assert not rows and len(keys)==96
        (app/'app.js').write_text('\n'.join(imports)+'\nconst items={'+','.join(keys)+'}\n'+"""
import {mount,unmount,flushSync} from 'svelte'
import { ScrollTrigger } from 'gsap/ScrollTrigger'
import { gsap } from 'gsap'
let handle
window.dispose=async()=>{
 if(handle)await unmount(handle)
 handle=null
 return [ScrollTrigger.getAll().length,document.documentElement.classList.contains('lenis'),gsap.ticker._listeners?.length]
}
window.render=async name=>{
 await window.dispose()
 window.scrollTo(0,0)
 handle=mount(items[name],{target:document.querySelector('main')})
 flushSync()
 const buttons=document.querySelectorAll('nav button')
 buttons.forEach((button,i)=>button.setAttribute('aria-current',String(i===+name[1])))
}
;['Tidal','Parallax','Prism','Traverse','Press','Phase','Signal','Shed'].forEach((label,i)=>{
 const button=document.createElement('button')
 button.textContent=label
 button.onclick=()=>window.render('C'+i+'_'+(i%4))
 document.querySelector('nav').append(button)
})
window.render('C2_2')
""")
        run([WEB/'node_modules/.bin/tsc','--noEmit','--runExternalCode'],app)
        run([WEB/'node_modules/.bin/vp','build'],app)
        script,=(app/'dist/assets').glob('*.js')
        css,=(app/'dist/assets').glob('*.css')
        output=ART/'field-notes.html'
        inline=script.read_text().replace('</script','<\\/script')
        output.write_text(page.replace('</head>','<style>'+css.read_text()+'</style></head>')+'<script type="module">'+inline+'</script></body></html>')
    result=json.loads(run(['node','scroll.cjs',str(output)],WEB))
    result.update(html=fingerprint(output),receipt=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json'),web_lock=fingerprint(WEB/'pnpm-lock.yaml'))
    print(result)
    (ROOT/'reports/v4_scroll.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':check()
