"""Train a small advisory binary review classifier over frozen local Q6 features.

The model may flag code for review. It never approves a release. Only code is
passed to the encoder. Exclude titles, verdict hints, paths, system prompts,
template-only parser/timeline cases and the model's original rationale.
"""
from pathlib import Path
import json,sys,re,hashlib,collections,time,argparse
import numpy as np
from v4_quality import ROOT,fingerprint,verify_inputs
from v4_similarity import near
from v4_diversity_gate import DATA,BANK,read
sys.path.insert(0,str(ROOT/'evals'))
from v4_replay_mlx import start

def snippet(prompt):
    blocks=re.findall(r'\x60{3}[^\n]*\n(.*?)\x60{3}',prompt,flags=re.S)
    return '\n\n'.join(x.strip() for x in blocks if x.strip())

def extract(rows,split):
    for r in rows:
        if r['id'].startswith(('v4_review_','v4_release_')):continue
        if split in ('train','valid'):
            try:
                obj=json.loads(r['messages'][-1]['content'].split('</think>')[-1].strip())
            except (ValueError,TypeError,AttributeError,KeyError):continue
            if not isinstance(obj,dict) or 'patches' not in obj:continue
            verdict=obj.get('verdict')
        else:verdict=r.get('expected_verdict')
        if verdict not in ('FAIL','PASS'):continue
        text=next((m['content'] for m in reversed(r['messages']) if m['role']=='user'),'')
        code=snippet(text)
        if not code:
            if split in ('b50','sab60'):raise ValueError('Missing source '+r['id'])
            continue
        yield dict(id=r['id'],split=split,code=code,y=int(verdict=='FAIL'))

def skeleton(s):
    # Extra screen for renamed code. Keep keywords and punctuation, normalize strings.
    s=re.sub(r'//[^\n]*|/\*.*?\*/',' ',s,flags=re.S)
    s=re.sub(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'','literal',s)
    return re.sub(r'\b[a-zA-Z_]\w*\b','id',s)

def examples():
    verify_inputs(DATA,BANK)
    groups={k:list(extract(read(DATA/('sft_'+k+'.jsonl')),k)) for k in ('train','valid')}
    for k,file in [('b50','sakae_bench_200_v1'),('sab60','ship_auditor_bench_v2_2026')]:
        groups[k]=list(extract(read(ROOT/'evals/benchmarks'/(file+'.jsonl')),k))
    assert len(groups['b50'])==50 and len(groups['sab60'])==60
    rows=sum(groups.values(),[])
    seen=collections.defaultdict(set)
    for r in groups['train']:seen[r['code']].add(r['y'])
    conflict={k for k,v in seen.items() if len(v)>1}
    removed=collections.defaultdict(set)
    stats={}
    for method,fn in [('code',lambda x:x),('shape',skeleton)]:
        shared=collections.defaultdict(set)
        for i,j,s in near([fn(r['code']) for r in rows]):
            left,right=rows[j],rows[i]
            if left['split']==right['split']:continue
            shared[left['split']+'_vs_'+right['split']].add(left['id'])
            if left['split'] in ('train','valid'):removed[left['split']].add(left['id'])
        stats[method]={k:len(v) for k,v in shared.items()}
    kept=[]
    codes=set()
    for r in rows:
        if r['split'] in ('train','valid'):
            if r['id'] in removed[r['split']] or r['code'] in codes or r['code'] in conflict:continue
            codes.add(r['code'])
        kept.append(r)
    stats['original']={k:len(v) for k,v in groups.items()}
    stats['contradictory_train_sources']=len(conflict)
    stats['kept']={k:dict(collections.Counter(r['y'] for r in kept if r['split']==k)) for k in groups}
    return kept,stats

def encode(tok,code):
    message='Review the following source for a reproducible shipping blocker. Decide whether it is defective (FAIL) or clean (PASS). Return just the verdict.\n'+chr(96)*3+'\n'+code+'\n'+chr(96)*3
    return tok.encode(tok.apply_chat_template([dict(role='user',content=message)],enable_thinking=False,
        tokenize=False,add_generation_prompt=True),add_special_tokens=False)

