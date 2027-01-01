from prompts import *
sys.path.insert(0,str(HERE.parent/'candidate7'))
import integrate7 as prev
from seal6 import older
from v4_similarity import grams,targets,question
def sources():
    learn,prefer=delta()
    items=[dict(id=r['id']+tag,prompt=fn(r)) for r in learn+prefer
            for tag,fn in [('_question',question),('_visible',targets)]]
    rejected=[dict(id=r['id']+'_rejected',prompt=r['rejected'].split('</think>')[-1]) for r in prefer]
    prior=[x['prompt'] for group in ('firstpass','blind','stackprobe','round3','round4','round5','round6') for x in prev.rows(ROOT/'evals'/group/'briefs.jsonl')]
    for name in ('briefs','transfer'):
        prior.extend(x[-1] for x in read(ROOT/'reports/investigation7/pilot'/(name+'.json')))
    for d in ('round5/repairs','round6/repairs','round6/followup'):
        prior.extend(p.read_text() for p in (ROOT/'evals'/d).iterdir() if p.is_file())
    return items,rejected,prior
def check():
    items,rejected,prior=sources()
    return digest([items,rejected,prior,panel(),stamp(prev.NEW/prev.RECEIPT)])
if __name__=='__main__':
    older.DATA=prev.NEW
    items,rejected,prior=sources()
    scans=[older.audit(items+panel()),older.audit(rejected+panel())]
    more=[grams(s) for s in prior]
    candidates=[grams(r['prompt']) for r in items+rejected+panel()]
    high=max(len(a&b)/len(a|b) for a in more for b in candidates)
    need(high<.8,'history')
    print('Overlap',high,[x['highest'] for x in scans])
    save(REPORT/'overlap.json',dict(inputs=check(),scans=scans,history=high,count=len(prior)))

