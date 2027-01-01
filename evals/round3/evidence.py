"""Verify local first-pass evidence and offline repairs without reloading any weights."""
from score_round import ROOT,HERE,Path,sys,json,verify,check,read,lines,require,sha,digest,verify_frames,DEST
from report import file_sha
from stage import CANDIDATE,inspect
from responsive import documents
import tempfile
from zipfile import ZipFile,ZIP_DEFLATED
from collections import Counter
sys.path.insert(0,str(HERE))
import gallery
import repairs

OUT=ROOT/'exports/v4-round3-local-evidence.zip'


def controls(base):
    from judge import data,fixtures,GROUPS
    tasks,truth=data()
    expected={(t['id'],ok):sha(src.encode()) for t in tasks
              for ok,src in zip((True,False),fixtures(t,truth[t['id']]),strict=True)}
    entries={}
    frames=0
    for label in GROUPS:
        for r in read(base/'controls'/(label+'.json')):
            key=(r['id'],r['expected'])
            require(key not in entries and r['expected'] is r['grade']['passed'],r['id'])
            entries[key]=r['source']
            for obs in r['grade'].get('runs',[]):
                frames+=verify_frames(obs['frames'],base/'controls'/str(r['expected'])/'frames')
    require(expected==entries and len(entries)==76,'missing control')
    for label in ('calibration','direct','limited'):
        for g in read(base/label/'grades.json'):
            for obs in g['grade'].get('runs',[]):verify_frames(obs['frames'],base/label/'frames')
    print('Controls',len(entries),'frames',frames)


def material(base):
    verify(base)
    controls(base)
    repairs.summarize(base,True)
    rows,checks=inspect(base)
    candidate=read(CANDIDATE/'verification.json')
    require(file_sha(CANDIDATE/'practice.jsonl')==candidate['sha256']
            and file_sha(HERE/'stage.py')==candidate['builder']
            and rows==lines(CANDIDATE/'practice.jsonl'),'candidate mismatch')
    for k,v in checks.items():
        c=candidate['checks'][k]
        require({key:c[key] for key in v}==v and 0<c['supervised_tokens']<c['sequence_length']<24576,k)
    files={p.stem:file_sha(p) for p in documents()}
    sizes=read(base/'responsive.json')
    require(len(files)==len(sizes)==38 and {r['id']:r['source'] for r in sizes}==files,'viewport coverage')
    for r in sizes:
        require(not any(r[k] for k in ('issues','warnings','network','errors')) and len(r['metrics'])==5,'viewport checks')
        require(all(m['overflow']<=1 and m['hit']>=24 and m['controls']>0 for m in r['metrics']),'geometry')
    prod=read(base/'production.json')
    components={p.stem:file_sha(p) for p in documents() if p.suffix=='.svelte'}
    require({r['id']:r['sha256'] for r in prod['files']}==components,'production source')
    require(len(components)==17 and {(r['id'],r['width']) for r in prod['runs'] if r['serverRendered'] and r['activated']}
            =={(k,w) for k in components for w in (375,1440)},'production behavior')
    for k,v in read(DEST/'revised-fixtures.json')['cases'].items():
        require(v['positive']['passed'] and not v['negative']['passed'],k)
    evidence=read(base/'diagnostics/regression.json')
    index={g['id']:g for g in lines(base/'unseen/grades.jsonl')}
    require(len(evidence)==13,'regressions')
    for k,v in evidence.items():
        path,=(DEST/'regressions').glob(k+'.*')
        require(file_sha(path)==v['source'] and index[k]['submission']==v['submission']
                and not index[k]['grade']['passed'] and all(g['passed'] for g in v['results']),k)
    boundary=read(base/'diagnostics/boundaries.json')
    require(len(boundary)==12 and boundary['units']['repaired']['passed'],'edge controls')
    for k,v in boundary.items():
        require(v['submission']==index[k]['submission'] and v['control']['passed'] is (k!='units'),k)
        if v['original']:require(v['extended']['passed'],'new boundary issue '+k)
    fixes=set()
    for p in (base/'diagnostics/visual').glob('*.json'):
        r=read(p)
        source,=(DEST/'regressions').glob(p.stem+'.*')
        require(p.stem==r['id'] and r['grade']['passed'] and not index[p.stem]['grade']['passed']
                and r['source']==file_sha(source),p.name)
        fixes.add(p.stem)
        for run in r['grade']['runs']:verify_frames(run['frames'],p.parent/'frames')
    require(len(fixes)==16 and fixes|set(evidence)|set(read(DEST/'revised-fixtures.json')['cases'])
            =={k for k,g in index.items() if not g['grade']['passed']},'unaccounted failure')
    canvas=base/'diagnostics/canvas'
    runs=list(canvas.glob('*.json'))
    require(len(runs)==8,'canvas runs')
    for p in runs:
        r=read(p)
        require(r['expected'] is r['grade']['passed'] is (p.stem!='static'),p.name)
        for obs in r['grade']['runs']:verify_frames(obs['frames'],canvas/'frames')
    print('Links checked for practice, regressions, builds and captures')


