"""Complete paired replay on the same initial 64 answers. No chaining revisions."""
import sys
import confirm7 as prior
import feedback7 as proposed
from local7 import ROOT,read,put,require,filehash,digest,Path

fix=prior.fix
fix.OUT=ROOT/'reports/candidate7/paired'
fix.retry7=proposed
def plan():
    return dict(prior.plan(),driver=filehash(Path(__file__)),prior_policy=filehash(Path(prior.policy7.__file__)))
fix.plan=plan

if __name__=='__main__':
    live=sys.argv[1:]==['--run']
    previous=read(prior.BASE/'retries/plan.json')
    current=plan()
    require(previous['initial']==current['initial'] and current['seed']==previous['seed'] and
            previous['inputs'].keys()==current['inputs'].keys() and
            all(previous['inputs'][k]['original']==v['original'] and previous['inputs'][k]['grade']==v['grade']
                and bool(previous['inputs'][k]['retry'])==bool(v['retry']) for k,v in current['inputs'].items()),
             'Unpaired test')
    if live:fix.generate()
    fix.score(live)
