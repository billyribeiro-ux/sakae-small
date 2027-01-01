"""Preserve partial replay evidence at the hardware time limit. No invented responses."""
from base6 import *
from collections import Counter
from decode6 import settings
from score6 import checks


def summary(base):
    folder=base/'retry'
    meta=read(folder/'run.json')
    tasks=panel('retry')
    host=read(REPORT/'hardware.json')
    require(host['terminated'] and host['elapsed']>=host['limit_seconds'] and not (folder/'done.json').exists(),
            'incomplete replay without a measured timeout')
    require(meta['config']==settings('retry'),'wrong settings')
    require(meta['packet']==read(REPORT/'prompts.json')['retry']['packet'],'wrong packet')
    decisions={}
    missed=[]
    runs=frames=0
    for task in tasks:
        k=task['id']
        source=folder/(k+'.answer.json')
        path=folder/(k+'.grade.json')
        if not source.exists():
            require(not path.exists(),k+' grade without answer')
            missed.append(k)
            continue
        answer=read(source)
        entry=read(path)
        require(answer['id']==entry['id']==k and answer['task']==digest(task)
                and digest(answer)==entry['submission'] and sha(answer['text'].encode())==answer['response']
                and 0<answer['tokens']<=meta['config']['cap'] and answer['finish'] in ('stop','length'),k)
        g=entry['grade']
        expected={'rust_build':'cargo_test','rust_repair':'cargo_test','wasm32':'native_test_and_wasm_export',
                  'agent':'correct_action'}.get(task['track'],'behavior_verified')
        require(g['passed'] is (g['reason']==expected),k)
        if g['passed'] and expected=='behavior_verified':
            n=1 if task['track'] in ('ts_repair','shipping','review') else 3 if task['track']=='3d' else 9
            require(len(g['runs'])==n and not g['warnings'] and
                not any(r['network'] or r['issues'] or r['errors'] for r in g['runs']),k)
        for r in g.get('runs',[]):
            runs+=1
            frames+=checks.verify_frames(r['frames'],folder/'frames')
        decisions[k]=dict(track=task['track'],prompt=answer['prompt'],answer=entry['submission'],grade=digest(g),
            passed=g['passed'],reason=g['reason'],finish=answer['finish'],tokens=answer['tokens'])
    for suffix in ['.answer.json','.grade.json']:
        require({p.name.removesuffix(suffix) for p in folder.glob('*'+suffix)}==set(decisions),'unexpected submissions')
    counts=Counter(d['track'] for d in decisions.values())
    passed=Counter(d['track'] for d in decisions.values() if d['passed'])
    total=dict(passed=sum(passed.values()),total=len(decisions),tracks={k:[passed[k],v] for k,v in counts.items()})
    return dict(model=read(ROOT/'reports/v4_gpu_cache.json')[0]['repo'],config=meta['config'],device=meta['device'],
        receipt=filehash(DATA/RECEIPT),first_pass=False,decisions=decisions,total=total,requested=len(tasks),
        missing=missed,observations=dict(runs=runs,frames=frames),reason='hardware time limit',training=False)


if __name__=='__main__':put(REPORT/'retry.json',summary(Path(sys.argv[1])))
