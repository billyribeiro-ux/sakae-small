"""Archive and cross-check the local Q6 development experiments. No training-time dependency on MLX."""
from pathlib import Path
import sys,tarfile,json,hashlib,re,os,collections,argparse
from v4_quality import ROOT, fingerprint
sys.path.insert(0,str(ROOT/'evals'))
from v4_score_pilot import MOTION,DB,sha,historical,frozen

REPORT=ROOT/'reports/v4_specialist.json'
ARCHIVE=ROOT/'exports/v4_specialist_generations_20261231.tar.gz'
RECEIPT=ROOT/'data/sakae_mini_v4_apex/V4_APEX_CORPUS_RECEIPT.json'
STAGES=['original','long','context','adapter','repair','example','guard']
GPU='webgpu_shaders_wasm'

def require(ok,reason):
    if not ok:raise ValueError(reason)

def reference(name):
    return json.loads((ROOT/'reports'/('v4_'+name+'.json')).read_text())

def archive(folder):
    names=['repair-plan.json','browser.json','guard-browser.json','edits.json','graded.json','guard.json',
           'graphics.json','gpu-prompts.json','dryS','dryD','dryR','pytest.log','current.log','hashcheck',
           'pilot2','head','motion','guide','sample','testMLX','gpu','repaired','controls','gradegpu','grading','guardrender','render']
    names+=sorted(p.name for p in folder.glob('*.jsonl'))
    with tarfile.open(ARCHIVE,'x:gz') as out:
        for key in names:
            p=folder/key
            require(p.is_file() and p.stat().st_size and not p.is_symlink(),key)
            out.add(p,arcname=key,recursive=False)
    ARCHIVE.chmod(0o600)
    return {k:fingerprint(folder/k) for k in names}

def unpack(members):
    result={}
    with tarfile.open(ARCHIVE) as archive:
        for m in archive:
            require(m.isfile() and m.name in members and m.name not in result and m.size<16000000,m.name)
            content=archive.extractfile(m).read()
            require(sha(content)==members[m.name],m.name)
            result[m.name]=content
    require(result.keys()==members.keys(),'Archive contents')
    return result

def artifacts():
    pilot=reference('local_pilot')
    head=reference('review_head')
    screen=reference('review_screen')
    require(pilot['receipt']==head['receipt']==fingerprint(RECEIPT),'pilot receipt')
    files={**pilot['inputs'],'exports/v3_q6_stack_pilot/adapters.safetensors':pilot['archive'],
        'exports/v4_q6_review_head.npz':head['parameters'],'pipeline/v4_review_head.py':head['generator'],
        'reports/v4_live_hashes.json':head['model_hashes'],'runtime/review_checks.py':screen['source'],
        'reports/v4_review_head.json':screen['classifier']}
    for name,digest in files.items():require(fingerprint(ROOT/name)==digest,name)
    for path in ('exports/v3_q6_stack_pilot/adapter_config.json','reports/v4_assisted_audit.json',
                 'reports/v4_local_pilot.json','reports/v4_review_screen.json',
                 'reports/v4_sft_core.json','toolchains/v4/web/pnpm-lock.yaml'):
        files[path]=fingerprint(ROOT/path)
    return files

