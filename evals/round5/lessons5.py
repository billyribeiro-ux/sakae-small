"""Replay the exact added demonstrations and the before/after controls of each review pair."""
from shared import *
import checks
import systems
import showcase
import candidate


def production(base):
    d=base/'renders'
    doc=read(d/'production.json')
    mods=[PREV/'showcase'/(k+'.svelte') for k in showcase.ART]+sorted((HERE/'repairs').glob('*.svelte'))
    items={p.stem:filehash(p) for p in mods}
    require(len(items)==len(doc['files'])==10 and items=={r['id']:r['sha256'] for r in doc['files']},'routes')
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
    return dict(routes=10,interactions=len(doc['runs']),frames=100,sha256=filehash(d/'production.json'))


def summary(base):
    directory=base/'lessons'
    extras=[systems.verify(directory,k) for k in systems.UNITS]+[showcase.verify(directory,k) for k in showcase.ART]
    pairs=[r[1] for r in candidate.exercises()]
    audits=candidate.pair_checks(directory)
    sys.path.insert(0,str(PREV.parent/'round3'))
    import stage
    previous,proof=stage.inspect(directory)
    allrows=previous+extras
    require(len(allrows)==31 and allrows==rows(ADD/'sft_additions.jsonl')==rows(DATA/'sft_train.jsonl')[-31:],'SFT drift')
    require(len(pairs)==len(audits)==16 and pairs==rows(ADD/'dpo_additions.jsonl')==rows(DATA/'dpo_v4_train.jsonl')[-16:],'DPO drift')
    return dict(receipt=filehash(DATA/RECEIPT),supervised={t['id']:digest(t) for t in allrows},
                preferences={t['id']:digest(t) for t in pairs},checks=audits,previous=proof,
                files={str(p.relative_to(directory)):filehash(p) for p in sorted(directory.rglob('*.json'))},
                production=production(base))


if __name__=='__main__':
    result=summary(Path(sys.argv[1]))
    put(REPORT/'lessons.json',result)
    print(len(result['supervised']),len(result['checks']),result['production'])
