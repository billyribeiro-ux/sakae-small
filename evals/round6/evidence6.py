"""Reconstruct decisions from original answers, records and verified frames. Never run model output."""
from base6 import *
import tempfile
from zipfile import ZipFile,ZIP_DEFLATED
import re
import release6
import score6
import seal6
import repairs6
import lessons6
import gallery6
import preferences6
import advisory6
import compat6
import results6
import followup6
import diagnostic_review6
import partial6
import resume6
import catalog6
import index6
import scroll6
import probe6
import bindings6
from decode6 import settings

OUT=ROOT/'exports/v4-round6-local-evidence.zip'
FOLDERS=('controls','retry','fresh','repairs','renders','extra-build','precheck','studies','compat','followup',
         'diagnostics','resumed','preference-probes','scroll')
LOGS=('suite','grade-tests','round4tests','r5tests','r6tests','active-tests','tinygen','drydpo','drysft','dryrl',
      'publish','production','extra-production','retrygrade','freshgrade','fix-systems','fix-dialog','fix-mesh','fix-ui',
      'fix-movement','bindings','advisory','views','diagnostic-live','more-rerun','more-rerun-motion','more-systems-final',
      'verify-release','gate','submissions-check','studies-log','scroll-log','checks-pair1','checks-pair2','stage-pairs',
      'compat-log','device.json','requests.json','initial-requests.json','inference-events','crossings','prospective-optimizer','index-test','rebuild-active','dry','local-base','local-run','local-grade')
LOGS += ('reconstruction/local-run', 'reconstruction/r6tests', 'reconstruction/requests.json',
         'reconstruction/resumed/run.json', 'reconstruction/resumed/detach.answer.json',
         'reconstruction/resumed/deadlines.answer.json', 'reconstruction/resumed/done.json')


def check_recovery(base):
    """Keep the interrupted MLX batch and its exact rerun distinct from the CUDA panel."""
    original = {
        'local-run': 'c84c9b2c3d3dcb3c7ab2983bc5ab8064675d6f949c507b888e0bc9d4decc152c',
        'resumed/run.json': 'f4110b0b3a009655455e72a37c0886f3723b7c3c0a919ef08004c145937f5135',
        'resumed/detach.answer.json': 'cb00a84bf04285ea97592935e5c7e89a6f9ca6a74ed3fae66befb1d2745f695d',
        'requests.json': '0e3f08120e71ce19c9b906502600897643b6b907d760be76b3ad1715a0ea4ceb',
    }
    rerun = base/'reconstruction'
    require(all(filehash(base/name)==h for name,h in original.items()), 'interrupted run changed')
    require(all(filehash(rerun/name)==h for name,h in original.items() if name!='local-run'),
            'recovery differs from saved answer, settings or prompts')
    for name in ('deadlines.answer.json', 'done.json'):
        require(filehash(base/'resumed'/name)==filehash(rerun/'resumed'/name), 'recovery copy differs')
    log = (rerun/'local-run').read_text().splitlines()
    expected = []
    for key in ('detach','deadlines'):
        answer = read(rerun/'resumed'/(key+'.answer.json'))
        expected.append(f"{key} {answer['tokens']} {answer['finish']}")
    require([line for line in log if not line.startswith('step ')]==expected+['Local recovery finished'],
            'incomplete MLX recovery log')
    require(f'{ROUND_TESTS} passed in ' in (rerun/'r6tests').read_text(), 'recovery tests')


def check_static(base):
    seal6.verify(base)
    release6.setup()
    require(lessons6.summary(base)==read(REPORT/'lessons.json'),'lesson evidence')
    require(repairs6.summary(base)==read(REPORT/'repairs.json'),'repairs')
    require(followup6.summary(base)==read(REPORT/'followup.json'),'follow-up')
    require(gallery6.build(base)==(REPORT/'review.html').read_text(),'gallery')
    require(scroll6.summary(base)==read(REPORT/'scroll.json'),'motion proof')
    preferences6.verify(base)
    bindings6.check_crossings(read(REPORT/'crossings.json'))
    probe6.verify(read(REPORT/'prospective-probe.json'))
    require(results6.coverage()==read(REPORT/'coverage.json'),'coverage')
    require(diagnostic_review6.summary(base)==read(REPORT/'diagnostic-review.json'),'diagnostic test')
    require(advisory6.summary(base)==read(REPORT/'advisory.json'),'precheck')
    require(compat6.summary(base)==read(REPORT/'compatibility.json'),'HTML compatibility')
    runs=(base/'views').read_text().splitlines()
    required={f'{e} {w} 16,0,23,40' for e in ['chromium','webkit','firefox'] for w in [320,768,1440]}
    require(index6.build(base)==(REPORT/'index.html').read_text(),'index image mismatch')
    require(set((base/'index-test').read_text().splitlines())=={
        f'{e} {w} true,true,42,0' for e in ('chromium','webkit','firefox') for w in [320,768,1440]},'index checks')
    require('Verified active schedule and optimizer probe' in (base/'rebuild-active').read_text(),'post-retirement verification')
    assets=catalog6.catalog()
    webgl={'radio','lotus','fan','beacon','rail','vault','steps3','cargo','scope','pages','glasshouse'}
    required.update(f"{e} {w} {v['title']}" for k,v in assets.items() for e in ['chromium','webkit','firefox']
                    for w in (320,1280) if e=='chromium' or k not in webgl)
    require(len(runs)==len(required)==217 and set(runs)==required,'offline browser coverage')
    for file,n in [('suite',203),('grade-tests',46),('round4tests',16),('r5tests',35),('r6tests',ROUND_TESTS)]:
        require(f'{n} passed in ' in (base/file).read_text(),file)
    for name,checksum in [('sakae-mini','4303117610a139ac1508a63725ae49f9a15b48c1c667ce26b887306b020313be'),
                          ('sakae-mini-q8','7beaf2cbfa20293c72bfee9779ce96a09445ccf367e6edd18515ba2dca532f04')]:
        require(filehash(REPORT/'retired'/(name+'-EXPORT_RECEIPT.json'))==checksum,'retired receipt')
    require(release6.outcome(score6.summary(base,'fresh')) is read(REPORT/'fresh.json')['passed'],'fresh outcomes')
    print('Verified the sealed tasks, active corpus, controls, repairs, prospective pairs and browser evidence')


