"""Use a locked crate and the matching wasm-bindgen CLI to exercise typed arrays from Node."""
from shared import *
import subprocess
import shutil
import re


def sources():
    src={k:(HERE/'repairs'/(k+'.rs')).read_text() for k in ['deltas','mono']}
    for r in rows(DATA/'sft_train.jsonl')[-31:]:
        if r['topic'] in ('xy','quantize','bounds_rgba'):
            src[r['topic']]=re.fullmatch(r'```rust\n(.+?)\n```',r['messages'][-1]['content'],re.S)[1]
    require(len(src)==5,'missing WASM example')
    return src


def proof(doc):
    require(doc['cases']==dict(mono=257,deltas=257,extent=257,pcm8=257,ink_box=258) and
            doc['tool']=='wasm-bindgen 0.2.132' and doc['sources']=={k:sha(v.encode()) for k,v in sources().items()}
            and doc['test']==filehash(HERE/'bindings5.cjs') and doc['lock']==filehash(ROOT/'toolchains/v4/wasm32_canon/Cargo.lock'),
            'WASM runtime coverage')


def run(base):
    root=base/'wasm-runtime'
    (root/'src').mkdir(exist_ok=True,parents=True)
    for f in ['Cargo.toml','Cargo.lock']:shutil.copyfile(ROOT/'toolchains/v4/wasm32_canon'/f,root/f)
    src=sources()
    (root/'src/lib.rs').write_text('\n'.join(f'pub mod {k} {{\n{v}\n}}' for k,v in src.items()))
    cli=base/'bindgen/bin/wasm-bindgen'
    def output(*args):return subprocess.check_output(args,cwd=root,text=True).strip()
    tool=output(cli,'--version')
    require(tool=='wasm-bindgen 0.2.132','CLI mismatch')
    target='wasm32-unknown-unknown'
    output('cargo','build','--target-dir',root/'target','--offline','--release','--locked','--lib','--target',target)
    raw=root/'target'/target/'release/sakae_wasm32_canon.wasm'
    output(cli,raw,'--target','nodejs','--out-dir',root/'js','--out-name','check')
    cases=json.loads(output('node',HERE/'bindings5.cjs',root/'js/check.js'))
    doc=dict(sources={k:sha(v.encode()) for k,v in src.items()},cases=cases,tool=tool,rust=output('rustc','--version'),
             node=output('node','--version'),test=filehash(HERE/'bindings5.cjs'),lock=filehash(root/'Cargo.lock'),
             raw=filehash(raw),js={p.name:filehash(p) for p in sorted((root/'js').glob('*'))})
    proof(doc)
    print('PASS',cases)
    put(REPORT/'wasm.json',doc)


if __name__=='__main__':run(Path(sys.argv[1]).resolve())
