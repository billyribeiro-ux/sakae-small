"""Immutable V4 successor. Package verification and first-pass authorization are separate."""
from shared import *
import argparse
from collections import Counter
import re
from integrate import BANK,COUNTS,ready
from rehearsal import verify_runs,verify_tiny
from generate import settings
from seal5 import LOCK,structural
from bindings5 import proof

CURRENT=ROOT/'data/sakae_mini_v4_current.json'
LAUNCHER=ROOT/'runpod_v4_round5_pipeline.sh'
SEALED='2596aae3496ab0e8075fd4ffa6776d3e6d8c82924b17e07d7fd72677bdc9f86f'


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


def state():
    require(filehash(LOCK)==SEALED,'benchmark seal changed')
    lock=read(LOCK)
    require(lock['checks']['count']==76 and lock['panel']==digest(structural()) and
            all(filehash(ROOT/k)==h for k,h in lock['files'].items()),'sealed inputs changed')
    verify_runs(read(REPORT/'runs.json'))
    verify_tiny()
    proof(read(REPORT/'wasm.json'))
    from reload5 import verify as check_reload
    check_reload(read(REPORT/'reload.json'))
    lessons=read(REPORT/'lessons.json')
    require(lessons['receipt']==filehash(DATA/RECEIPT) and lessons['production']['interactions']==50 and
            lessons['supervised']=={t['id']:digest(t) for t in rows(ADD/'sft_additions.jsonl')} and
            lessons['preferences']=={t['id']:digest(t) for t in rows(ADD/'dpo_additions.jsonl')},'lesson coverage')
    items=ready.manifest(DATA)
    require(items==lock['manifest'],'corpus differs from pre-run lock')
    files=[LAUNCHER,LOCK,ROOT/'reports/v4_gpu_cache.json',ROOT/'toolchains/v4/release.json',
           *[ADD/k for k in ('sft_additions.jsonl','dpo_additions.jsonl','verification.json')],
           *[HERE/(k+'.py') for k in ('release5','host5','integrate','rehearsal','tiny5','lessons5','bindings5',
                                     'memory5','repair_tests','reload5')],HERE/'bindings5.cjs',
           *[REPORT/(k+'.json') for k in ('tokens','runs','tiny','lessons','wasm','repairs','reload','fresh','retry')]]
    require(not any(p.is_symlink() for p in files),'linked release input')
    passed=outcome(read(REPORT/'fresh.json'))
    return dict(version=5,data=str(DATA.relative_to(ROOT)),launcher=LAUNCHER.name,counts=COUNTS,
                previous=filehash(ROOT/'toolchains/v4/release.json'),receipt=filehash(DATA/RECEIPT),
                files={str(p.relative_to(ROOT)):filehash(p) for p in files},corpus=items,first_pass_met=passed)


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
    import evidence5
    evidence5.verify()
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
        print('V4 Round 5 verified',d['counts'],'first-pass criterion met',d['first_pass_met'])


if __name__=='__main__':
    try:main()
    except (OSError,ValueError,KeyError,TypeError) as exc:
        raise SystemExit(str(exc)) from exc
