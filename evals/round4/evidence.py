"""Archive verification works offline without loading a model or running a generated file."""
from experiment import *
from decision import recount
from protocol import verify
from checks import verify_frames
from replay import archived,MODES
from confirm import verify_variant,ADD
from report import file_sha
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED
sys.path.insert(0,str(HERE))
import diagnostics
import public_contracts
import review_book
import development

OUT=ROOT/'exports/v4-round4-local-evidence.zip'
TOOLCHAIN=ROOT/'toolchains/v4'
FOLDERS=('fresh','development','controls','assisted','revision','audit-pairs','systems','atelier','renders','diagnostics')
LOGS=('suite','grade-tests','active-tests','roundtests','parity','trial','devmarks','nativegen','stack-gen','stack-marks',
      'revgen','revmarks','replaylog','freshlog','freshmarks','rerender','stage-final','systems-test','systems-final',
      'pair-tests','stage','likelihood','locked-gate','clicheck','precheck','public-check')


def pins():
    registry=read(ROOT/'reports/v4_registry_versions.json')
    versions=read(TOOLCHAIN/'versions.json')
    require(registry['cutoff']=='2026-12-31','version cutoff')
    for key in ('npm','pypi','runtime','cargo'):
        require(versions[key]=={n:item['version'] for n,item in registry[key].items()},key+' pins')
        for name,entry in registry[key].items():
            require(entry['published'][:10]<=registry['cutoff'] and entry['source'].startswith('https://'),name)
    print('Pinned entries matched to saved registry evidence',sum(len(x) for x in versions.values()))


def calibrations(base):
    answer,original=archived(base)
    fences=read(base/'development/fences.json')
    require({k:d['grade']['passed'] for k,d in fences.items()}==dict(doc=True,double=False,truncated=False,
            prose=False,bad=False),'Rustdoc controls')
    for m in MODES+('assisted','revision'):
        folder=base/m if m in ('assisted','revision') else base/'development'/m
        if m!='prior':
            meta=read(folder/'meta.json')
            require(meta['seed']==SEED and meta['panel']==digest(pilot()) and
                    meta['revision']==read(RESULTS/'scores.json')['revision'],m)
            if m in MODES:
                require(meta['attempts']==1 and meta['thinking'] is (m=='native') and
                        meta['runtime']==file_sha(HERE/('v4_reasoning.py' if m=='native' else 'v4_inference.py')),m+' runtime')
            else:
                require(meta['development_only'] and meta['system_context'] and
                        meta['template']==file_sha(HERE/'candidate_context.py'),m+' template')
        verdicts={}
        for t in pilot():
            k=t['id']
            raw=answer[k] if m=='prior' else read(folder/(k+'.answer.json'))
            g=original[k] if m=='prior' else read(folder/(k+'.grade.json'))
            require(digest(raw)==g['submission'] and sha(raw['text'].encode())==raw['response']
                    and digest(t)==raw['task'] and raw['id']==g['id']==k,k+' answer')
            if m!='prior':
                for r in g['grade'].get('runs',[]):verify_frames(r['frames'],folder/'frames')
            if m in MODES:
                decision=read(base/'development/decisions'/(m+'-'+k+'.json'))
                require(decision['submission']==digest(raw) and decision['tokens']==raw['tokens']
                        and decision['previous'] is g['grade']['passed'],m+' decision')
            else:verdicts[k]=g['corrected']
            if m=='revision':
                ctx=read(folder/(k+'.context.json'))
                require(ctx['previous']==read(base/'assisted'/(k+'.answer.json'))['response']
                    and ctx['task']==digest(t) and meta['diagnostics']==file_sha(ROOT/'runtime/v4_local/feedback.py'),k+' review')
        if m in ('assisted','revision'):
            require(read(RESULTS/(m+'.json'))==dict(development_only=True,decisions=verdicts,
                    passed=sum(verdicts.values()),total=len(PILOT)),m+' replay')
    require(development.choose(base)==read(RESULTS/'development.json'),'initial calibration')
    print('Historical comparisons',len(PILOT)*6)


def check(base):
    pins()
    verify(base)
    calibrations(base)
    recount(base,True)
    verify_variant(base)
    require(read(RESULTS/'diagnostics.json')==diagnostics.totals(base),'diagnostic summaries')
    record=read(RESULTS/'public_contracts.json')
    require(record==public_contracts.summary(record['records'],record['practice']),'contract review')
    require((RESULTS/'review.html').read_text()==review_book.content(base),'review page mismatch')
    print('Verified controls, frames, candidate, diagnostic records and review book')


def paths(base):
    for name in FOLDERS:
        for file in (base/name).rglob('*'):
            if file.is_file() and file.suffix in {'.json','.png'}:
                yield str(file.relative_to(base)),file
    for log in LOGS:yield 'logs/'+log,base/log
    for root in (HERE,RESULTS,ROOT/'runtime/v4_local',ADD):
        for file in root.rglob('*'):
            if (file.is_file() and not file.name.startswith('.') and '__pycache__' not in file.parts
                    and file.name not in {'evidence.json','evaluated-files.json'}):
                yield 'sources/'+str(file.relative_to(ROOT)),file
    for file in (ROOT/'reports/v4_registry_versions.json',TOOLCHAIN/'versions.json',TOOLCHAIN/'macos-py313.lock',
                 ROOT/'reports/round3/evidence.json',ROOT/'reports/round3/scores.json'):
        yield 'sources/'+str(file.relative_to(ROOT)),file


def inspect_zip(path):
    with ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp)
        files=z.namelist()
        index=json.loads(z.read('index.json'))
        require(len(files)==len(set(files))==len(index)+1 and set(files)==set(index)|{'index.json'},'membership')
        for key,checksum in index.items():
            parts=Path(key).parts
            require(parts and not Path(key).is_absolute() and '..' not in parts and str(Path(key))==key
                    and parts[0] in (*FOLDERS,'sources','logs'),'unexpected member')
            data=z.read(key)
            require(sha(data)==checksum,key+' integrity')
            if parts[0]=='sources':
                src=ROOT.joinpath(*parts[1:])
                require(src.is_file() and not src.is_symlink() and file_sha(src)==checksum,key+' workspace')
            else:
                f=base/key
                f.parent.mkdir(parents=True,exist_ok=True)
                f.write_bytes(data)
        require(set(index)=={k for k,_ in paths(base)},'unindexed evidence')
        check(base)
    return dict(file=OUT.name,entries=len(index),sha256=file_sha(path),bytes=path.stat().st_size)


def package(base):
    check(base)
    if OUT.exists() or (RESULTS/'evidence.json').exists():raise FileExistsError(OUT)
    with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
        target=Path(tmp)/OUT.name
        index={}
        with ZipFile(target,'x',compression=ZIP_DEFLATED,compresslevel=4) as z:
            for key,file in sorted(paths(base)):
                require(file.is_file() and not file.is_symlink() and key not in index,key)
                index[key]=file_sha(file)
                z.write(file,key)
            z.writestr('index.json',json.dumps(index,indent=2,sort_keys=True)+'\n')
        record=inspect_zip(target)
        target.replace(OUT)
        put(RESULTS/'evidence.json',record)


if __name__=='__main__':
    if len(sys.argv)>1:
        base=Path(sys.argv[1])
        if '--check' in sys.argv:
            check(base)
            raise SystemExit(0)
        package(base)
    info=inspect_zip(OUT)
    require(read(RESULTS/'evidence.json')==info,'receipt differs')
    print(info)

