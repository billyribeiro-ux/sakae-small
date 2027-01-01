"""Independent follow-up on systems regressions. These outputs are excluded from scoring and training."""
from shared import *
from score5 import judge
import shutil
import subprocess
FOLDER=HERE/'followup'


def exhaustive(base):
    root=base/'wasm-runtime'
    root.mkdir(exist_ok=True)
    (root/'src').mkdir(exist_ok=True)
    for f in ['Cargo.toml','Cargo.lock']:shutil.copyfile(ROOT/'toolchains/v4/wasm32_canon'/f,root/f)
    shutil.copyfile(FOLDER/'trimpeak.rs',root/'src/lib.rs')
    cli=base/'bindgen/bin/wasm-bindgen'
    def output(*args):return subprocess.check_output(args,cwd=root,text=True).strip()
    require(output(cli,'--version')=='wasm-bindgen 0.2.132','CLI mismatch')
    target='wasm32-unknown-unknown'
    output('cargo','build','--target-dir',root/'target','--offline','--release','--locked','--lib','--target',target)
    raw=root/'target'/target/'release/sakae_wasm32_canon.wasm'
    output(cli,raw,'--target','nodejs','--out-dir',root/'export','--out-name','meter')
    cases=json.loads(output('node',FOLDER/'envelope.cjs',root/'export/meter.js'))
    require(cases['samples']==65536 and len(cases['sizes'])==12 and cases['outputs']>65536,'range check')
    save(base/'followup/envelope.json',dict(cases=cases,test=filehash(FOLDER/'envelope.cjs'),
        source=filehash(FOLDER/'trimpeak.rs'),binary=filehash(raw)))
    print(cases)


def verify(base):
    d=base/'followup'
    failed={t['id'] for t in panel('fresh')[:10] if not read(base/'fresh'/(t['id']+'.grade.json'))['grade']['passed']}
    require({p.stem for p in FOLDER.glob('*.rs')}==failed,'systems coverage')
    checks={}
    for k in sorted(failed):
        r=read(d/(k+'.json'))
        require(r['source']==filehash(FOLDER/(k+'.rs')) and r['grade']['passed'] is True and
                r['initial']==filehash(base/'fresh'/(k+'.grade.json')),k)
        checks[k]=r
    doc=read(d/'envelope.json')
    require(doc['cases']['samples']==65536 and doc['test']==filehash(FOLDER/'envelope.cjs') and
            doc['source']==checks['trimpeak']['source'] and len(doc['cases']['sizes'])==12,'JS verification')
    return dict(authored=True,in_score=False,in_training=False,checks=checks,javascript=doc)


def run(base):
    d=base/'followup'
    d.mkdir(exist_ok=True)
    for p in sorted(FOLDER.glob('*.rs')):
        k=p.stem
        original=base/'fresh'/(k+'.grade.json')
        require(not read(original)['grade']['passed'],'prevent substitution')
        if (d/(k+'.json')).exists() and read(d/(k+'.json'))['source']==filehash(p):continue
        t=next(t for t in panel('fresh') if t['id']==k)
        g=judge(t,'```rust\n'+p.read_text()+'```',read(HERE/'private.json')[k],d,True)
        print(k,g['passed'],g['reason'])
        if not g['passed']:raise ValueError(str(g)[:700])
        save(d/(k+'.json'),dict(source=filehash(p),grade=g,initial=filehash(original)))
    exhaustive(base)


if __name__=='__main__':
    base=Path(sys.argv[1]).resolve()
    if sys.argv[2]=='run':run(base)
    else:put(REPORT/'followup.json',verify(base))
