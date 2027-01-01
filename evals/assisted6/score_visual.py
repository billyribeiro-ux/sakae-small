"""Grade guided responses with the corresponding round's locked browser and compiler."""
from visual_probe import OUT, ROOT, RAW, CAP, plan, panels, encode, put, read, digest, filehash, sha, require
from collections import Counter
import sys,time
import release6,score6

def evaluate(live):
    spec=read(OUT/'plan.json')
    require(spec==plan(),'protocol changed')
    release6.setup()
    if live:
        from mlx_lm.tokenizer_utils import load
        tok=load(RAW/'model')
    deadline=time.monotonic()+2400
    def wait(path):
        while live and not path.exists() and time.monotonic()<deadline:time.sleep(1)
        return read(path)
    for n,ts in panels():
        oracle=read(ROOT/f'evals/round{n}/private.json') if live else {}
        folder=OUT/str(n)
        results={}
        todo={t['id']:t for t in ts}
        while todo:
            k=next((k for k in todo if (folder/(k+'.answer.json')).exists()),None)
            if k is None:
                require(live and time.monotonic()<deadline,'missing replies')
                time.sleep(1)
                continue
            t=todo.pop(k)
            item=spec['requests'][str(n)+'/'+k]
            a=read(folder/(k+'.answer.json'))
            require(a['request']==digest(item) and a['id']==k and a['response']==sha(a['text'].encode())
                    and 0<=a['tokens']<=CAP and a['finish'] in ('stop','length'),k+' submission')
            dst=folder/(k+'.grade.json')
            if live:
                prompt=encode(tok,item)
                require(a['prompt']==digest(prompt) and a['input_tokens']==len(prompt),'prompt')
                if not dst.exists():
                    verdict=score6.judge(t,a['text'],oracle[k],folder,n==6)
                    put(dst,dict(id=k,answer=digest(a),grade=verdict))
            entry=read(dst)
            g=entry['grade']
            require(entry['id']==k and entry['answer']==digest(a),k+' binding')
            require(g['passed'] is (g['reason']=='behavior_verified'),k+' verdict')
            if g['passed']:
                require(len(g['runs'])==(3 if t['track']=='3d' else 9) and not g['warnings'] and
                        all(not (x['issues'] or x['errors'] or x['network']) for x in g['runs']),k+' browser')
            frames=sum(score6.checks.verify_frames(r['frames'],folder/'frames') for r in g.get('runs',[]))
            results[k]=dict(track=t['track'],passed=g['passed'],reason=g['reason'],
                            answer=digest(a),grade=digest(g),frames=frames)
            print(n,k,g['passed'],g['reason'].splitlines()[0][:105],flush=True)
        done=wait(folder/'done.json')
        require(done['plan']==digest(spec) and done['count']==len(results)==16,'completion')
        for ext in ('.answer.json','.grade.json'):
            require({p.name.removesuffix(ext) for p in folder.glob('*'+ext)}==set(results),'unexpected submission')
        counts=Counter(d['track'] for d in results.values() if d['passed'])
        tracks=Counter(t['track'] for t in ts)
        result=dict(round=n,known_tasks=True,training=False,first_pass=False,attempts=1,protocol=digest(spec),
                    run=done,total=16,passed=sum(counts.values()),tracks={k:[counts[k],v] for k,v in tracks.items()},
                    decisions={t['id']:results[t['id']] for t in ts})
        if live and not (folder/'scores.json').exists():put(folder/'scores.json',result)
        require(read(folder/'scores.json')==result,'score drift')
        print(n,result['passed'],result['tracks'],flush=True)

if __name__=='__main__':evaluate(sys.argv[1:]==['--grade'])
