"""Extra local checks on Q6 generated artifacts. No changes to the frozen scoring code."""
import sys,json,re,argparse
from pathlib import Path
from v4_score_pilot import ROOT, historical, frozen, MOTION, score, sha, bench, stack, chat
sys.path.insert(0,str(ROOT/'runtime'))
from review_patch import check
from motion_guard import propose
from stack_examples import augment,GPU

def load(p):
    return list(map(json.loads,p.read_text().splitlines()))

def review(folder,tasks):
    result={}
    for r in load(folder/'review.jsonl'):
        result[r['id']]=check(r['text'],tasks[r['id']]['prompt'])
    if len(result)!=50: raise ValueError('Incomplete reviews')
    (folder/'edits.json').write_text(json.dumps(result,indent=2)+'\n')

def guard(folder,tasks):
    records=[]
    changed=[]
    for row in load(folder/('example-'+MOTION+'.jsonl')):
        text=propose(row['text'])
        if text!=row['text']:changed.append(row['id'])
        records.append(dict(row,text=text))
    (folder/('guard-'+MOTION+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in records))
    stats=score(MOTION,records,tasks)
    print('edits',changed,'stats',stats['summary'],flush=True)
    (folder/'guard.json').write_text(json.dumps(dict(changed=changed,**stats),indent=2)+'\n')

def verify_graphics(folder,tasks):
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(str(Path.home()/'models/sakae-mini'),local_files_only=True)
    cases=[]
    for row in load(folder/('example-'+GPU+'.jsonl')):
        task=tasks[row['id']]
        if task['track']!=GPU or row['think'] or row['cap']!=3072:raise ValueError('Unexpected settings')
        key,messages=augment(GPU,chat(task))
        ids=tok.encode(tok.apply_chat_template(messages,tokenize=False,enable_thinking=False,
                   add_generation_prompt=True),add_special_tokens=False)
        if sha(json.dumps(ids).encode())!=row['prompt_hash']:raise ValueError('Mismatched prompt')
        cases.append(dict(id=row['id'],reference=key,response_sha256=sha(row['text'].encode())))
    (folder/'gpu-prompts.json').write_text(json.dumps(cases,indent=2)+'\n')

def graphics(folder,tasks):
    cases=[]
    prompts=json.loads((folder/'gpu-prompts.json').read_text())
    for row,record in zip(load(folder/('example-'+GPU+'.jsonl')),prompts,strict=True):
        task=tasks[row['id']]
        if row['id']!=record['id'] or sha(row['text'].encode())!=record['response_sha256']:
            raise ValueError('Changed generation')
        key=record['reference']
        if task['subkind']=='wasm32' and re.search(r'\b(?:include\w*|env|option_env)\s*!|#\[path|#\[link',row['text']):
            raise ValueError('Unsupported compile-time access')
        result=stack.grade_v4_task(row['text'],task)
        cases.append(dict(id=row['id'],subtrack=task['subtrack'],reference=key,
            response_sha256=sha(row['text'].encode()),passed=result['passed'],reason=result['reason']))
        print(row['id'],result['reason'],flush=True)
    if len(cases)!=25 or {r['id'] for r in cases}!={r['id'] for r in tasks.values() if r['track']==GPU}:
        raise ValueError('Missing graphics results')
    (folder/'graphics.json').write_text(json.dumps(cases,indent=2)+'\n')
    print('graphics',sum(c['passed'] for c in cases),'of',len(cases))

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('folder',type=Path)
    args.add_argument('modes',nargs='+',choices=['review','guard','verify_graphics','graphics'])
    a=args.parse_args()
    tasks={r['id']:r for r in frozen()}
    for mode in a.modes:globals()[mode](a.folder,tasks)
