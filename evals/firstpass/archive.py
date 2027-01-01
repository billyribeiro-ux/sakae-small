"""Store local evidence using an allowlist, then independently verify its manifest."""
from pathlib import Path
import argparse
import hashlib
import json
import zipfile
from infer import HERE, ROOT,sha
from report import PUBLIC,file_sha,require,recount
from lessons import DEST
from seal import validate

OUT=ROOT/'exports/v4-firstpass-local-evidence.zip'
LOGS='active-tests suites regression patches model-log ctrl-rust ctrl-web ctrl-svelte frozen-log grade-frozen fresh-log grade-fresh extended fresh-extra1 fresh-extracted diagnosea extras-frozen1 lessons-final scheck6 pract3 reviewui2 ship1 offline-probe1 offline-probe2 offline-probe3 forward1 html-open importer1 ui-full extras-openA image overlap checks checks-final gallery gallery-test workspace-summary'.split()


def contents(folder):
    sources={}
    def include(file,name):
        require(file.is_file() and not file.is_symlink(),'invalid file '+name)
        require(name not in sources,'duplicate archive name')
        sources[name]=file
    for name in LOGS:
        include(folder/name,'logs/'+name+'.txt')
    for sub in ['runs','practice','controls']:
        for file in sorted((folder/sub).rglob('*')):
            if file.is_file() and file.suffix in {'.json','.jsonl','.png'}:
                include(file,file.relative_to(folder).as_posix())
    for parent in [HERE,DEST,PUBLIC/'repairs',PUBLIC/'importer']:
        for file in sorted(parent.rglob('*')):
            if file.is_file() and file.suffix in {'.py','.cjs','.json','.jsonl','.diff','.md','.rs','.svelte'}:
                include(file,'sources/'+file.relative_to(ROOT).as_posix())
    for name in ('scores.json','evaluated-files.json','RESULTS.md'):
        include(PUBLIC/name,'reports/'+name)
    for name in ('reports/v4_gpu_cache.json','toolchains/v4/macos-py313.lock','toolchains/v4/web/package.json',
                 'toolchains/v4/rust_2024_canon/Cargo.toml','toolchains/v4/wasm32_canon/Cargo.toml',
                 'evals/sakae_stack_100_grader.py','evals/sakae_bench_200_grader.py',
                 'evals/benchmarks/SAKAE_BENCH_200_LOCK.json','evals/benchmarks/SAKAE_STACK_100_V4_LOCK.json',
                 'evals/benchmarks/sakae_bench_200_v1.jsonl','evals/benchmarks/sakae_stack_100_v4.jsonl',
                 'evals/benchmarks/v4_visual_holdouts.jsonl','evals/benchmarks/v4_transfer_holdouts.jsonl',
                 'evals/run_20k_qwen_stress_replay.py'):
        include(ROOT/name,'sources/'+name)
    return sources


def check(path):
    with zipfile.ZipFile(path) as f:
        require(f.testzip() is None,'CRC check failed')
        names=f.namelist()
        manifest=json.loads(f.read('index.json'))
        require(len(set(names))==len(names) and set(names)==set(manifest)|{'index.json'},'archive membership')
        for name,expected in manifest.items():
            require(not name.startswith('/') and '..' not in name.split('/'),'unsafe path')
            require(sha(f.read(name))==expected,'archive changed '+name)
        require(manifest['reports/scores.json']==file_sha(PUBLIC/'scores.json'),'score mismatch')
        require(manifest['sources/evals/firstpass/lock.json']==file_sha(HERE/'lock.json'),'lock mismatch')
    return dict(name=path.name,sha256=file_sha(path),files=len(names),bytes=path.stat().st_size)


def build(folder):
    validate()
    recorded=json.loads((PUBLIC/'scores.json').read_bytes())
    require((recount(folder,None)|{'prompt_hashes_recomputed':True})==recorded,'recount mismatch')
    items=contents(folder)
    path=OUT.with_suffix('.tmp')
    require(not path.exists(),'unexpected staging file')
    with zipfile.ZipFile(path,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        by_name={}
        for name,file in sorted(items.items()):
            by_name[name]=file_sha(file)
            z.write(file,name)
        z.writestr('index.json',json.dumps(by_name,indent=2,sort_keys=True)+'\n')
    check(path)
    path.replace(OUT)
    result=check(OUT)
    result.update(gallery=file_sha(PUBLIC/'renders.html'),scores=file_sha(PUBLIC/'scores.json'))
    (PUBLIC/'evidence.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('base',type=Path,nargs='?')
    args=ap.parse_args()
    if args.base:
        print(build(args.base))
    else:
        report=json.loads((PUBLIC/'evidence.json').read_bytes())
        actual=check(OUT)
        require(all(report[k]==v for k,v in actual.items()),'hash mismatch')
        require(report['gallery']==file_sha(PUBLIC/'renders.html'),'gallery changed')
        print('valid',actual)
