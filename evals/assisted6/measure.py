"""Apply the original isolated graders. No feedback from these grades goes to the model."""
from collections import Counter
import sys
import time
from revise import OUT, RAW, BRIEFS, ROOT, CAP, plan, put, read, rows, digest, filehash, sha, require
import score6, release6

PANEL=rows(BRIEFS)


def measure(grade=False):
    spec=read(OUT/'plan.json')
    require(spec==plan(),'input or decoder drift')
    release6.setup()
    fresh=read(ROOT/'reports/round6/fresh.json')
    release6.outcome(fresh)
    old=read(ROOT/'reports/round6/advisory.json')['records']
    oracle=read(BRIEFS.with_name('private.json')) if grade else {}
    decisions={}
    cutoff=time.monotonic()+2100
    for t in PANEL:
        k=t['id']
        previous=fresh['decisions'][k]
        item=spec['inputs'][k]
        require(item['draft']==previous['answer'] and item['task']==digest(t),'draft drift')
        revised=bool(item['issues'])
        if not revised:
            decisions[k]=dict(revised=False,passed=previous['passed'],reason=previous['reason'],answer=item['draft'])
            continue
        src=OUT/(k+'.answer.json')
        while grade and not src.exists() and time.monotonic()<cutoff:
            time.sleep(2)
        a=read(src)
        require(a['request']==digest(item) and a['id']==k and a['response']==sha(a['text'].encode())
                and 0<=a['tokens']<=CAP and a['finish'] in ('stop','length'),k+' submission')
        dst=OUT/(k+'.grade.json')
        if grade and not dst.exists():
            verdict=score6.judge(t,a['text'],oracle[k],OUT,True)
            put(dst,dict(id=k,answer=digest(a),grade=verdict))
        entry=read(dst)
        g=entry['grade']
        require(entry['id']==k and entry['answer']==digest(a),k+' binding')
        expected=dict(rust_build='cargo_test',rust_repair='cargo_test',wasm32='native_test_and_wasm_export').get(t['track'],'behavior_verified')
        require(g['passed'] is (g['reason']==expected),k+' outcome')
        if g['passed'] and expected=='behavior_verified':
            n=1 if t['track'] in ('review','shipping','ts_repair') else 3 if t['track']=='3d' else 9
            require(len(g['runs'])==n and not g['warnings'] and
                    all(not (x['issues'] or x['errors'] or x['network']) for x in g['runs']),k+' browser')
        frames=sum(score6.checks.verify_frames(r['frames'],OUT/'frames') for r in g.get('runs',[]))
        decisions[k]=dict(revised=True,initial_alert=bool(old[k]['issues']),passed=g['passed'],
                          reason=g['reason'],answer=digest(a),grade=digest(g),frames=frames)
        print(k,g['passed'],g['reason'].splitlines()[0][:95],flush=True)
    done=read(OUT/'done.json')
    updates={k for k,d in decisions.items() if d['revised']}
    require(done['plan']==digest(spec) and done['count']==len(updates),'completion')
    for ext in ('.answer.json','.grade.json'):
        require({p.name.removesuffix(ext) for p in OUT.glob('*'+ext)}==updates,'unexpected submission')
    def counts(items):
        before=after=early=edits=lost=0
        for t in items:
            k=t['id']
            d=decisions[k]
            passed=fresh['decisions'][k]['passed']
            before+=passed
            edits+=d['revised']
            after+=d['passed']
            early+=d['passed'] if d.get('initial_alert') else passed
            lost+=passed and not d['passed']
        return dict(total=len(items),before=before,edits=edits,after=after,regressions=lost,
                    restricted_to_original_alerts=early)
    result=dict(training=False,first_pass=False,post_hoc=True,protocol=digest(spec),
                release=filehash(release6.CURRENT),run=done,total=counts(PANEL),
                primary=counts(PANEL[:32]),project=counts(PANEL[32:]),
                tracks={track:counts([t for t in PANEL if t['track']==track]) for track in sorted({t['track'] for t in PANEL})},
                decisions=decisions)
    dst=OUT/'scores.json'
    if grade and not dst.exists():put(dst,result)
    require(result==read(dst),'score drift')
    print(result['total'],result['tracks'])


if __name__=='__main__':
    measure(sys.argv[1:]==['--grade'])