def analyze(members):
    data=unpack(members)
    doc=lambda k:json.loads(data[k])
    def rows(k):
        lines=list(map(json.loads,data[k].splitlines()))
        index={x['id']:x for x in lines}
        require(len(index)==len(lines),k)
        return index
    tasks={t['id']:t for t in frozen()}
    ids=lambda g:{k for k,t in tasks.items() if t['track']==g}
    panels=doc('graded.json')
    panels['guard']={MOTION:doc('guard.json')}
    old=historical()
    require(set(panels)==set(STAGES),'Missing generation stage')
    browser=doc('browser.json')
    guard=doc('guard-browser.json')
    require(guard['chromium']==browser['chromium'],'browser mismatch')
    for run,n in ((browser,150),(guard,25)):
        controls={r['id']:r['status'] for r in run['rows'] if r['stage']=='control'}
        require(len(run['rows'])==n+6 and controls==dict(ok='smoke_pass',overflow='smoke_failed',broken='smoke_failed',
            compile='compile_failed',invalid_import='smoke_failed',motion='smoke_failed'),'browser controls')
    rendered={(r['stage'],r['id']):r for r in browser['rows']+guard['rows'] if r['stage']!='control'}
    require(len(rendered)==175,'Missing browser record')
    results={}
    for stage in STAGES:
        groups=panels[stage]
        require(set(groups)==({MOTION} if stage in ('long','guard') else {MOTION,DB}),stage)
        results[stage]={}
        for group,panel in groups.items():
            raw=old if stage=='original' else rows('motion.jsonl' if stage=='long' else f'{stage}-{group}.jsonl')
            if stage!='original':require(set(raw)==ids(group),'raw panel')
            grades=panel['grades']
            require(len(grades)==25 and {g['id'] for g in grades}==ids(group),'scored panel')
            stats=dict(panel['summary'])
            require(stats['passed']==sum(g['passed'] for g in grades),'score')
            stats['by_family']=dict(collections.Counter(tasks[g['id']]['subtrack'] for g in grades if g['passed']))
            checks=collections.Counter()
            for g in grades:
                k=g['id']
                row=raw[k]
                require(sha(row['text'].encode())==g['response_sha256'] and row['prompt_hash']==g['prompt'],k)
                if group!=MOTION:continue
                b=rendered[stage,k]
                require(b['response']==g['response_sha256'],k+' browser source')
                views=b['views']
                if views:
                    require(len(views)==4 and {(v['width'],v['reduced']) for v in views}=={(w,r) for w in [1440,390] for r in [False,True]},k)
                    checks['attempted']+=1
                ok=b['status']=='smoke_pass'
                require(ok==(bool(views) and all(v['ok'] for v in views)),k+' browser score')
                checks['browser_pass']+=ok
                checks['both']+=ok and g['passed']
            if group==MOTION:stats.update(checks)
            if stage=='repair':
                retry=rows(f'second-{group}.jsonl')
                require(set(retry)=={k for k,meta in doc('repair-plan.json').items() if meta['track']==group and meta['retry']},'retry')
                parents=rows(f'context-{group}.jsonl')
                require(all(raw[k]==retry.get(k,parents[k]) for k in raw),'retry selection')
                stats['retries']=len(retry)
                stats['total_with_initial_tokens']=sum(r['tokens'] for r in [*parents.values(),*retry.values()])
            if stage=='guard':
                parents=rows(f'example-{MOTION}.jsonl')
                changed={k for k,r in parents.items() if raw[k]!=r}
                require(changed==set(panel['changed']),'edit coverage')
                stats['edits']=len(changed)
                stats['changed_browser_pass']=sum(rendered['guard',k]['status']=='smoke_pass' for k in changed)
            results[stage][group]=stats
    audits=reference('assisted_audit')
    edits=doc('edits.json')
    reviews=rows('review.jsonl')
    require(set(edits)==set(reviews)==ids('ship_auditor') and audits['raw']==sha(data['review.jsonl']),'review coverage')
    for r in audits['cases']:require(sha(reviews[r['id']]['text'].encode())==r['hash'],'review response')
    gpu=doc('graphics.json')
    outputs=rows('example-'+GPU+'.jsonl')
    require(set(outputs)==ids(GPU)=={x['id'] for x in gpu} and len(gpu)==25,'graphics coverage')
    for c in gpu:require(c['response_sha256']==sha(outputs[c['id']]['text'].encode()),'graphics hash')
    dry=[doc(k) for k in ('dryS','dryD','dryR')]
    require(all(d['dry_run_ok'] for d in dry) and dry[0]['batch_conflicts']['tail_edges']==0,'trainer check')
    failures=set(re.findall(r'^_+ (.+?) _+$',data['pytest.log'].decode(),re.M))
    previous={f['test'] for f in reference('regression')['failures']}
    require(failures==previous and len(failures)==24,'Repository failure set changed')
    return dict(baseline_failure_names=sorted(failures),receipt=fingerprint(RECEIPT),archive=fingerprint(ARCHIVE),members=members,files=artifacts(),
        methodology='Exploratory local Q6 V3 panels. Repeated families. Guard edits are post hoc. No trained V4 or Astra inference.',
        chromium=browser['chromium'],scores=results,
        graphics=dict(passed=sum(c['passed'] for c in gpu),n=len(gpu),
                      by_family=dict(collections.Counter(c['subtrack'] for c in gpu if c['passed']))),
        review=audits['summary'],patch_checks={k:v for k,v in edits.items() if v['verdict']=='FAIL'},
        dry_runs=dry,tests={k:data[k].decode().strip().splitlines()[-1] for k in ('current.log','pytest.log')})

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--archive',type=Path)
    args=ap.parse_args()
    if args.archive:
        os.umask(0o077)
        members=archive(args.archive)
        require(all(fingerprint(args.archive/k)==v for k,v in members.items()),'Changed input')
        result=analyze(members)
        REPORT.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    result=json.loads(REPORT.read_text())
    require(fingerprint(ARCHIVE)==result['archive'],'modified evidence archive')
    require(analyze(result['members'])==result,'report mismatch')
    print(result['tests'],result['graphics'])
    for k in STAGES:
        t=result['scores'][k][MOTION]
        print(k,t['passed'],t['browser_pass'],t['both'],result['scores'][k].get(DB,{}).get('passed'))
if __name__=='__main__':main()
