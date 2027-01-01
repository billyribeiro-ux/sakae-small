"""Seal the runner and check task identities. Held-out answers remain separate from tuning."""
from experiment import *
from collections import Counter
from checks import fixtures, GROUPS, verify_frames
from replay import choose,MODES
from v4_firstpass_gate import TRACKS

LOCK=HERE/'lock.json'
CORPUS=ROOT/'data/sakae_mini_v4_ready'
RULE=('Choose the highest corrected historical score. Break ties by fewer capped completions then fewer tokens. '
      'Only public briefs and tool definitions are sent, with no examples, retries, system prompt, context or fixes. '
      'Require 32/32 primary plus 6/6 project-format passes. Never substitute stack-assisted results.')


def control_checks(base):
    tasks=rows(HERE/'briefs.jsonl')
    oracles=read(HERE/'private.json')
    expected={(t['id'],ok):sha(src.encode()) for t in tasks for ok,src in
              zip([True,False],fixtures(t,oracles[t['id']]),strict=True)}
    actual={}
    folder=base/'controls'
    frame_count=0
    for group in GROUPS:
        for obs in read(folder/(group+'.json')):
            key=(obs['id'],obs['expected'])
            require(key not in actual and obs['expected'] is obs['grade']['passed'],'bad control '+str(key))
            actual[key]=obs['source']
            for r in obs['grade'].get('runs',[]):
                frame_count+=verify_frames(r['frames'],folder/str(obs['expected'])/'frames')
    require(actual==expected and len(actual)==76,'mismatched controls')
    return frame_count


def all_files():
    paths=[HERE/name for name in [
        'experiment.py','v4_inference.py','v4_reasoning.py','cases.py','briefs.jsonl','private.json',
        'rust_worker.py','web.cjs','checks.py','visual_controls.py','screen.py','development.py','native.py',
        'replay.py','protocol.py','fresh.py','decision.py']]
    paths+=[PREVIOUS/x for x in ['judge.py','decode.py','lock.json','briefs.jsonl','private.json']]
    paths+=[CORPUS/f for f in ['sft_train.jsonl','sft_valid.jsonl','rlvr_v4_prompts.jsonl','dpo_v4_train.jsonl','V4_APEX_CORPUS_RECEIPT.json']]
    paths+=[ROOT/f for f in [
        'pipeline/v4_firstpass_gate.py','pipeline/v4_local_smoke.py','pipeline/v4_smoke_relay.py','pipeline/v4_similarity.py',
        'reports/v4_gpu_cache.json','reports/v4_rust_coverage.json','toolchains/v4/release.json','toolchains/v4/macos-py313.lock',
        'evals/firstpass/score.py','evals/firstpass/report.py','evals/firstpass/visual.py','evals/firstpass/seal.py',
        'evals/stackprobe/probe.py','evals/sakae_bench_200_grader.py','reports/round4/overlap.json',
        'reports/round4/selection.json','reports/round3/evidence.json','data/sakae_mini_v4_round3_candidate/practice.jsonl']]
    return {str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in paths}


def state(base):
    tasks=rows(HERE/'briefs.jsonl')
    overlap=read(RESULTS/'overlap.json')
    require(overlap['panel']==digest(tasks) and max(overlap[x] for x in ('prior','practice','highest'))<.8,'overlap check')
    require(len(tasks)==len({t['id'] for t in tasks})==len({t['prompt'] for t in tasks})==38,'coverage')
    require(Counter(t['track'] for t in tasks[:32])==TRACKS,'primary tracks')
    require(Counter(t['track'] for t in tasks[32:])=={'3d':1,'svelte':1,'motion':1,'layout':1,'review':2},'project')
    require(not set(PILOT)&{t['id'] for t in tasks},'pilot reuse')
    selection=choose(base)
    require(selection==read(RESULTS/'selection.json') and selection['choice'] in MODES,'selection')
    return dict(files=all_files(),choice=selection['choice'],seed=SEED,rule=RULE,
                tasks=digest(tasks),control_hashes={g:sha((base/'controls'/(g+'.json')).read_bytes()) for g in GROUPS})


def verify(base):
    record=read(LOCK)
    require(record==state(base),'sealed inputs changed')
    return record


if __name__=='__main__':
    base=Path(sys.argv[1])
    print('control frames',control_checks(base))
    if '--controls' not in sys.argv:
        require(not (base/'fresh').exists(),'panel already opened')
        put(LOCK,state(base))
        print('sealed',verify(base)['choice'])

