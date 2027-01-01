"""Score triage only. Neither a positive signal nor its absence is a review verdict."""
from pathlib import Path
import sys, json, collections
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'runtime')]
from v4_review_head import examples
from v4_quality import fingerprint
from review_checks import signals

def main():
    rows,_=examples()
    ref=ROOT/'reports/v4_review_head.json'
    classifier={r['id']:r for r in json.loads(ref.read_text())['heldout']}
    details=[]
    scores={}
    for split in ['valid','b50','sab60']:
        filtered=[r for r in rows if r['split']==split]
        suite=[]
        for r in filtered:
            if split!='valid' and classifier[r['id']]['defect']!=bool(r['y']):raise ValueError('Mismatched label')
            notes=signals(r['code'])
            case=dict(id=r['id'],defect=bool(r['y']),signals=[(x['code'],x['line']) for x in notes])
            if split!='valid':case['classifier']=classifier[r['id']]['margin']>0
            suite.append(case)
        def metrics(pred):
            bugs=[r for r in suite if r['defect']]
            clean=[r for r in suite if not r['defect']]
            return dict(detected=sum(bool(pred(r)) for r in bugs),bugs=len(bugs),
                        false_alarms=sum(bool(pred(r)) for r in clean),clean=len(clean))
        scores[split]=dict(source=metrics(lambda r:r['signals']))
        if split!='valid':
            scores[split].update(classifier=metrics(lambda r:r['classifier']),
                combined=metrics(lambda r:r['signals'] or r['classifier']))
        details.extend(suite)
        print(split,scores[split],flush=True)
    result=dict(scores=scores,cases=details,source=fingerprint(ROOT/'runtime/review_checks.py'),classifier=fingerprint(ref),
                limitation='Binary triage, excluding 10 escalation cases. Heuristics are review suggestions. No repair or verdict score.')
    (ROOT/'reports/v4_review_screen.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
