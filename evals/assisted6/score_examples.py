"""Grade one answer per brief against the unchanged Round 6 tests, without selecting by score."""
import sys,time
from examples import OUT, RAW, BRIEFS, ROOT, CAP, plan, encode, put, read, rows, digest, filehash, sha, require
import score6, release6


def evaluate(live):
    spec=read(OUT/'plan.json')
    require(spec==plan(),'input drift')
    release6.setup()
    baseline=read(ROOT/'reports/round6/fresh.json')
    release6.outcome(baseline)
    if live:
        oracle=read(BRIEFS.with_name('private.json'))
        from mlx_lm.tokenizer_utils import load
        tok=load(RAW/'model')
    decisions={}
    deadline=time.monotonic()+2400
    def wait_for(path):
        while live and not path.exists() and time.monotonic()<deadline:time.sleep(2)
        return read(path)
    for t in rows(BRIEFS):
        k=t['id']
        item=spec['inputs'][k]
        a=wait_for(OUT/(k+'.answer.json'))
        require(a['request']==digest(item) and a['id']==k and a['response']==sha(a['text'].encode())
                and 0<=a['tokens']<=CAP and a['finish'] in ('stop','length'),k+' submission')
        dst=OUT/(k+'.grade.json')
        if live:
            prompt=encode(tok,item)
            require(a['prompt']==digest(prompt) and a['input_tokens']==len(prompt),'prompt')
            if not dst.exists():
                verdict=score6.judge(t,a['text'],oracle[k],OUT,True)
                put(dst,dict(id=k,answer=digest(a),grade=verdict))
        entry=read(dst)
        g=entry['grade']
        require(entry['id']==k and entry['answer']==digest(a),k+' binding')
        expected={'agent':'correct_action','rust_build':'cargo_test','rust_repair':'cargo_test',
                  'wasm32':'native_test_and_wasm_export'}.get(t['track'],'behavior_verified')
        require(g['passed'] is (g['reason']==expected),k+' outcome')
        if g['passed'] and expected=='behavior_verified':
            n=1 if t['track'] in ('review','shipping','ts_repair') else 3 if t['track']=='3d' else 9
            require(len(g['runs'])==n and not g['warnings'] and
                    all(not (x['issues'] or x['errors'] or x['network']) for x in g['runs']),k+' browser')
        frames=sum(score6.checks.verify_frames(r['frames'],OUT/'frames') for r in g.get('runs',[]))
        decisions[k]=dict(track=t['track'],before=baseline['decisions'][k]['passed'],example=item['example'],
                          passed=g['passed'],reason=g['reason'],answer=digest(a),grade=digest(g),frames=frames)
        print(k,g['passed'],g['reason'].splitlines()[0][:90],flush=True)
    done=wait_for(OUT/'done.json')
    require(done['plan']==digest(spec) and done['count']==len(decisions)==38,'completion')
    for ext in ('.answer.json','.grade.json'):
        require({p.name.removesuffix(ext) for p in OUT.glob('*'+ext)}==set(decisions),'unexpected submission')
    def counts(items):
        return dict(total=len(items),passed=sum(d['passed'] for d in items),
                    gained=sum(d['passed'] and not d['before'] for d in items),
                    lost=sum(d['before'] and not d['passed'] for d in items))
    all_rows=list(decisions.values())
    result=dict(training=False,first_pass=False,known_tasks=True,examples_per_task=1,attempts=1,
                release=filehash(release6.CURRENT),protocol=digest(spec),run=done,total=counts(all_rows),
                primary=counts(all_rows[:32]),project=counts(all_rows[32:]),
                tracks={track:counts([d for d in all_rows if d['track']==track])
                        for track in sorted({d['track'] for d in all_rows})},decisions=decisions)
    dst=OUT/'scores.json'
    if live and not dst.exists():put(dst,result)
    require(result==read(dst),'score drift')
    print(result['total'],result['tracks'])


if __name__=='__main__':
    evaluate(sys.argv[1:]==['--grade'])
