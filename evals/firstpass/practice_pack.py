"""Stage authored UI training candidates only after browser and type checks."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
from infer import HERE,ROOT,sha
from lessons import nearest,DEST
from report import verify_frames,require
from seal import validate
from visual import delta, WEB

BRIEFS={
 'Volute': 'Design the fourth entry of a ceramics archive in Svelte 5 and TypeScript. Make a three-dimensional glazed vessel with an editable turntable and three finishes. Use Three.js. Keep the reading experience usable without WebGL and when motion preferences change. Return one component with no remote assets.',
 'NightRun': 'Design a responsive Svelte 5 event page for a 6 km evening run. Use TypeScript and original graphic artwork. As the reader scrolls, show the distance covered between three meeting points. Make it easy to jump to any meeting point with a keyboard. Include times and a motion-free version. Use no external files.'
}


def check_types():
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        (folder/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        for name in BRIEFS:
            path=HERE/'practice'/(name+'.svelte')
            (folder/path.name).write_bytes(path.read_bytes())
        config=dict(contentMappers=[{'package':'@sveltejs/ts-content-mapper'}],
                    compilerOptions=dict(strict=True,skipLibCheck=True,target='ES2022',module='ESNext',
                                         moduleResolution='bundler',allowJs=True,verbatimModuleSyntax=True),
                    include=['*.svelte'])
        (folder/'tsconfig.json').write_text(json.dumps(config))
        proc=subprocess.run(['node_modules/.bin/svelte-check','--tsconfig','./tsconfig.json','--fail-on-warnings'],
                            cwd=folder,text=True,capture_output=True,timeout=90)
        print((proc.stdout+proc.stderr)[-850:],flush=True)
        proc.check_returncode()
        require('0 errors and 0 warnings' in proc.stdout,'expected svelte-check summary')


def stage(folder,model):
    from sft import encode_row
    from transformers import AutoProcessor
    validate()
    check_types()
    proc=AutoProcessor.from_pretrained(str(model),local_files_only=True)
    tok=proc.tokenizer
    prefix=tok.encode('<|im_start|>assistant\n',add_special_tokens=False)
    eos=tok.convert_tokens_to_ids('<|im_end|>')
    checks=json.loads((folder/'checks.json').read_bytes())
    rows=[]
    for name,brief in BRIEFS.items():
        code=(HERE/'practice'/(name+'.svelte')).read_text()
        rec=checks[name]
        require(rec['source']==sha(code.encode()) and len(rec['tests'])==(4 if name=='Volute' else 9)
                and rec['bundled'] and rec['compiled'] and not rec['warnings'],'incorrect UI checks')
        for run in rec['tests']:
            f=run['frames']
            require(not run['errors'] and verify_frames(f,folder)>=2,'missing evidence')
            if name=='Volute':
                run['change']=delta(folder,f['initial'],f['glaze'])
                if not run['noGPU']:
                    run['turn']=delta(folder,f['glaze'],f['view'])
                    require(run['turn']>.005,'rotation not visible')
            else:
                run['change']=delta(folder,f['initial'],f['end'])
            require(run['change']>.008,'insufficient pixel change')
        assistant='```svelte\n'+code.strip()+'\n```'
        row=dict(id='practice_'+name.lower(),mode='instruct',pillar='mesh_svelte' if name=='Volute' else 'graphic_svelte',topic='product_visualization' if name=='Volute' else 'scroll_graphic',
            messages=[dict(role='user',content=brief),dict(role='assistant',content=assistant)])
        encoded=encode_row(row,proc,prefix,eos,24576,None)
        target=[k for k in encoded['labels'][0].tolist() if k!=-100]
        require(target[-1]==eos and assistant in tok.decode(target),'incomplete target')
        rec['supervised_tokens']=len(target)
        rows.append(row)
    rust=list(map(json.loads,(DEST/'practice.jsonl').read_bytes().splitlines()))
    similarities=nearest(rows+rust)
    payload=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows).encode()
    summary=dict(sha256=sha(payload),checks=checks,integrated=False,model_updated=False,eligible_for_training=False,
                 max_jaccard=similarities,builder=sha(Path(__file__).read_bytes()))
    (DEST/'visual.jsonl').write_bytes(payload)
    (DEST/'visual-verification.json').write_text(json.dumps(summary,indent=2)+'\n')
    print('verified visual practice items',len(rows),similarities)


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('folder',type=Path)
    ap.add_argument('model',type=Path)
    args=ap.parse_args()
    stage(args.folder,args.model)
