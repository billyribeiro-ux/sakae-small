"""Freeze both the method and the corpus before any new prompts reach the model."""
from shared import *
from controls5 import fixtures,checks
from collections import Counter
from v4_firstpass_gate import TRACKS
from v4_similarity import grams
import v4_ready as ready
from generate import PARAMS,CAP,SEED
import seal as older

LOCK=HERE/'lock.json'
SOURCES=['shared.py','generate.py','score5.py','briefs5.py','briefs.jsonl','private.json','controls5.py','rust_worker.py','visual5.py','web.cjs','seal5.py']


def structural():
    tasks=panel('fresh')
    keys=read(HERE/'private.json')
    require(len(tasks)==len(keys)==len({t['id'] for t in tasks})==len({t['prompt'] for t in tasks})==38,'coverage')
    require(set(keys)=={t['id'] for t in tasks},'oracle coverage')
    for t in tasks:
        o=keys[t['id']]
        require(set(t)=={'prompt','id','track'}|({'tools'} if t['track']=='agent' else set()),'unexpected public field')
        if 'test' in o:require(o['test'] not in t['prompt'],'test leak')
        if 'good' in o and o.get('expected')!='PASS':require(o['good'] not in t['prompt'],'control leak')
    require(Counter(t['track'] for t in tasks[:32])==TRACKS,'primary mix')
    require(Counter(t['track'] for t in tasks[32:])==dict(review=2,layout=1,motion=1,svelte=1,**{'3d':1}),'project mix')
    return tasks


def screen():
    tasks=structural()
    old=[r for folder in ('firstpass','blind','stackprobe','round3','round4')
         for r in rows(HERE.parent/folder/'briefs.jsonl')]
    require(not {t['id'] for t in tasks}&{t['id'] for t in old},'reused task id')
    previous=[grams(t['prompt']) for t in old]
    scores=[max(len(g&a)/len(g|a) for a in previous) for g in [grams(t['prompt']) for t in tasks]]
    require(max(scores)<.8,'old prompt overlap')
    older.DATA=DATA
    stats=older.audit(tasks)
    require(stats['counts']['sft_train']==5246 and stats['counts']['dpo_v4_train']==1897,'stale scan')
    result=dict(stats,previous_max=max(scores),previous=len(old),panel=digest(tasks),receipt=filehash(DATA/RECEIPT))
    print('overlap',max(scores),stats['highest'],stats['counts'])
    return result


def controls(base):
    truth=read(HERE/'private.json')
    expected={(t['id'],ok):sha(code.encode()) for t in panel('fresh')
              for ok,code in zip([True,False],fixtures(t,truth[t['id']]),strict=True)}
    actual={}
    frames=0
    folder=base/'controls'
    for group in checks.GROUPS:
        for row in read(folder/(group+'.json')):
            key=(row['id'],row['expected'])
            g=row['grade']
            require(key not in actual and type(key[1]) is bool and g['passed'] is key[1],key)
            actual[key]=row['source']
            for r in g.get('runs',[]):frames+=checks.verify_frames(r['frames'],folder/str(row['expected'])/'frames')
    require(len(actual)==76 and actual==expected,'invalid grader controls')
    require(all(actual[k,True]!=actual[k,False] for k in truth),'duplicate controls')
    return dict(count=76,frames=frames,hashes={g:filehash(folder/(g+'.json')) for g in checks.GROUPS})


def state(base):
    tasks=structural()
    scan=read(REPORT/'overlap.json')
    require(scan['panel']==digest(tasks) and max(scan['highest'],scan['previous_max'])<.8 and
            scan['receipt']==filehash(DATA/RECEIPT),'drift')
    sources=[HERE/n for n in SOURCES]+[PREV/n for n in ('checks.py','experiment.py','v4_inference.py','v4_reasoning.py','lock.json','cases.py')]
    sources+=[ROOT/'toolchains/v4/release.json',REPORT/'overlap.json',REPORT/'tokens.json',REPORT/'runs.json',
              ROOT/'reports/round4/scores.json',ROOT/'reports/round4/evidence.json']
    previous=read(PREV/'lock.json')['files']
    require(all(filehash(ROOT/k)==h for k,h in previous.items()),'inherited file drift')
    return dict(files={str(p.relative_to(ROOT)):filehash(p) for p in sources},manifest=ready.manifest(DATA),
                panel=digest(tasks),checks=controls(base),params=PARAMS,token_limit=CAP,seed=SEED,
                policy='One generation per public brief with tool schemas only. Require 32 primary and 6 project passes. No help, no retries.')


def verify(base):
    require(read(LOCK)==state(base),'sealed inputs changed')


if __name__=='__main__':
    base=Path(sys.argv[1])
    if sys.argv[2]=='screen':put(REPORT/'overlap.json',screen())
    elif sys.argv[2]=='seal':
        require(not (base/'fresh').exists(),'attempted task')
        put(LOCK,state(base))
        verify(base)
        print('locked',filehash(LOCK),read(LOCK)['checks']['frames'],'control frames')
    elif sys.argv[2]=='verify':verify(base)
    else:raise ValueError('mode')

