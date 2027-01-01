"""Check public prompts against training, preferences, evaluations and earlier practice."""
from experiment import *
sys.path.insert(0,str(HERE.parent/'firstpass'))
from seal import audit
from v4_similarity import grams, question, targets


def scan():
    public=rows(HERE/'briefs.jsonl')
    private=read(HERE/'private.json')
    require(len(public)==len(private)==38 and {t['id'] for t in public}==set(private),'coverage')
    require(len({r['prompt'] for r in public})==38,'repeat')
    old=[r for study in ('firstpass','blind','stackprobe','round3')
         for r in rows(HERE.parent/study/'briefs.jsonl')]
    require(not set(private)&{r['id'] for r in old},'reused identifier')
    def maximum(others):
        b=[grams(x) for x in others]
        return max(len(x&y)/len(x|y) for x in map(lambda t:grams(t['prompt']),public) for y in b)
    examples=rows(ROOT/'data/sakae_mini_v4_round3_candidate/practice.jsonl')
    earlier=maximum(t['prompt'] for t in old)
    candidate=maximum(f(t) for t in examples for f in (question,targets))
    require(max(earlier,candidate)<.80,'prior similarity')
    for t in public:
        require(set(t)=={'prompt','id','track'}|({'tools'} if t['track']=='agent' else set()),'extra fields')
        h=private[t['id']]
        if 'test' in h:require(h['test'] not in t['prompt'],'test leakage')
        if 'good' in h and h.get('expected')!='PASS':require(h['good'] not in t['prompt'],'reference leakage')
    return audit(public)|dict(prior=earlier,practice=candidate,panel=digest(public))


if __name__=='__main__':
    result=scan()
    print(result['prior'],result['practice'],result['highest'],flush=True)
    put(RESULTS/'overlap.json',result)

