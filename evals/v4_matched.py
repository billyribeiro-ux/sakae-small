"""Offline comparison of paired, independently graded evaluation artifacts.

Usage: python evals/v4_matched.py [V4_DIRECTORY ASTRA_DIRECTORY]
Each directory contains results.jsonl and one response and evidence file per
task, <id>.txt and <id>.json. The evidence is supplied by the isolated grader
or blind reviewer. This utility never runs a completion, makes network requests
or certifies the origin or veracity of submitted records.
"""
from pathlib import Path
import collections,hashlib,json,sys
from compare_sakae_exports import ROOT,frozen
import run_20k_qwen_stress_replay as stress

def digest(data):
    return hashlib.sha256(data).hexdigest()
def signature(obj):
    return digest(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())

def tasks():
    cases=frozen()
    for name in ('v4_visual_holdouts','v4_transfer_holdouts'):
        cases.extend(map(json.loads,(ROOT/'evals/benchmarks'/(name+'.jsonl')).read_text().splitlines()))
    cases.extend(dict(id=k,messages=messages,tools=stress.TOOLS,track='stress_20k') for k,messages in stress.TESTS)
    specs={}
    for t in cases:
        tid=t['id']
        payload={'messages':t.get('messages') or [dict(role='user',content=t.get('prompt',''))],
                 'tools':t.get('tools',[])}
        specs[tid]=dict(track=t.get('track','visual'),prompt_sha256=signature(payload),
                        case_sha256=signature(t),checks=t.get('checks',[]),budget=8192)
    if len(cases)!=len(specs) or len(specs)!=315:raise ValueError('Evaluation coverage')
    return specs

def read(directory,role,specs):
    data={}
    identities=set()
    for row in map(json.loads,(directory/'results.jsonl').read_text().splitlines()):
        tid=row['id']
        if tid in data or tid not in specs:raise ValueError('Repeated or unexpected task '+tid)
        spec=specs[tid]
        if (row['model']!=role or not row['revision'] or type(row['tokens'])!=int
            or not 0<row['tokens']<=spec['budget'] or row['attempts']!=1
            or row['prompt_sha256']!=spec['prompt_sha256'] or row['budget']!=spec['budget']):
            raise ValueError('Unmatched response '+tid)
        identities.add(row['revision'])
        raw=(directory/(tid+'.txt')).read_bytes()
        evidence=(directory/(tid+'.json')).read_bytes()
        info=json.loads(evidence)
        if (not raw.strip() or row['evidence_sha256']!=digest(evidence)
            or digest(raw)!=info['response_sha256'] or info['case_sha256']!=spec['case_sha256']
            or not info['grader_revision'] or type(info['passed'])!=bool or not info['observations']):
            raise ValueError('Missing or stale evidence '+tid)
        if spec['checks']:
            if (info.get('blind_review') is not True or set(info['checks'])!=set(spec['checks'])
                or any(type(x)!=bool for x in info['checks'].values())
                or info['passed']!=all(info['checks'].values())):raise ValueError('Invalid blind review '+tid)
        data[tid]=info
    if len(identities)!=1 or set(data)!=set(specs):raise ValueError('Missing results or mixed model revisions')
    return data,identities.pop()

def compare(v4,astra,specs):
    left,a=read(v4,'sakae-mini-v4',specs)
    right,b=read(astra,'gpt-6.3-astra',specs)
    scores=collections.defaultdict(collections.Counter)
    losses=[]
    for k,s in specs.items():
        if left[k]['grader_revision']!=right[k]['grader_revision']:raise ValueError('Grader mismatch '+k)
        x,y=left[k]['passed'],right[k]['passed']
        if y and not x:losses.append(k)
        for key in ('overall',s['track']):
            scores[key].update(n=1,v4=int(x),astra=int(y),v4_only=int(x and not y),
                               astra_only=int(y and not x),both_failed=int(not x and not y))
    return dict(status='descriptive_matched_results',revisions=[a,b],scores=scores,
                v4_regressions=losses,manifest_sha256=signature(specs),
                limitations='Independent provenance and adequacy of the supplied observations require review. No general parity claim.')

if __name__=='__main__':
    specs=tasks()
    if len(sys.argv)==1:
        result=dict(status='unmeasured',manifest_sha256=signature(specs),tasks=specs)
    elif len(sys.argv)==3:result=compare(Path(sys.argv[1]),Path(sys.argv[2]),specs)
    else:raise SystemExit(__doc__)
    print(json.dumps(result,indent=2))