def transfer(base,prefix):
    host=read(REPORT/(prefix+'hardware.json'))
    source=HERE/'initial' if prefix else HERE
    requests=base/(prefix+'requests.json')
    paths={'requests.json':requests,'gpu6.py':source/'gpu6.py','remote6.sh':source/'remote6.sh',
           'pipeline/v4_gpu_cache.py':ROOT/'pipeline/v4_gpu_cache.py','linux-cu.lock':ROOT/'toolchains/v4/linux-cu.lock',
           'reports/v4_gpu_cache.json':ROOT/'reports/v4_gpu_cache.json'}
    require(host['transferred']=={k:filehash(v) for k,v in paths.items()} and host['terminated'] and host['secure']
            and not host['training'] and 0<host['elapsed']<=host['limit_seconds']+90
            and abs(host['estimated']-host['elapsed']*host['rate']/3600)<1e-7,'hardware receipt')
    packets=read(requests)
    meta=read(REPORT/(prefix+'prompts.json'))
    require(len(packets)==2,'wrong batch count')
    for data,name in zip(packets,['fresh','retry'],strict=True):
        ids=data['inputs']
        require(digest(data)==meta[name]['packet'] and digest(ids)==data['digest'] and
                list(map(digest,ids))==meta[name]['hashes'] and len(ids)==len(panel(name)),name+' inputs')
        if not prefix:
            info=read(base/name/'run.json')
            require(data['settings']==settings(name)==info['config'] and info['packet']==digest(data)
                    and info['device']==host['gpu'],name+' configuration')
            for task,q in zip(panel(name),ids,strict=True):
                if name=='retry' and task['id'] in read(REPORT/'retry.json')['missing']:continue
                answer=read(base/name/(task['id']+'.answer.json'))
                require((answer['input_tokens'],answer['prompt'])==(len(q),digest(q)) and
                        re.fullmatch('[0-9a-f]{64}',answer['sequence']),name+' input binding')
    return host


def check(base):
    check_static(base)
    release6.verify()
    check_recovery(base)
    hardware=transfer(base,'')
    initial=transfer(base,'initial-')
    device=read(base/'device.json')
    require(device['name']==hardware['gpu']=='NVIDIA H100 NVL' and device['torch'].split('+')[0]=='2.16.0'
            and device['transformers']=='5.27.1' and device['snapshot']==settings('fresh')['revision']
            and device['script']==filehash(HERE/'gpu6.py') and 'A100' in initial['gpu'],'runtime')
    require((base/'submissions-check').read_text().splitlines()==['PASS 320 61','PASS 1280 61'],'submission view')
    require((REPORT/'RESULTS.md').read_text()==results6.report(base) and
            (REPORT/'submissions.html').read_text()==results6.submissions(base),'result tables')
    require(resume6.summary(base)==read(REPORT/'local-replay.json'),'local replay evidence')
    pins=read(ROOT/'reports/v4_gpu_cache.json')[0]['files']
    log=(base/'local-base').read_text().splitlines()
    require(all(f'{k} {n} verified' in log for k,(n,_) in pins.items()), 'weight verification')
    events=(base/'inference-events').read_text()
    for name in ('fresh','retry'):
        computed=score6.summary(base,name) if name=='fresh' else partial6.summary(base)
        require(computed==read(REPORT/(name+'.json')),name+' reconstruction')
        records=re.findall('^'+name+r' ([a-z0-9_]+) (\d+) (stop|length)$',events,re.M)
        actual={k:(int(n),kind) for k,n,kind in records}
        require(len(records)==len(computed['decisions']) and
                actual=={k:(g['tokens'],g['finish']) for k,g in computed['decisions'].items()},name+' completion')
        if name=='retry':continue
        done=read(base/name/'done.json')
        require(0<done['elapsed']<=hardware['elapsed'] and done['peak']>0 and done['event']=='done','device run')
    require('Training blocked.' in (base/'gate').read_text() and 'Round 6 verified' in (base/'verify-release').read_text(),
            'launcher decision')
    print('Reconstructed all completed model decisions, generation bindings, controls and test evidence')

ROUND_TESTS=55


def paths(base):
    for name in FOLDERS:
        for file in (base/name).rglob('*'):
            if file.is_file() and file.suffix in {'.json','.png'}:yield str(file.relative_to(base)),file
    for log in LOGS:yield log,base/log
    for root in (HERE,REPORT,DATA,ADD,preferences6.OUT,ROOT/'runtime/v4_round6',ROOT/'runtime/v4_round5',ROOT/'runtime/v4_local'):
        for file in root.rglob('*'):
            if (file.is_file() and not file.name.startswith('.') and '__pycache__' not in file.parts
                    and file.name not in {'evidence.json','evaluated-files.json'}):
                yield 'sources/'+str(file.relative_to(ROOT)),file
    for file in (release6.LAUNCHER,release6.CURRENT,ROOT/'reports/round5/evidence.json',ROOT/'reports/round5/fresh.json',
                 PREV/'studies5.py',ROOT/'tests/test_google_rigor_suite.py',ROOT/'V4_CURRENT.md',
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
