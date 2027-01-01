"""Immutable V4 successor. Package verification and first-pass authorization are separate."""
from base6 import *
import argparse
from collections import Counter
import re
from integrate6 import BANK,COUNTS,ready
from rehearsal6 import verify_runs,verify_tiny
from decode6 import settings
from seal6 import LOCK,structural
from bindings6 import proof

CURRENT=ROOT/'data/sakae_mini_v4_round6.json'
LAUNCHER=ROOT/'runpod_v4_round6_pipeline.sh'
SEALED='8a3092a10b012237e36d01146e294106012033da6446102d5c57cb750f9e5f66'


def paths(data,bank):
    require(data.absolute()==DATA and bank.absolute()==DATA/BANK and not data.is_symlink()
            and not bank.is_symlink(),'wrong training data or bank')


def outcome(doc):
    tasks=structural()
    model=read(ROOT/'reports/v4_gpu_cache.json')[0]
    require(doc['model']==model['repo'] and doc['config']==settings('fresh') and doc['first_pass'] is True and
            doc['training'] is False and doc['controls']==76 and doc['receipt']==filehash(DATA/RECEIPT),
            'wrong model, panel, controls, settings or corpus')
    results=doc['decisions']
    require(set(results)=={t['id'] for t in tasks},'missing or unexpected decision')
    for key in ('answer','grade','prompt'):
        values=[g[key] for g in results.values()]
        require(all(re.fullmatch('[0-9a-f]{64}',v) for v in values),'bad digest')
        if key!='grade':require(len(set(values))==len(tasks),'duplicate '+key)
    for t in tasks:
        k=t['id']
        g=results[k]
        expected={'rust_build':'cargo_test','rust_repair':'cargo_test','agent':'correct_action',
                  'wasm32':'native_test_and_wasm_export'}.get(t['track'],'behavior_verified')
        require(g['passed'] is (g['reason']==expected) and t['track']==g['track'] and
                g['finish'] in ('stop','length') and type(g['tokens']) is int and
                0<g['tokens']<=doc['config']['cap'],k+' inconsistent verdict')
    for name,group in [('primary',tasks[:32]),('project',tasks[32:]),('total',tasks)]:
        counts=Counter(t['track'] for t in group)
        passed=Counter(t['track'] for t in group if results[t['id']]['passed'])
        actual=dict(passed=sum(passed.values()),total=len(group),tracks={k:[passed[k],n] for k,n in counts.items()})
        require(actual==doc[name],name+' totals')
    complete=all(g['passed'] for g in results.values())
    require(doc['passed'] is complete,'false first-pass claim')
    return complete


def setup():
    require(filehash(LOCK)==SEALED,'benchmark seal changed')
    lock=read(LOCK)
    require(lock['checks']['count']==76 and lock['panel']==digest(structural()) and
            all(filehash(ROOT/k)==h for k,h in lock['files'].items()),'sealed inputs changed')
    previous=HERE/'initial/lock.json'
    require(filehash(previous)==filehash(HERE/'initial-lock.json')==
            '9048205cb50b6f44c6486f6278c29b3e3af01b66fcc18eae08f55e69b64d3ee1','initial seal changed')
    old=read(previous)
    changed={'evals/round6/'+s for s in ('gpu6.py','pod6.py','remote6.sh')}
    require({k for k in lock if lock[k]!=old[k]}=={'files'} and set(old)==set(lock) and
            old['files'].keys()==lock['files'].keys() and
            {k for k,v in lock['files'].items() if old['files'][k]!=v}==changed and
            all(filehash(HERE/'initial'/Path(k).name)==old['files'][k] for k in changed),'setup affected benchmark')
    for name in ('fresh','retry'):
        hashes=read(REPORT/'prompts.json')[name]['hashes']
        require(len(hashes)==len(set(hashes))==len(panel(name)) and
                hashes==read(REPORT/'initial-prompts.json')[name]['hashes'],'changed requests')
    return lock


