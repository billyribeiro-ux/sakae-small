"""Separate fresh prompts from SFT, preferences, RL, frozen and stress inputs before decoding."""
from pathlib import Path
import json
import sys
from infer import HERE, ROOT, sha, inputs
from v4_similarity import grams, question, targets

FILES = ['briefs.jsonl','oracles.json','infer.py','web.cjs','score.py','rust_worker.py',
         'visual.py','references.py','controls.py','seal.py','make_cases.py']
DATA = ROOT/'data/sakae_mini_v4_ready'


def check_private_test(rows):
    private=json.loads((HERE/'oracles.json').read_bytes())
    if len(rows)!=32 or set(private)!={t['id'] for t in rows}:
        raise ValueError('Missing challenge')
    if any(set(t)-{'track','id','tools','prompt'} or 'tools' in t and t['track']!='agent' for t in rows):
        raise ValueError('Unexpected prompt metadata')
    for t in rows:
        key=t['id']
        check=private[key]
        if any(check.get(field,'') and isinstance(check[field],str)
               and check[field] in t['prompt'] for field in ('test','good')
               if field!='good' or check.get('expected')!='PASS'):
            raise ValueError('reference included in request '+key)


def audit(rows):
    candidates={t['id']:grams(t['prompt']) for t in rows}
    nearest={k:(0.,None) for k in candidates}
    counts={}
    def compare(key,items):
        counts[key]=0
        for i,s in enumerate(items):
            if not s:
                continue
            g=grams(s)
            for name,b in candidates.items():
                if key=='other_new' and rows[i]['id']==name:
                    continue
                if min(len(g),len(b))/max(len(g),len(b))<=nearest[name][0]:
                    continue
                h=len(g&b)
                value=h/(len(g)+len(b)-h)
                if value>nearest[name][0]:
                    nearest[name]=(value,key+'#'+str(i+1))
            counts[key]+=1
    compare('other_new',(t['prompt'] for t in rows))
    for f in ['sft_train','sft_valid','dpo_v4_train','rlvr_v4_prompts']:
        entries=list(map(json.loads,(DATA/(f+'.jsonl')).read_bytes().splitlines()))
        compare(f,(question(t) for t in entries))
        if f!='rlvr_v4_prompts':
            compare(f+'_targets',(targets(t) for t in entries))
        if f=='dpo_v4_train':
            compare('rejections',(t['rejected'] for t in entries))
    for key in ['frozen','open','long']:
        compare(key,(question(t) for t in inputs(key)))
    if any(p>=.8 for p,_ in nearest.values()):
        raise ValueError('near duplicate')
    return dict(counts=counts,highest=max(v[0] for v in nearest.values()),nearest=nearest)


def verify_controls(rows,folder):
    records=[]
    for name in ('rust','web'):
        records.extend(json.loads((folder/(name+'.json')).read_bytes()))
    keys={(r['id'],r['expected']) for r in records}
    if len(records)!=2*len(rows) or keys!={(r['id'],flag) for r in rows for flag in [True,False]}:
        raise ValueError('incomplete controls')
    if any(r['result']['passed'] is not r['expected'] for r in records):
        raise ValueError('control mismatch')
    if len({(r['id'],r['source']) for r in records})!=len(records):
        raise ValueError('repeated control input')
    return {k:sha((folder/(k+'.json')).read_bytes()) for k in ('rust','web')}


def state():
    files={name:sha((HERE/name).read_bytes()) for name in FILES}
    return dict(files=files,runner=files['infer.py'],briefs=files['briefs.jsonl'],
                release=sha((DATA/'V4_APEX_CORPUS_RECEIPT.json').read_bytes()),
                rule='one direct, greedy completion, no hints, retries, retrieval or edits. Every task must pass.',
                training=False)


def validate():
    record=json.loads((HERE/'lock.json').read_bytes())
    if record!={**state(),'overlap':record['overlap'],'controls':record['controls']}:
        raise RuntimeError('Challenge or scorer changed')
    return record


if __name__=='__main__':
    if '--check' in sys.argv:
        print(validate()['briefs'])
    else:
        tasks=list(map(json.loads,(HERE/'briefs.jsonl').read_bytes().splitlines()))
        check_private_test(tasks)
        verified=state()|dict(overlap=audit(tasks))
        print(verified['overlap']['counts'], verified['overlap']['highest'])
        if '--seal' in sys.argv:
            verified['controls']=verify_controls(tasks, Path(sys.argv[sys.argv.index('--seal')+1]))
            with (HERE/'lock.json').open('x') as f:
                json.dump(verified,f,indent=2,sort_keys=True)
                f.write('\n')
