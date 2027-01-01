"""Two fixed follow-up seeds on the failed bug-fix exercise. No change to grading."""
from pathlib import Path
import sys,time
import rust_prefix as probe
from rust_prefix import ROOT, read, put, require, filehash, digest

OUT=ROOT/'reports/rust-replication'
SEEDS=(20270111,20270112)
TASK=probe.cases()['bug_fix']
PILOT=probe.OUT/'scores.json'


def spec():
    return dict(protocol='paired follow-up on known bug fix only, without retries',seeds=list(SEEDS),
                pilot=filehash(PILOT),source=filehash(Path(__file__)),driver=filehash(Path(probe.__file__)),
                task=digest(TASK),temperature=.4,samples_per_arm=8,arms=probe.ARMS)


def main(op):
    if op=='--run':
        OUT.mkdir(exist_ok=False)
        put(OUT/'plan.json',spec())
    require(spec()==read(OUT/'plan.json'),'plan changed')
    probe.TASKS={'bug_fix':.4}
    probe.cases=lambda:{'bug_fix':TASK}
    rounds=[]
    for seed in SEEDS:
        probe.OUT=OUT/str(seed)
        probe.SEED=seed
        if op=='--run':
            probe.generate()
        else:
            deadline=time.monotonic()+900
            while op=='--grade' and not (probe.OUT/'plan.json').exists() and time.monotonic()<deadline:time.sleep(1)
            probe.measure(op=='--grade')
            rounds.append(read(probe.OUT/'scores.json')['results']['bug_fix'])
    if op=='--run':return
    pilot=read(PILOT)['results']['bug_fix']
    result=dict(plan=digest(spec()),pilot_seed=20270110)
    for arm in probe.ARMS:
        groups=[g[arm] for g in [pilot,*rounds]]
        result[arm]=dict(passed=[g['passed'] for g in groups],replication_passed=sum(g['passed'] for g in groups[1:]),
                         replication_total=16,overall_passed=sum(g['passed'] for g in groups),overall_total=24,
                         unique_answers=len({row['text'] for g in groups for row in g['items']}))
    if op=='--grade':put(OUT/'summary.json',result)
    require(result==read(OUT/'summary.json'),'replication drift')
    print(result)


if __name__=='__main__':
    main(sys.argv[1] if len(sys.argv)>1 else 'verify')
