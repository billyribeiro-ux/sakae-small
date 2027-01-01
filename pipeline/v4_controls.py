"""Grade all regenerated controls without rewriting frozen benchmark inputs."""
from pathlib import Path
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'evals'))
import build_sakae_bench_200 as b
import build_sakae_stack_100_v4 as s
from sakae_bench_200_grader import grade_task
from sakae_stack_100_grader import grade_v4_task


def main():
    tasks=b.build_track1_rust_wasm()+b.build_track2_svelte_sk35()+b.build_track3_agentic()+b.build_track4_auditor()
    items=[(t,t.pop("gold_reference"),t.pop("negative_control")) for t in tasks]
    report={}
    for suite,lock,grade,triples in [('sakae_bench_200_v1','SAKAE_BENCH_200_LOCK',grade_task,items),
                                    ('sakae_stack_100_v4','SAKAE_STACK_100_V4_LOCK',grade_v4_task,s.build_tasks())]:
        root=ROOT/'evals/benchmarks'
        frozen=(root/(suite+'.jsonl')).read_bytes()
        sha=hashlib.sha256(frozen).hexdigest()
        if sha!=json.loads((root/(lock+'.json')).read_text())['sha256']:
            raise ValueError(suite+' lock mismatch')
        if list(map(json.loads,frozen.splitlines()))!=[x[0] for x in triples]:
            raise ValueError(suite+' regeneration mismatch')
        bad=[]
        for i,(task,gold,negative) in enumerate(triples):
            for accepted,x in [(True,gold),(False,negative)]:
                result=grade(x,task)
                if result['passed']!=accepted:
                    bad.append([task['id'],accepted,result])
                    print(str(bad[-1])[:250],flush=True)
            if i%25==24:
                print(suite,i+1,flush=True)
        report[suite]={'sha256':sha,'pairs':len(triples),'failures':bad}
    (ROOT/'reports/v4_controls.json').write_text(json.dumps(report,indent=2)+'\n')
    return int(any(row['failures'] for row in report.values()))


if __name__=='__main__':
    raise SystemExit(main())
