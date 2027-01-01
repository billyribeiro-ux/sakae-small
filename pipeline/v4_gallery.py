"""Assemble a local, no-network inspector from the exact SFT answers."""
import hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
from v4_showcase import ART, WEB, DATA, run
from v4_quality import ROOT,fingerprint,verify_inputs
from v4_integrations import FIELDS, WARPS
from v4_studio import MAPS,PRINTS,SOLIDS

def build():
    verify_inputs(DATA,DATA.parent/'rlvr_v3_prompts.jsonl')
    rows={r['id']:r for r in map(json.loads,(DATA/'sft_train.jsonl').open()) if r['id'].startswith(('v4_print_','v4_shader_'))}
    source={k:v['messages'][-1]['content'].split('\n',1)[-1].rsplit('\n',1)[0] for k,v in rows.items()}
    assert len(source)==420
    with tempfile.TemporaryDirectory() as tmp:
        app=Path(tmp)
        (app/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        shutil.copyfile(WEB/'package.json',app/'package.json')
        (app/'vite.config.ts').write_text("""
import {defineConfig} from 'vite-plus'
import {svelte} from '@sveltejs/vite-plugin-svelte'
export default defineConfig({plugins:[svelte()],build:{modulePreload:false,rolldownOptions:{output:{codeSplitting:false}}}})
""")
        labels=dict(prints=[p[0] for p in PRINTS+SOLIDS],curves=[m[0] for m in MAPS[15:]],
                    fields=[s[0] for s in FIELDS],warps=[s[0] for s in WARPS[:10]])
        keys=[]
        for k,code in source.items():
            if k.startswith('v4_print_'):
                (app/(k+'.svelte')).write_text(code)
                keys.append(k)
        doc=(WEB/'studies.html').read_text()
        page,js=doc.split('<script type="module">')
        (app/'index.html').write_text(page+'<script type="module" src="/app.js"></script></body></html>')
        imports='\n'.join("import "+k+" from './"+k+".svelte'" for k in keys)
        (app/'app.js').write_text(imports+'\nconst programs={'+','.join(keys)+'}\nconst source='+
            json.dumps(source,ensure_ascii=False)+'\nconst labels='+json.dumps(labels)+'\n'+js.split('</script>')[0])
        run([WEB/'node_modules/.bin/vp','build'],app)
        script,=(app/'dist/assets').glob('*.js')
        css,=(app/'dist/assets').glob('*.css')
        output=ART/'studies.html'
        inline=script.read_text().replace('</script','<\\/script')
        output.write_text(page.replace('</head>','<style>'+css.read_text()+'</style></head>')+'<script type="module">'+inline+'</script></body></html>')
    result=json.loads(run(['node','gallery.cjs',str(output)],WEB))
    if result.pop('sources')!={k:hashlib.sha256(v.encode()).hexdigest() for k,v in source.items()}:
        raise ValueError('Source differs from corpus')
    result.update(html=fingerprint(output),receipt=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json'),targets=len(source))
    print(result)
    (ROOT/'reports/v4_gallery.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':build()
