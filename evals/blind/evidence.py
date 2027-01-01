"""Archive only reviewed sources, evaluation outputs and reproducing logs. Exclude weights."""
from pathlib import Path
import json
import sys
import zipfile
import tempfile
from run import ROOT, DIR, sha, digest
from review import audit, DEST
from report import require, file_sha, verify_frames

OUT = ROOT/'exports/v4-blind-local-evidence.zip'


def contents(base):
    files = {}
    def add(file, name):
        require(file.is_file() and not file.is_symlink() and name not in files, 'unexpected input '+name)
        files[name] = file
    for folder in ('stack','blind','diagnostics','controls','repairs','reverified','visual'):
        for f in (base/folder).rglob('*'):
            if f.suffix in ('.json','.jsonl','.png'):
                add(f, str(f.relative_to(base)))
    for name in ('admission.json','current.log','evaltests','redteam','dryS','dryD','dryR','extended',
                 'blind-log','grades','finalreview','final-diags','svfix2','blocked','pkg-blocked','releasebuild','launch-verify','stack-log','regress','pipeline-tests','pipe-retry','pipe3','retired','rawcheck','patchdiag'):
        add(base/name, 'logs/'+name)
    for pattern in ('evals/stackprobe/*.py','evals/stackprobe/*.cjs','evals/stackprobe/*.json*',
                    'evals/blind/*.py','evals/blind/*.json*','evals/blind/*.cjs',
                    'evals/firstpass/*.py','evals/firstpass/*.json*','evals/firstpass/*.cjs',
                    'reports/firstpass/parent/*.json','reports/firstpass/evidence.json',
                    'reports/blind/fixes/*','reports/blind/*.json','reports/blind/*.md','reports/blind/*.html',
                    'reports/v4_firstpass_gate.json','reports/v4_ready_runs.json','reports/v4_additions_cpu.json',
                    'reports/v4_gpu_cache.json','reports/v4_ready_tokens.json','pipeline/v4_firstpass_gate.py',
                    'pipeline/v4_practice.py','pipeline/v4_ready.py','pipeline/v4_preflight.py',
                    'runpod_v4_apex_pipeline.sh','tests/test_v4_practice.py','toolchains/v4/release.json',
                    'toolchains/v4/macos-py313.lock','toolchains/v4/web/package.json','V4_PLAN.md',
                    'exports/sakae-mini-v4-practice-integrated.tar.gz.sha256',
                    'data/sakae_mini_v4_ready/V4_APEX_CORPUS_RECEIPT.json'):
        for file in ROOT.glob(pattern):
            if file.parent==DEST and file.name in ('evidence.json','evaluated-files.json'):
                continue
            add(file,'sources/'+str(file.relative_to(ROOT)))
    return files


def verify_stack(base):
    folder = base/'stack'
    taskdir = ROOT/'evals/stackprobe'
    lock = json.loads((taskdir/'lock.json').read_bytes())
    require(all(file_sha(ROOT/name)==v for name,v in lock['files'].items()), 'changed probe')
    require(lock['controls']==file_sha(folder/'checks.json') and lock['briefs']==file_sha(taskdir/'briefs.jsonl'), 'changed controls or prompts')
    controls = json.loads((folder/'checks.json').read_bytes())
    require(len(controls)==12 and all(c['expected'] is c['grade']['passed'] for c in controls),'probe controls')
    tasks = list(map(json.loads,(taskdir/'briefs.jsonl').read_bytes().splitlines()))
    answers = list(map(json.loads,(folder/'fresh.jsonl').read_bytes().splitlines()))
    grades = json.loads((folder/'grades.json').read_bytes())
    report = json.loads((DEST/'stack.json').read_bytes())
    meta = json.loads((folder/'fresh.json').read_bytes())
    require(meta['attempts']==1 and meta['temperature']==0 and meta['thinking'] is False
            and meta['revision']==report['revision'] and meta['tasks']==digest(tasks)
            and meta['runner']==lock['runner'], 'probe metadata')
    require(len(grades)==len({r['prompt'] for r in answers})==report['total']==6
            and digest(grades)==report['results']
            and sum(r['grade']['passed'] for r in grades)==report['passed'],'probe score')
    for t,r,g in zip(tasks,answers,grades,strict=True):
        require(t['id']==r['id']==g['id'] and r['task']==digest(t) and g['submission']==digest(r)
                and r['response']==sha(r['text'].encode()) and g['grade']['reason']==report['outcomes'][r['id']],
                'probe binding')
        require(g['frames']==sum(verify_frames(run['frames'],folder/'frames')
                for run in g['grade'].get('runs',[])), 'probe frames')
    for c in controls:
        for obs in c['grade'].get('runs',[]):
            verify_frames(obs['frames'],folder/('good' if c['expected'] else 'bad')/'frames')


def check(path):
    with zipfile.ZipFile(path) as z:
        require(z.testzip() is None,'CRC error')
        index=json.loads(z.read('index.json'))
        require(len(index)+1==len(z.namelist()) and set(index)|{'index.json'}==set(z.namelist()), 'membership')
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for name,h in index.items():
                require(not Path(name).is_absolute() and '..' not in Path(name).parts,'unsafe path')
                data=z.read(name)
                require(sha(data)==h,'content hash '+name)
                if name.startswith('sources/'):
                    f=ROOT/name.removeprefix('sources/')
                    require(file_sha(f)==h,'workspace drift '+name)
                else:
                    out=dest/name
                    out.parent.mkdir(parents=True,exist_ok=True)
                    out.write_bytes(data)
            audit(dest, True)
            verify_stack(dest)
    return dict(file=path.name, sha256=file_sha(path), entries=len(index)+1, bytes=path.stat().st_size)


if __name__=='__main__':
    if len(sys.argv)==2:
        work = Path(sys.argv[1])
        audit(work,True)
        files = contents(work)
        with tempfile.TemporaryDirectory(dir=OUT.parent) as tmp:
            temp=Path(tmp)/OUT.name
            with zipfile.ZipFile(temp,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
                index={}
                for name,file in sorted(files.items()):
                    index[name]=file_sha(file)
                    z.write(file,name)
                z.writestr('index.json',json.dumps(index,indent=2,sort_keys=True)+'\n')
            record=check(temp)
            if OUT.exists() and file_sha(OUT)!=record['sha256']:
                raise FileExistsError(OUT)
            temp.replace(OUT)
        (DEST/'evidence.json').write_text(json.dumps(record,indent=2)+'\n')
    result=check(OUT)
    require(result==json.loads((DEST/'evidence.json').read_bytes()),'changed evidence')
    print(result)