def recount(base):
    material(base)
    check(base,archived=True)
    gallery.build(base,True)
    submissions={g['id']:g['submission'] for g in lines(base/'unseen/grades.jsonl')}
    diags=read(base/'diagnostics/native.json')+read(base/'diagnostics/web.json')
    require(len(diags)==38 and {g['id']:g['submission'] for g in diags}==submissions,'diagnostics coverage')
    for item in diags:
        for run in item.get('single_block',{}).get('runs',[]):
            verify_frames(run['frames'],base/'diagnostics/frames')


def files(base):
    selected={}
    for folder in ('unseen','controls','direct','limited','calibration','studio','diagnostics','replay'):
        for p in (base/folder).rglob('*'):
            if 'geometry' in p.parts:continue
            if p.is_file() and not p.is_symlink() and p.suffix in ('.json','.jsonl','.png','.py'):
                selected[p.relative_to(base).as_posix()]=p
    for name in ('production.json','responsive.json','unseen-log','check-log','active-tests','roundtests','suite','joint-log',
                 'grade-tests','svfinal2','sv-studio-final','production-final','reglog','boundlog','reviewlog',
                 'gallery-test','responsive-final2','model-typecheck','geo-final','pilot','lim-log','direct-log','compiler-log','webdiag','decision-log'):
        selected[name]=base/name
    for folder in (HERE,DEST,CANDIDATE):
        for p in folder.rglob('*'):
            if p.is_file() and not p.is_symlink() and '__pycache__' not in p.parts and p.name not in ('evidence.json','evaluated-files.json'):
                selected['sources/'+p.relative_to(ROOT).as_posix()]=p
    for path in read(HERE/'lock.json')['files']:
        if path.startswith('data/') and path.endswith('.jsonl'):continue
        selected['sources/'+path]=ROOT/path
    return selected


def verify_zip(path):
    with ZipFile(path) as z:
        require(z.testzip() is None,'CRC')
        index=json.loads(z.read('index.json'))
        require(len(z.namelist())==len(index)+1 and set(z.namelist())==set(index)|{'index.json'},'archive membership')
        with tempfile.TemporaryDirectory() as temp:
            base=Path(temp)
            for name,h in index.items():
                require(name and not Path(name).is_absolute() and '..' not in Path(name).parts and '\\' not in name,'archive path')
                value=z.read(name)
                require(sha(value)==h,'corrupt '+name)
                if name.startswith('sources/'):
                    require(file_sha(ROOT/name.removeprefix('sources/'))==h,'workspace drift '+name)
                else:
                    p=base/name
                    p.parent.mkdir(exist_ok=True,parents=True)
                    p.write_bytes(value)
            recount(base)
    return dict(file=path.name,entries=len(index)+1,sha256=file_sha(path),bytes=path.stat().st_size)


if __name__=='__main__':
    if '--material' in sys.argv:
        material(Path(sys.argv[1]))
        raise SystemExit(0)
    if len(sys.argv)>1:
        base=Path(sys.argv[1])
        recount(base)
        with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
            path=Path(tmp)/OUT.name
            with ZipFile(path,'x',compression=ZIP_DEFLATED,compresslevel=5) as z:
                index={}
                for key,file in sorted(files(base).items()):
                    require(file.is_file() and not file.is_symlink(),key)
                    index[key]=file_sha(file)
                    z.write(file,key)
                z.writestr('index.json',json.dumps(index,indent=2,sort_keys=True)+'\n')
            record=verify_zip(path)
            if OUT.exists() and record['sha256']!=file_sha(OUT):raise FileExistsError(OUT)
            path.replace(OUT)
            (DEST/'evidence.json').write_text(json.dumps(record,indent=2)+'\n')
    result=verify_zip(OUT)
    require(read(DEST/'evidence.json')==result,'incorrect archive receipt')
    print(result)

