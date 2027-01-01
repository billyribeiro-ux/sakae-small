"""Recheck the exact six activated studies, their broken variants and the new Svelte routes."""
from base6 import *
import studies5
import checks

def production(base,followup=False):
    d=base/('extra-build' if followup else 'renders')
    doc=read(d/'production.json')
    mods=sorted((HERE/('followup' if followup else 'repairs')).glob('*.svelte'))
    items={p.stem:filehash(p) for p in mods}
    require(len(items)==len(doc['files'])==7 and items=={r['id']:r['sha256'] for r in doc['files']},'routes')
    require([r[0] for r in doc['steps']]==['svelte-kit','svelte-check','vp','vp'] and
            [r[1] for r in doc['steps'][-2:]]==['lint','build'],'build')
    required={(k,w) for k in items for w in [320,390,768,1280,1920]}
    for run in doc['runs']:
        k=run['id']
        w=run['width']
        required.remove((k,w))
        frames=run['frames']
        require(checks.verify_frames(frames,d)==2 and
                frames['before']['sha256']!=frames['after']['sha256'] and
                all(frames[f]['file']==f'{k}-{w}-{f}.png' for f in ['before','after'])
                and run['activated'] is True and run['serverRendered'] is True
                and min(run['size'][s] for s in ['width','height'])>=44,'invalid production interaction')
    require(not required,'missing route')
    return dict(routes=7,interactions=len(doc['runs']),frames=70,sha256=filehash(d/'production.json'))


def summary(base):
    samples=studies5.samples()
    require(len(samples)==6 and samples==rows(DATA/'sft_train.jsonl')[-6:]==rows(ADD/'sft_additions.jsonl'),'study coverage')
    records=studies5.review(base)
    require(len(records)==6,'incomplete retest')
    return dict(receipt=filehash(DATA/RECEIPT),supervised={r['id']:digest(r) for r in samples},
                production=production(base),checks=records)


if __name__=='__main__':put(REPORT/'lessons.json',summary(Path(sys.argv[1])))
