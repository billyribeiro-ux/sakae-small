"""Separate MLX replay of only the two previously known tasks with no answer at GPU shutdown."""
from base6 import *
from decode6 import inputs,settings
from v4_reasoning import answer
import time
import re

def unfinished():
    replay=read(REPORT/'retry.json')
    tasks=[t for t in panel('retry') if t['id'] in replay['missing']]
    require(len(tasks)==len(replay['missing'])==2 and
            not set(replay['missing'])&set(replay['decisions']),'invalid recovery set')
    return tasks


def config():
    cfg=settings('retry')
    return dict(profile='mlx_bf16',panel='separate_replay',score=False,
        snapshot=cfg['revision'],params=cfg['params'],seed=cfg['seed'],repeat=cfg['repeat'],cap=cfg['cap'],
        requests=digest(unfinished()),source=filehash(HERE/'resume6.py'),earlier=filehash(REPORT/'retry.json'),
        cache_control=filehash(PREV/'memory5.py'),system=False,examples=False,feedback=False)


def penalty(n,params):
    import mlx.core as mx
    weight=params['repetition_penalty']
    window=params['repetition_context_size']
    def apply(tokens,logits):
        if tokens.size>n:
            ids=tokens.reshape(-1)[max(n,tokens.size-window):]
            selected=logits[:,ids]
            logits[:,ids]=mx.where(selected<0,selected*weight,selected/weight)
        return logits
    return apply


def run(base):
    from memory5 import bounded
    from experiment import model_details
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    import mlx.core as mx
    tasks=unfinished()
    cfg=config()
    folder=base/'resumed'
    require(not folder.exists() and not any((base/'retry'/(t['id']+'.answer.json')).exists() for t in tasks),
            'already answered')
    model,tok,pins=model_details(base/'model')
    require(pins['snapshot']==cfg['snapshot'],'wrong base')
    bounded()
    ids=[inputs(tok,t) for t in tasks]
    packet=read(base/'requests.json')[1]
    original={t['id']:q for t,q in zip(panel('retry'),packet['inputs'],strict=True)}
    require([original[t['id']] for t in tasks]==ids,'prompt drift')
    mx.random.seed(cfg['seed'])
    batch=BatchGenerator(model,sampler=make_sampler(**cfg['params']),stop_tokens=[[x] for x in tok.eos_token_ids],
        prefill_step_size=512,prefill_batch_size=1,completion_batch_size=len(ids))
    folder.mkdir()
    put(folder/'run.json',dict(config=cfg,device=mx.device_info()['device_name'],snapshot=digest(pins)))
    start=time.monotonic()
    try:
        uids=batch.insert([q.copy() for q in ids],[cfg['cap']]*len(ids),
                           logits_processors=[[penalty(len(q),cfg['repeat'])] for q in ids])
        pending={u:[] for u in uids}
        while chunk:=batch.next_generated():
            for event in chunk:
                buf=pending[event.uid]
                if event.finish_reason!='stop':buf.append(event.token)
                if event.finish_reason is None:continue
                j=uids.index(event.uid)
                t=tasks[j]
                k=t['id']
                text=answer(tok.decode(buf))
                record=dict(id=k,task=digest(t),prompt=digest(ids[j]),input_tokens=len(ids[j]),tokens=len(buf),
                            sequence=digest(buf),response=sha(text.encode()),text=text,finish=event.finish_reason)
                put(folder/(k+'.part'),record)
                (folder/(k+'.part')).rename(folder/(k+'.answer.json'))
                print(k,len(buf),event.finish_reason,flush=True)
                del pending[event.uid]
        require(not pending,'unfinished recovery')
    finally:
        batch.close()
        mx.clear_cache()
    put(folder/'done.json',dict(count=len(tasks),elapsed=time.monotonic()-start,peak=mx.get_peak_memory()))
    print('Local recovery finished',flush=True)


def summary(base):
    tasks=unfinished()
    folder=base/'resumed'
    meta=read(folder/'run.json')
    cfg=config()
    require(meta['config']==cfg and meta['snapshot']==digest(read(ROOT/'reports/v4_gpu_cache.json')[0]),'local metadata')
    packet=read(base/'requests.json')[1]
    original={t['id']:q for t,q in zip(panel('retry'),packet['inputs'],strict=True)}
    decisions={}
    for t in tasks:
        k=t['id']
        a=read(folder/(k+'.answer.json'))
        entry=read(folder/(k+'.grade.json'))
        q=original[k]
        require(a['id']==entry['id']==k and a['task']==digest(t) and digest(a)==entry['submission']
                and a['prompt']==digest(q) and a['input_tokens']==len(q) and sha(a['text'].encode())==a['response']
                and re.fullmatch('[a-f0-9]{64}',a['sequence']) and 0<a['tokens']<=cfg['cap']
                and a['finish'] in ('stop','length'),k)
        g=entry['grade']
        require(t['track']=='rust_build' and g['passed'] is (g['reason']=='cargo_test'),k+' result')
        decisions[k]=dict(passed=g['passed'],track=t['track'],answer=digest(a),grade=digest(g),
                          reason=g['reason'],finish=a['finish'],tokens=a['tokens'])
    done=read(folder/'done.json')
    require(done['count']==2 and done['peak']>0 and done['elapsed']>0,'recovery evidence')
    require({p.name for p in folder.iterdir()}=={'run.json','done.json'}|{
        k+ext for k in decisions for ext in ['.answer.json','.grade.json']},'unaccounted answer')
    return dict(config=cfg,device=meta['device'],run=done,decisions=decisions,
                passed=sum(d['passed'] for d in decisions.values()),total=len(tasks))


def grade(base):
    from score6 import judge
    folder=base/'resumed'
    truth=read(PREV/'private.json')
    for t in unfinished():
        k=t['id']
        a=read(folder/(k+'.answer.json'))
        dst=folder/(k+'.grade.json')
        if not dst.exists():
            g=judge(t,a['text'],truth[k],folder,False)
            put(dst,dict(id=k,submission=digest(a),grade=g))
        g=read(dst)['grade']
        print(k,g['passed'],g['reason'][:80],flush=True)
    put(REPORT/'local-replay.json',summary(base))


if __name__=='__main__':
    {'generate':run,'grade':grade}[sys.argv[2]](Path(sys.argv[1]))
