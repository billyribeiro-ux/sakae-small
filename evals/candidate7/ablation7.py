"""Grade prospective ownership runs against the exact plan recorded by compare7.
The original generator changed fix.plan but the prospective scorer looks up its own
module-level plan. Route both names to the same function before invoking the scorer.
"""
import sys
import compare7 as experiment
from local7 import read,require

if __name__=='__main__':
    if sys.argv[1]!='stress' or sys.argv[2:] not in ([],['--grade'],['--run']):
        raise SystemExit('Expected stress [--grade|--run]')
    experiment.trial.plan=experiment.plan
    trial=experiment.trial
    if '--run' in sys.argv:experiment.fix.generate()
    spec=experiment.plan()
    require(spec==read(experiment.fix.OUT/'plan.json'),'plan binding')
    baseline=read(experiment.orig/'plan.json')
    require(all(spec[k]==baseline[k] for k in ['seed','temperature','top_k','top_p','cap','initial','image']),'protocol changed')
    changed=[]
    for k,entry in baseline['inputs'].items():
        current=spec['inputs'][k]
        require(current['original']==entry['original'] and current['grade']==entry['grade'],'changed draft')
        if current['retry']!=entry['retry']:changed.append(k)
    require(set(changed)=={f'stress-build-{i}' for i in range(8)},'changed the wrong arm')
    trial.score(len(sys.argv)==3)
