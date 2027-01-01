"""Reconstruct scores from saved outputs, tests and frames offline. Never execute model code."""
from shared import *
import tempfile
from zipfile import ZipFile,ZIP_DEFLATED
import re
import release5
import score5
import seal5
import repair_tests
import lessons5
import gallery5
import studies5
import advisory5
import compat5
import results5
import followup5

OUT=ROOT/'exports/v4-round5-local-evidence.zip'
FOLDERS=('controls','retry','fresh','lessons','repairs','renders','precheck','studies','compat','followup')
LOGS=('suite','grade-tests','round4tests','round5tests','active-tests','tinylog','drydpo','drysft','dryrl',
      'tokenlog','publish','rebuild','production','rehearse','prior-art','gallery','retrylog','retrygrade',
      'recoverylog','freshlog','freshmetal','freshgrade','fix-systems','fix-dialog','fix-mesh','fix-ui','fix-movement',
      'bindingstest','advisorylog','reload','design-radio','design-loom','design-wall','design-press','study-proof',
      'livepreview','compatibility','verify-release','gate','postsystems','submissions-check')


def check_static(base):
    seal5.verify(base)
    require(lessons5.summary(base)==read(REPORT/'lessons.json'),'lesson evidence')
    require(repair_tests.summary(base)==read(REPORT/'repairs.json'),'repairs')
    require(gallery5.build(base)==(REPORT/'review.html').read_text(),'gallery')
    studies5.verify(base)
    runs=(base/'livepreview').read_text().splitlines()
    require(len(runs)==len(set(runs))==12 and all(x.startswith(('chromium 320 ','chromium 1280 ')) for x in runs),
            'interactive preview')
    require(len((base/'gallery').read_text().splitlines())==9,'review browser logs')
    for file,n in [('suite',203),('grade-tests',46),('round4tests',16),('round5tests',35)]:
        require(f'{n} passed in ' in (base/file).read_text(),file)
    print('Verified release inputs, lessons, independent corrections, browser evidence and additional studies')


def check(base):
    check_static(base)
    release5.verify()
    require((base/'submissions-check').read_text().splitlines()==['PASS 320 64','PASS 1280 64'],'submissions view')
    require(followup5.verify(base)==read(REPORT/'followup.json'),'systems follow-up')
    require(read(REPORT/'coverage.json')==results5.coverage() and
            (REPORT/'RESULTS.md').read_text()==results5.report(base) and
            (REPORT/'submissions.html').read_text()==results5.submissions(base),'results tables')
    for name in ('retry','fresh'):
        computed=score5.summary(base,name)
        require(computed==read(REPORT/(name+'.json')),name+' reconstruction')
        if name=='fresh':release5.outcome(computed)
    retry=read(base/'retry/done.json')
    require(retry['recovered']==['epochs','chord','deltas'] and retry['source']==filehash(HERE/'memory5.py'),
            'replay recovery')
    for log,ids in [('retrylog',set(score5.summary(base,'retry')['decisions'])-set(retry['recovered'])),
                    ('recoverylog',set(retry['recovered'])),('freshmetal',{t['id'] for t in panel('fresh')})]:
        rows=re.findall(r'^([a-z0-9_]+) (\d+) (stop|length) (True|False)$',(base/log).read_text(),re.M)
        require(len(rows)==len(ids) and {r[0] for r in rows}==ids,log+' generation coverage')
        for k,n,finish,value in rows:
            source=read(base/('fresh' if log=='freshmetal' else 'retry')/(k+'.answer.json'))
            require((int(n),finish,value)==(source['tokens'],source['finish'],str(bool(source['text'].strip()))),k)
    require(advisory5.summary(base)==read(REPORT/'advisory.json'),'precheck')
    require(compat5.summary(base)==read(REPORT/'compatibility.json'),'HTML compatibility')
    require('Training blocked.' in (base/'gate').read_text() and 'Round 5 verified' in (base/'verify-release').read_text(),
            'launcher decision')
    print('Reconstructed all 64 model decisions, controls, frame digests and advisory outcomes')


def paths(base):
    for name in FOLDERS:
        for file in (base/name).rglob('*'):
            if file.is_file() and file.suffix in {'.json','.png'}:yield str(file.relative_to(base)),file
    for log in LOGS:yield log,base/log
    for root in (HERE,REPORT,DATA,ADD,studies5.OUT,ROOT/'runtime/v4_round5',ROOT/'runtime/v4_local'):
        for file in root.rglob('*'):
            if (file.is_file() and not file.name.startswith('.') and '__pycache__' not in file.parts
                    and file.name not in {'evidence.json','evaluated-files.json'}):
                yield 'sources/'+str(file.relative_to(ROOT)),file
    for file in (release5.LAUNCHER,release5.CURRENT,ROOT/'reports/round4/evidence.json',ROOT/'reports/round4/scores.json',
                 ROOT/'toolchains/v4/release.json',ROOT/'toolchains/v4/macos-py313.lock',ROOT/'reports/v4_gpu_cache.json'):
        yield 'sources/'+str(file.relative_to(ROOT)),file


def inspect_zip(path):
    with ZipFile(path) as z,tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        files=z.namelist()
        index=json.loads(z.read('index.json'))
        require(len(files)==len(set(files))==len(index)+1 and set(files)==set(index)|{'index.json'},'membership')
        require(sum(i.file_size for i in z.infolist())<500_000_000,'unexpected archive size')
        for key,checksum in index.items():
            parts=Path(key).parts
            require(parts and not Path(key).is_absolute() and '..' not in parts and str(Path(key))==key
                    and (parts[0] in (*FOLDERS,'sources') or key in LOGS),'unexpected member')
            data=z.read(key)
            require(sha(data)==checksum,key+' integrity')
            if parts[0]=='sources':
                src=ROOT.joinpath(*parts[1:])
                require(src.is_file() and not src.is_symlink() and filehash(src)==checksum,key+' workspace')
            else:
                f=base/key
                f.parent.mkdir(parents=True,exist_ok=True)
                f.write_bytes(data)
        require(set(index)=={k for k,_ in paths(base)},'unindexed evidence')
        check(base)
    return dict(file=OUT.name,entries=len(index),sha256=filehash(path),bytes=path.stat().st_size)


def package(base):
    check(base)
    if OUT.exists() or (REPORT/'evidence.json').exists():raise FileExistsError(OUT)
    with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
        target=Path(tmp)/OUT.name
        index={}
        with ZipFile(target,'x',compression=ZIP_DEFLATED,compresslevel=4) as z:
            for key,file in sorted(paths(base)):
                require(file.is_file() and not file.is_symlink() and key not in index,key)
                index[key]=filehash(file)
                z.write(file,key)
            z.writestr('index.json',json.dumps(index,indent=2,sort_keys=True)+'\n')
        record=inspect_zip(target)
        target.replace(OUT)
        put(REPORT/'evidence.json',record)


def verify():
    expected=read(REPORT/'evidence.json')
    require(filehash(OUT)==expected['sha256'],'archive changed')
    info=inspect_zip(OUT)
    require(expected==info,'receipt differs')
    print(info)


if __name__=='__main__':
    if len(sys.argv)>1:
        base=Path(sys.argv[1])
        if '--static' in sys.argv:check_static(base)
        elif '--check' in sys.argv:check(base)
        else:package(base)
    else:verify()
