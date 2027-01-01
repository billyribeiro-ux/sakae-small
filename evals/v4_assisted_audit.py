"""Compare the same Q6 model at the same cap with independently computed triage hints."""
import sys,json,gzip
from pathlib import Path
from compare_sakae_exports import ROOT,frozen
sys.path[:0]=[str(ROOT/'runtime'),str(ROOT/'pipeline')]
from assisted_review import review_inputs,start,decode,signals,fingerprint
import sakae_bench_200_grader as bench
from v4_review_head import snippet
from v4_replay_mlx import sha

def score(t,text):
    grade=bench.grade_auditor_task(text,t)
    obj,err=bench.gsa.extract_auditor_json_object(text)
    if err or not isinstance(obj,dict):return dict(verdict='invalid',passed=False,unique=False)
    unique=False
    clean_after=None
    if obj.get('verdict')=='FAIL' and grade['passed']:
        src=snippet(t['prompt'])
        for p in obj['patches']:
            if (chr(96)+p['file']+chr(96) not in t['prompt'] or src.count(p['search'])!=1
                or p['search'].strip()==p['replace'].strip()):break
            src=src.replace(p['search'],p['replace'])
        else:
            unique=True
            clean_after=not signals(src)
    return dict(verdict=obj.get('verdict'),passed=grade['passed'],unique=unique,no_signal_after=clean_after)

def main(out):
    tasks=[t for t in frozen() if t['track']=='ship_auditor']
    assert len(tasks)==50
    model,tok=start(6)
    inputs=review_inputs(model,tok,[dict(id=r['id'],messages=r['messages']) for r in tasks])
    print('assisted',sum(r['flagged'] for r in inputs),flush=True)
    decode(model,tok,inputs,out,1024,False,10)
    current={r['id']:r for r in map(json.loads,out.read_text().splitlines())}
    old={r['id']:r for r in map(json.loads,gzip.decompress((ROOT/'exports/v4_comparison_generations_20261231.jsonl.gz').read_bytes()).splitlines()) if r['track']=='ship_auditor' and r['bits']==6}
    cases=[]
    assert len(current)==len(old)==50
    for t,s in zip(tasks,inputs,strict=True):
        k=t['id']
        assert (current[k]['prompt_hash']!=old[k]['prompt_hash'])==s['flagged']
        cases.append(dict(id=k,expected=t['expected_verdict'],hinted=s['flagged'],
            baseline=score(t,old[k]['text']),candidate=score(t,current[k]['text']),hash=sha(current[k]['text'].encode())))
    totals={}
    for stage in ['baseline','candidate']:
        fail=[r[stage] for r in cases if r['expected']=='FAIL']
        passed=[r[stage] for r in cases if r['expected']=='PASS']
        totals[stage]=dict(clean=sum(r['passed'] for r in passed),defects=sum(r['passed'] for r in fail),
            unique_edits=sum(r['unique'] for r in fail),no_signal_after=sum(bool(r['no_signal_after']) for r in fail),
            predicted_fail=sum(r['verdict']=='FAIL' for r in fail))
    print(totals,flush=True)
    (ROOT/'reports/v4_assisted_audit.json').write_text(json.dumps(dict(summary=totals,cases=cases,
        raw=fingerprint(out),limitations='Unique edits and cleared signals do not prove behavioral fixes. No generated patch was executed.'),indent=2)+'\n')
if __name__=='__main__':main(Path(sys.argv[1]))
