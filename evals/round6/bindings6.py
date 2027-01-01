"""Use a locked crate and the matching wasm-bindgen CLI to exercise typed arrays from Node."""
from base6 import *
import subprocess
import shutil
import re


def sources():
    return {'trimpeak':(HERE/'repairs/trimpeak.rs').read_text()}


def proof(doc):
    require(doc['cases']==dict(envelope=1104) and
            doc['tool']=='wasm-bindgen 0.2.132' and doc['sources']=={k:sha(v.encode()) for k,v in sources().items()}
            and doc['test']==filehash(HERE/'bindings6.cjs') and doc['lock']==filehash(ROOT/'toolchains/v4/wasm32_canon/Cargo.lock'),
            'WASM runtime coverage')


def compile_case(base,src,folder,script):
    root=base/folder
    (root/'src').mkdir(exist_ok=True,parents=True)
    for f in ['Cargo.toml','Cargo.lock']:shutil.copyfile(ROOT/'toolchains/v4/wasm32_canon'/f,root/f)
    (root/'src/lib.rs').write_text('\n'.join(f'pub mod {k} {{\n{v}\n}}' for k,v in src.items()))
    cli=base/'bindgen/bin/wasm-bindgen'
    def output(*args):return subprocess.check_output(args,cwd=root,text=True).strip()
    tool=output(cli,'--version')
    require(tool=='wasm-bindgen 0.2.132','CLI mismatch')
    target='wasm32-unknown-unknown'
    output('cargo','build','--target-dir',root/'target','--offline','--release','--locked','--lib','--target',target)
    raw=root/'target'/target/'release/sakae_wasm32_canon.wasm'
    output(cli,raw,'--target','nodejs','--out-dir',root/'js','--out-name','check')
    cases=json.loads(output('node',HERE/script,root/'js/check.js'))
    doc=dict(sources={k:sha(v.encode()) for k,v in src.items()},cases=cases,tool=tool,rust=output('rustc','--version'),
             node=output('node','--version'),test=filehash(HERE/script),lock=filehash(root/'Cargo.lock'),
             raw=filehash(raw),js={p.name:filehash(p) for p in sorted((root/'js').glob('*'))})
    return doc


def crossings():
    return {'polarity':(HERE/'followup/polarity.rs').read_text()}


def check_crossings(doc):
    require(doc['cases']==dict(zero_crossings=9841) and doc['tool']=='wasm-bindgen 0.2.132'
            and doc['sources']=={k:sha(v.encode()) for k,v in crossings().items()}
            and doc['test']==filehash(HERE/'crossings6.cjs')
            and doc['lock']==filehash(ROOT/'toolchains/v4/wasm32_canon/Cargo.lock'),'waveform export coverage')


def run(base):
    if len(sys.argv)>2 and sys.argv[2]=='crossings':
        doc=compile_case(base,crossings(),'waveform','crossings6.cjs')
        check_crossings(doc)
        put(REPORT/'crossings.json',doc)
        print('PASS',doc['cases'])
        return
    doc=compile_case(base,sources(),'wasm-runtime','bindings6.cjs')
    proof(doc)
    print('PASS',cases)
    put(REPORT/'wasm.json',doc)


if __name__=='__main__':run(Path(sys.argv[1]).resolve())
