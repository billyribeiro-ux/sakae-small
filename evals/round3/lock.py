"""Freeze inputs, scoring code and controls before the first model token."""
from decode import HERE, ROOT, require, sha, json, sys, Path, SAMPLER, SEED

DATA=ROOT/'data/sakae_mini_v4_ready'
GROUPS=['native','services','scene','animation','dialog','component']
CAP=12288


def selection(base):
    from decode import CALIBRATION, digest
    outcomes={}
    ids=set(CALIBRATION)
    for name in ('calibration','direct','limited'):
        directory=base/name
        meta=json.loads((directory/'run.json').read_bytes())
        records=list(map(json.loads,(directory/'answers.jsonl').read_bytes().splitlines()))
        grades=json.loads((directory/'grades.json').read_bytes())
        require(meta['pilot'] and meta['sampler']==SAMPLER and meta['seed']==SEED
                and meta['attempts']==1 and meta['cap']==8192 and meta['thinking'] is (name!='direct')
                and meta.get('reasoning_cap')==(3072 if name=='limited' else None),'calibration protocol')
        require(len(records)==len(grades)==8 and {r['id'] for r in records}==ids,'calibration inputs')
        for r,g in zip(records,grades,strict=True):
            require(r['id']==g['id'] and digest(r)==g['submission']
                    and sha(r['text'].encode())==r['response'],'pilot response')
        outcomes[name]=dict(wins=sum(g['grade']['passed'] for g in grades),
            finished=sum(bool(r['text'].strip()) for r in records),
            records=digest(records),grades=digest(grades),config=digest(meta))
    # Choose by measured first-pass wins, then by final answer availability.
    choice=max(outcomes,key=lambda n:(outcomes[n]['wins'],outcomes[n]['finished']))
    return dict(choice=choice,pilots=outcomes)


def schedule(rows):
    return [rows[:10]+rows[10:12]+rows[18:20],rows[12:18]+rows[36:],rows[20:36]]


def state(base):
    files=[HERE/f for f in ('tasks.py','briefs.jsonl','private.json','lock.py','decode.py','judge.py','score_round.py','web.cjs','rust_worker.py')]
    for directory,names in [('firstpass',('infer.py','score.py','references.py','visual.py','report.py','seal.py')),
                            ('stackprobe',('probe.py','controls.py','briefs.jsonl','lock.json')),
                            ('blind',('briefs.jsonl','lock.json'))]:
        files.extend(HERE.parent/directory/f for f in names)
    files.extend(DATA/f for f in ('V4_APEX_CORPUS_RECEIPT.json','sft_train.jsonl','sft_valid.jsonl','dpo_v4_train.jsonl','rlvr_v4_prompts.jsonl'))
    files.extend(ROOT/f for f in ('toolchains/v4/release.json','reports/v4_gpu_cache.json','reports/v4_rust_coverage.json',
                                   'evals/sakae_bench_200_grader.py','pipeline/v4_smoke_relay.py','pipeline/v4_similarity.py'))
    return dict(files={str(f.relative_to(ROOT)):sha(f.read_bytes()) for f in files},
                controls={k:sha((base/'controls'/(k+'.json')).read_bytes()) for k in GROUPS},
                seed=SEED,cap=CAP,sampler=SAMPLER,selection=selection(base),
                rule='One model answer per task. No examples, retrieval, system instructions, compiler feedback or editing. No retries. All 32 primary and six project tasks required.')


def audit():
    import seal
    from v4_similarity import grams
    tasks=list(map(json.loads,(HERE/'briefs.jsonl').read_bytes().splitlines()))
    private=json.loads((HERE/'private.json').read_bytes())
    require(len(private)==len(tasks)==38 and {t['id'] for t in tasks}==set(private),'missing task')
    prior=[json.loads(line) for study in ('firstpass','blind','stackprobe')
           for line in (HERE.parent/study/'briefs.jsonl').read_bytes().splitlines()]
    require(not set(private)&{r['id'] for r in prior},'prior identifier')
    for t in tasks:
        require(set(t)=={'prompt','track','id'}|({'tools'} if t['track']=='agent' else set()),'additional context')
        check=private[t['id']]
        for label in ('good','test'):
            if label=='good' and check.get('expected')=='PASS':continue
            if label in check:require(check[label] not in t['prompt'],'answer leakage')
    pair=max(len(a&b)/len(a|b) for a in (grams(t['prompt']) for t in tasks)
             for b in (grams(t['prompt']) for t in prior))
    require(pair<.80,'prior overlap')
    return seal.audit(tasks)|dict(earlier_max=pair)


def verify(base):
    doc=json.loads((HERE/'lock.json').read_bytes())
    require(doc==state(base)|dict(overlap=doc['overlap']),'changed release, prompts or grader')
    tasks=list(map(json.loads,(HERE/'briefs.jsonl').read_bytes().splitlines()))
    groups=schedule(tasks)
    require(len({t['id'] for group in groups for t in group})==sum(map(len,groups))==38,'batch assignment')
    return tasks,groups,CAP


def seal(base):
    import judge
    tasks,oracles=judge.data()
    expected={(t['id'],truth):sha(s.encode()) for t in tasks
              for truth,s in zip([True,False],judge.fixtures(t,oracles[t['id']]),strict=True)}
    seen={}
    for group in GROUPS:
        for r in json.loads((base/'controls'/(group+'.json')).read_bytes()):
            key=(r['id'],r['expected'])
            require(key not in seen and r['grade']['passed'] is r['expected'],str(key))
            seen[key]=r['source']
    require(expected==seen and len(seen)==76,'control coverage')
    overlap=audit()
    with (HERE/'lock.json').open('x') as f:print(json.dumps(state(base)|dict(overlap=overlap),indent=2,sort_keys=True),file=f)
    verify(base)
    print('sealed',len(seen),overlap['highest'],overlap['earlier_max'])


if __name__=='__main__':
    if sys.argv[1]=='audit':
        overlap=audit()
        print(overlap['highest'],overlap['earlier_max'])
    else:seal(Path(sys.argv[1]))