def hidden(model,batch):
    import mlx.core as mx
    # Right padding cannot affect the causal state of the last real token.
    end=mx.array([len(x)-1 for x in batch])
    width=max(map(len,batch))
    ids=mx.array([x+[0]*(width-len(x)) for x in batch])
    h=model.language_model.model(ids)
    return np.array(h[mx.arange(len(batch)),end,:].astype(mx.float32))

def features(rows):
    import mlx.core as mx
    model,tok=start(6)
    inputs=[encode(tok,r['code']) for r in rows]
    assert max(map(len,inputs))<=4096
    order=sorted(range(len(rows)),key=lambda i:len(inputs[i]))
    output=np.empty((len(rows),4096),dtype=np.float32)
    stamp=time.monotonic()
    i=0
    while i<len(rows):
        n=min(len(rows)-i,14)
        while len(inputs[order[i+n-1]])*n>4096:n-=1
        indexes=order[i:i+n]
        batch=[inputs[j] for j in indexes]
        output[indexes]=hidden(model,batch)
        if i==0 or i+n==len(rows):
            single=hidden(model,[batch[0]])
            agreement=np.sum(single*output[indexes[0]])/(np.linalg.norm(single)*np.linalg.norm(output[indexes[0]]))
            print('causal cosine',float(agreement),flush=True)
            if agreement<.995:raise ValueError('Causal check failed')
        if (i+n)//80>i//80 or i+n==len(rows):print(i+n,len(rows),round(time.monotonic()-stamp,1),flush=True)
        i+=n
    if not np.isfinite(output).all():raise ValueError('Nonfinite features')
    return output

def metrics(y,p):
    tp=int(np.sum((y==1)&p))
    fp=int(np.sum((y==0)&p))
    return dict(n=len(y),detected=tp,bugs=int(y.sum()),false_alarms=fp,clean=int((1-y).sum()),
                correct=int(np.sum(p==y)))

def fit(X,y,reg):
    # Balance class mass in dual ridge regression. No held-out features enter training.
    mean=X.mean(0)
    x=X-mean
    scale=float(np.sqrt((x*x).sum()/len(x)))
    x=x/scale
    weights=np.sqrt(len(y)/2/np.bincount(y)[y])
    z=x*weights[:,None]
    w=z.T@np.linalg.solve(z@z.T+reg*np.eye(len(x)),(y*2-1)*weights)
    return w/scale,-mean@w/scale

def train(rows,x):
    y=np.array([r['y'] for r in rows])
    split=np.array([r['split'] for r in rows])
    tr,dev=split=='train',split=='valid'
    options=[]
    # Choose regularization and a conservative operating point using validation only.
    for reg in (.01,.1,1.,10.,100.):
        w,b=fit(x[tr],y[tr],reg)
        raw=x[dev]@w+b
        for threshold in np.unique(np.r_[0.,raw]):
            m=metrics(y[dev],raw>threshold)
            if m['false_alarms']*20>m['clean']:continue
            options.append(((m['detected'],-m['false_alarms'],-abs(threshold),reg),w,b,threshold))
    key,w,b,threshold=max(options,key=lambda x:x[0])
    result=dict(ridge=key[-1],threshold=float(threshold),splits={})
    scores=x@w+b
    for k in ['train','valid','b50','sab60']:
        mask=split==k
        result['splits'][k]=metrics(y[mask],scores[mask]>threshold)
    result['heldout']=[dict(id=r['id'],split=r['split'],margin=float(s-threshold),defect=bool(r['y'])) for r,s in zip(rows,scores)
                       if r['split'] in ('b50','sab60')]
    return result,w,b-threshold

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--inventory',action='store_true')
    args=p.parse_args()
    rows,stats=examples()
    print(stats,flush=True)
    if args.inventory:return
    x=features(rows)
    result,w,offset=train(rows,x.astype(np.float64))
    print(result['splits'],flush=True)
    out=ROOT/'exports/v4_q6_review_head.npz'
    np.savez(out,weight=w,bias=offset)
    result.update(method='Advisory source-only classifier on frozen Q6. Decision metrics only. No patch generation.',
        overlap=stats,receipt=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json'),
        generator=fingerprint(Path(__file__)),model_hashes=fingerprint(ROOT/'reports/v4_live_hashes.json'),
        parameters=fingerprint(out))
    (ROOT/'reports/v4_review_head.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':main()
