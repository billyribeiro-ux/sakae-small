"""Repeat both retained experiments on their initial answers with identical seeds."""
import sys
import local7 as fix
import ownership7
from local7 import ROOT,read,require,filehash,Path
BASE=ROOT/'reports/candidate7'
if sys.argv[1]=='stress':
    import prospective7 as trial
    orig=BASE/'prospective/retries'
    scorer=trial.score
elif sys.argv[1]=='paired':
    import replay7 as trial
    orig=BASE/'paired'
    scorer=fix.score
else:raise ValueError('Expected stress or paired')
fix.OUT=BASE/('ownership-'+sys.argv[1])
fix.retry7=ownership7
old_plan=fix.plan
def plan():
    return dict(old_plan(),comparison=filehash(Path(__file__)),ownership=filehash(Path(ownership7.__file__)),
                feedback=filehash(Path(ownership7.feedback7.__file__)))
fix.plan=plan
if __name__=='__main__':
    live=sys.argv[2:]==['--run']
    previous=read(orig/'plan.json')
    current=plan()
    require(previous['initial']==current['initial'] and current['seed']==previous['seed'] and
            previous['inputs'].keys()==current['inputs'].keys(),'unpaired')
    changed=0
    for k,v in current['inputs'].items():
        before=previous['inputs'][k]
        require(before['original']==v['original'] and before['grade']==v['grade'] and
                bool(before['retry'])==bool(v['retry']),'source drift')
        if v!=before:
            require('build' in k and 'argument list' in v['retry']['repair_input'],'unexpected change')
            changed+=1
    print('Changed build prompts',changed,flush=True)
    require(changed>0,'no intervention')
    if live:fix.generate()
    scorer(live)
