"""Recount full-file MLX attempts and optionally regrade every submission in offline workers."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'evals'),str(ROOT)]
from v4_host_smoke import acceptance, behavior_passed
from v4_rust_fixture import bug_task
from v4_rust_repair import UPLOAD
from v4_quality import fingerprint
import v4_smoke_relay as worker


def require(ok, reason):
    if not ok:raise ValueError('Local evidence: '+reason)


def locked_tokenizer(report, model):
    from importlib.metadata import version
    import v4_local_smoke as local
    from mlx_lm.tokenizer_utils import load
    pins=dict(line.split('==') for line in (ROOT/'toolchains/v4/macos-py313.lock').read_text().splitlines())
    require(all(version(name)==pin for name,pin in pins.items()),'installed dependency mismatch')
    require(report['versions']=={key:pins[key] for key in ('mlx','mlx-lm','transformers')},'recorded dependency mismatch')
    require(report['training'] is False and report['cuda_tested'] is False,'inference scope')
    pin=local.check_model(model)
    require((report['model'],report['snapshot'])==(pin['repo'],pin['snapshot']),'model revision')
    sources={'pipeline/v4_'+name+'.py' for name in ('local_smoke','rust_guidance','host_smoke','rust_repair','rust_fixture')}
    require(set(report['sources'])==sources|{'rlvr_grpo_v3.py'},'runner inventory')
    require(all(fingerprint(ROOT/name)==digest for name,digest in report['sources'].items()),'runner source drift')
    return load(model)


def recount(folder, image=None, model=None):
    report=json.loads((folder/'report.json').read_bytes())
    file=folder/'generations.jsonl'
    require(report['task']==UPLOAD and report['generations_sha256']==fingerprint(file),'run bytes')
    rows=list(map(json.loads,file.read_bytes().splitlines()))
    bank=ROOT/'data/sakae_mini_v4_ready/rlvr_v4_prompts.jsonl'
    require(report['bank']==fingerprint(bank),'prompt bank')
    task,=[item for item in map(json.loads,bank.read_bytes().splitlines()) if item['id']==UPLOAD]
    tokenizer=locked_tokenizer(report,model) if model else None
    scores={}
    unique={}
    seen=0
    attempts=[]
    if image:
        require(report['image']==image==json.loads((ROOT/'reports/v4_rust_coverage.json').read_bytes())['image'],
                'worker image')
        require(all(fingerprint(ROOT/name)==digest for name,digest in report['sources'].items()),'runner source drift')
    for kind,source in [('build',task),('bug_fix',bug_task(task))]:
        first=[r for r in rows if r['kind']==kind and r['attempt']==0]
        require(len(first)==8 and len({r['prompt_sha256'] for r in first})==1,'primary group')
        unique[kind]=len({r['text'] for r in first})
        indexes=list(range(8))
        groups=[]
        for attempt in (0,1):
            current=[r for r in rows if r['kind']==kind and r['attempt']==attempt]
            require([r['index'] for r in current]==indexes,'revision attribution')
            if not indexes:continue
            if model:
                from v4_local_smoke import prompts
                expected,tokens=prompts(tokenizer,source,first if attempt else None)
                require(expected==indexes and len(tokens)==len(current),'prompt count')
                require(all(worker.digest(t)==r['prompt_sha256'] for t,r in zip(tokens,current,strict=True)),
                        'prompt mismatch '+kind+' '+str(attempt))
            attempts.append(dict(kind=kind,attempt=attempt,temperature=.35 if attempt else (.55 if kind=='build' else .4),
                                 original_indexes=indexes,passed=[r['grade']['passed'] for r in current],
                                 response_hashes=[r['sha256'] for r in current]))
            require(all(0<r['tokens']<=(2560 if attempt else 2048) for r in current),'token budget')
            seen+=len(current)
            for row in current:
                data=worker.payload(source,row['text'])
                grade=row['grade']
                worker.valid_reply(grade)
                require(grade['id']==worker.digest(data),'draft mismatch')
                if image:
                    actual=worker.evaluate(image,data)
                    require(actual==grade,'compiler replay '+kind+' '+str(row['index']))
            groups.append(dict(original_indexes=indexes,passed=[r['grade']['passed'] for r in current]))
            indexes=[r['index'] for r in current if not r['grade']['passed']]
        scores[kind]=acceptance(groups[0],groups[1] if len(groups)>1 else None)
    require(attempts==report['attempts'],'attempt ledger')
    require(seen==len(rows) and scores==report['acceptance']
            and behavior_passed(scores)==report['behavior_passed'],'score mismatch')
    return dict(seed=report['seed'],acceptance=scores,unique_initial_files=unique,
                passed=behavior_passed(scores),submissions=seen,cargo_rechecks=seen if image else 0,
                verdicts=dict(Counter(r['grade']['reason'] for r in rows)),generations_sha256=fingerprint(file),
                worker=report['image'],guidance=report['sources']['pipeline/v4_rust_guidance.py'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--image',help='Regrade against the exact verified worker')
    parser.add_argument('--model',type=Path,help='Verify the macOS dependency lock and model files, then reconstruct every rendered prompt')
    args=parser.parse_args()
    result=recount(args.folder,args.image,args.model)
    if args.model:result['prompt_rechecks']=result['submissions']
    print(json.dumps(result,indent=2,sort_keys=True))

