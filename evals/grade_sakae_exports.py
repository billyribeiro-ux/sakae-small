"""Score saved generations independently of inference. Compare only matched prompts."""
from compare_sakae_exports import ROOT,frozen
import collections, hashlib, json, math, sys
from pathlib import Path
import sakae_bench_200_grader as bench
import sakae_stack_100_grader as stack

def score(path):
    tests={t['id']:t for t in frozen()}
    scores=path.with_suffix('.grades')
    graded={(r['bits'],r['id']):r for r in map(json.loads,scores.open())} if scores.exists() else {}
    seen=set()
    with scores.open('a') as out:
        for row in map(json.loads,path.open()):
            t=tests[row['id']]
            key=row['bits'],row['id']
            if key in seen or row['track']!=t['track'] or row['bits'] not in (6,8) or row['cap']!=1024:
                raise ValueError(f'Duplicate generation or mismatched task {key}')
            seen.add(key)
            sha=hashlib.sha256(row['text'].encode()).hexdigest()
            if key in graded:
                if (graded[key]['response_sha256']!=sha or
                    any(graded[key][f]!=v for f,v in row.items() if f!='text')):
                    raise ValueError(f'Stale grade {key}')
                continue
            grade=stack.grade_v4_task if t['id'].startswith('v4s_') else bench.grade_task
            res=grade(row['text'],t)
            detail={k:v for k,v in row.items() if k!='text'}
            detail.update(response_sha256=sha,passed=res['passed'],reason=str(res.get('reason',''))[:150],
                          verdict=t.get('expected_verdict'),subtrack=t.get('subtrack'))
            graded[key]=detail
            print(json.dumps(detail),file=out,flush=True)
            if len(graded)%20==0:print('graded',len(graded),flush=True)
    if set(graded)!=seen:raise ValueError('Orphaned grades')
    pairs=[]
    for tid in tests:
        if all((b,tid) in graded for b in [6,8]):
            pair=[graded[b,tid] for b in (6,8)]
            if any(pair[0][k]!=pair[1][k] for k in ('prompt_hash','prompt_tokens','cap','track','batch')):
                raise ValueError('Unmatched pair '+tid)
            pairs.append(pair)
    def summary(items):
        diff=[int(b['passed'])-int(a['passed']) for a,b in items]
        n=diff.count(1)+diff.count(-1)
        p=min(1,2*sum(math.comb(n,k) for k in range(min(diff.count(1),diff.count(-1))+1))/(2**n))
        return dict(n=len(items),q6=sum(a['passed'] for a,b in items),q8=sum(b['passed'] for a,b in items),
                    q6_only=diff.count(-1),q8_only=diff.count(1),paired_exact_p=round(p,5))
    results={'method':'Greedy local MLX, per-task thinking flag, no server, 1024 token limit. Exact two-sided McNemar test, correlated templates.',
             'overall':summary(pairs)}
    for suite,prefix in [('stack100','v4s_'),('bench200','b200_')]:
        results[suite]=summary([p for p in pairs if p[0]['id'].startswith(prefix)])
    for track in sorted({p[0]['track'] for p in pairs}):
        results[track]=summary([p for p in pairs if p[0]['track']==track])
    for verdict in ['PASS','FAIL']:
        results['auditor_'+verdict]=summary([p for p in pairs if p[0]['verdict']==verdict])
    results['neither_at_cap']=summary([p for p in pairs if all(r['tokens']<r['cap'] for r in p)])
    families=collections.defaultdict(list)
    for a,b in pairs:
        families[a['track']+'/'+str(a['subtrack'])].append((a,b))
    breakdown={k:summary(v) for k,v in sorted(families.items())}
    counts=collections.Counter('q6' if d['q6']>d['q8'] else 'q8' if d['q8']>d['q6'] else 'tie' for d in breakdown.values())
    results['subtrack_wins']=dict(counts)
    for j,bits in enumerate((6,8)):
        items=[p[j] for p in pairs]
        times={r['batch']:r['elapsed_batch_s'] for r in items}
        results['q'+str(bits)]=dict(cap_hits=sum(r['tokens']>=r['cap'] for r in items),batch_seconds=round(sum(times.values()),2),
            total_generated_tokens=sum(r['tokens'] for r in items))
    print(json.dumps(results))
    if len(pairs)==300:
        results['subtracks']=breakdown
        results['failures']={}
        for index,bits in enumerate((6,8)):
            groups={}
            for track in sorted({p[index]['track'] for p in pairs}):
                records=[p[index] for p in pairs if p[index]['track']==track]
                failures=[r for r in records if not r['passed']]
                groups[track]=dict(n=len(failures),at_cap=sum(r['tokens']>=r['cap'] for r in failures),
                    reasons=dict(collections.Counter(r['reason'].split(':')[0].split(',')[0] for r in failures)))
            results['failures'][str(bits)]=groups
        results['pairs']=pairs
        results['inputs']={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [
            ROOT/'evals/benchmarks/sakae_bench_200_v1.jsonl',ROOT/'evals/benchmarks/sakae_stack_100_v4.jsonl',
            ROOT/'reports/v4_live_hashes.json',Path(bench.__file__),Path(stack.__file__),
            Path(__file__).resolve(),ROOT/'evals/compare_sakae_exports.py']}
        results['output_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        (ROOT/'reports/v4_live_comparison.json').write_text(json.dumps(results,indent=2)+'\n')

if __name__=='__main__':score(Path(sys.argv[1]))