def state():
    lock=setup()
    verify_runs(read(REPORT/'runs.json'))
    verify_tiny()
    proof(read(REPORT/'wasm.json'))
    lessons=read(REPORT/'lessons.json')
    require(lessons['receipt']==filehash(DATA/RECEIPT) and lessons['production']['interactions']==35 and
            lessons['supervised']=={t['id']:digest(t) for t in rows(ADD/'sft_additions.jsonl')} and
            len(lessons['checks'])==6,'lesson coverage')
    from repairs6 import candidates
    repairs=read(REPORT/'repairs.json')
    require(repairs['authored'] and not repairs['model_score'] and not repairs['training_examples'] and
            len(repairs['repairs'])==23 and all(repairs['repairs'][t['id']]['sha256']==filehash(p)
            for t,_,p,_ in candidates()),'unverified repair')
    items=ready.manifest(DATA)
    require(items==lock['manifest'],'corpus differs from pre-run lock')
    for prefix in ['', 'initial-']:
        h=read(REPORT/(prefix+'hardware.json'))
        require(h['terminated'] is True and h['secure'] is True and h['training'] is False,'hardware evidence')
    fresh=read(REPORT/'fresh.json')
    passed=outcome(fresh)
    for name in ('fresh','retry'):
        doc=read(REPORT/(name+'.json'))
        require(doc['config']==settings(name) and doc['device']==read(REPORT/'hardware.json')['gpu']
                and doc['first_pass'] is (name=='fresh') and doc['training'] is False
                and (name=='retry' or not doc.get('missing')),'unaligned inference')
        expected=dict(zip([t['id'] for t in panel(name)],read(REPORT/'prompts.json')[name]['hashes'],strict=True))
        missing=doc.get('missing',[])
        require(set(doc['decisions'])==set(expected)-set(missing) and set(missing)<=set(expected) and
                all(g['prompt']==expected[k] for k,g in doc['decisions'].items()),'changed inputs')
    import resume6
    local=read(REPORT/'local-replay.json')
    require(local['config']==resume6.config() and local['total']==2 and
            set(local['decisions'])==set(read(REPORT/'retry.json')['missing']) and
            local['passed']==sum(g['passed'] for g in local['decisions'].values()),'local replay')
    parent=ROOT/'data/sakae_mini_v4_current.json'
    require(read(parent)['receipt']==filehash(PARENT/RECEIPT),'parent changed')
    from bindings6 import check_crossings
    from probe6 import verify as verify_probe
    check_crossings(read(REPORT/'crossings.json'))
    verify_probe(read(REPORT/'prospective-probe.json'))
    files=[LAUNCHER,parent,ROOT/'tests/test_google_rigor_suite.py',
           *[p for p in (ROOT/'runtime/v4_round6').iterdir() if p.suffix in ('.py','.cjs')],
           *[p for p in (HERE/'followup').iterdir() if p.suffix!='.json' and p.is_file()],
           *[p for p in (HERE/'pairs').glob('*.html')],ROOT/'reports/v4_gpu_cache.json',ROOT/'toolchains/v4/release.json',PREV/'studies5.py',
           *[ADD/k for k in ('sft_additions.jsonl','verification.json')],
           *[p for p in HERE.rglob('*') if p.is_file() and p.suffix in ('.py','.sh','.json','.cjs','.jsonl')
             and 'repairs' not in p.parts],
           *[p for _,_,p,_ in candidates()],
           *[REPORT/(k+'.json') for k in ('tokens','runs','tiny','lessons','wasm','repairs','fresh','retry',
                       'initial-hardware','initial-prompts','hardware','prompts','overlap','followup',
                       'local-replay','crossings','scroll','prospective-probe','diagnostic-review','advisory','compatibility','coverage')]]
    require(not any(p.is_symlink() for p in files),'linked release input')
    return dict(version=6,data=str(DATA.relative_to(ROOT)),launcher=LAUNCHER.name,counts=COUNTS,
                previous=filehash(parent),receipt=filehash(DATA/RECEIPT),
                files={str(p.relative_to(ROOT)):filehash(p) for p in sorted(files)},corpus=items,first_pass_met=passed)


def verify():
    current=read(CURRENT)
    require(not CURRENT.is_symlink() and current==state(),'release mismatch')
    return current


def gate():
    current=verify()
    scores=read(REPORT/'fresh.json')
    require(current['first_pass_met'] is True and outcome(scores),
            f"Training blocked. First pass {scores['primary']['passed']}/32 primary and "
            f"{scores['project']['passed']}/6 project. All 38 required.")
    # A passing summary must also survive replay from raw, hash-bound evidence.
    import evidence6
    evidence6.verify()
    print('First-pass criterion satisfied. Host smoke still required.')


def main():
    parser=argparse.ArgumentParser()
    subs=parser.add_subparsers(dest='op',required=True)
    for mode in ('seal','gate'):subs.add_parser(mode)
    v=subs.add_parser('verify')
    v.add_argument('data',type=Path)
    v.add_argument('bank',type=Path)
    args=parser.parse_args()
    if args.op=='gate':gate()
    else:
        if args.op=='seal':
            put(CURRENT,state())
        else:paths(args.data,args.bank)
        d=verify()
        print('V4 Round 6 verified',d['counts'],'first-pass criterion met',d['first_pass_met'])


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise SystemExit(str(exc)) from exc
