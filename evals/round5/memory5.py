"""Materialize deferred MLX cache counters on long batches. No sampling changes."""
from shared import *
import generate as g
import time


def bounded():
    import mlx.core as mx
    from mlx_lm.generate import BatchGenerator
    mx.set_cache_limit(1024**3)
    step=BatchGenerator.next_generated
    def advance(self):
        chunk=step(self)
        self.steps_taken=getattr(self,'steps_taken',0)+1
        if self.steps_taken%64==0:
            caches=self._generation_batch.prompt_cache
            counters=[v for cache in caches for key in ('offset','lengths','left_padding')
                      if isinstance(v:=getattr(cache,key,None),mx.array)]
            if counters:mx.eval(counters)
        if self.steps_taken%512==0:
            mx.clear_cache()
            print('step',self.steps_taken,len(chunk),mx.get_active_memory(),flush=True)
        return chunk
    BatchGenerator.next_generated=advance


def resume(base):
    # Only recover unsaved completions after a runtime interruption.
    folder=base/'retry'
    tasks=panel('retry')
    cfg=g.settings('retry')
    require(read(folder/'run.json')['config']==cfg and not (folder/'done.json').exists(),'replay state')
    missing=[t for t in tasks if not (folder/(t['id']+'.answer.json')).exists()]
    require(len(missing)==3,'recovery set')
    # Use a separate batch with the same sampler for just the missing IDs.
    from mlx_lm.generate import BatchGenerator
    from mlx_lm.sample_utils import make_sampler
    import mlx.core as mx
    model,tok,pin=g.model_details(base/'model')
    require(pin['snapshot']==cfg['revision'],'wrong model')
    ids=[g.inputs(tok,t) for t in missing]
    mx.random.seed(g.SEED)
    batch=BatchGenerator(model,sampler=make_sampler(**g.PARAMS),stop_tokens=[[x] for x in tok.eos_token_ids],
        prefill_step_size=512,prefill_batch_size=1,completion_batch_size=len(ids))
    start=time.monotonic()
    try:
        uids=batch.insert([q.copy() for q in ids],[g.CAP]*len(ids))
        pending={u:[] for u in uids}
        while chunk:=batch.next_generated():
            for event in chunk:
                buf=pending[event.uid]
                if event.finish_reason!='stop':buf.append(event.token)
                if event.finish_reason is None:continue
                j=uids.index(event.uid)
                t=missing[j]
                k=t['id']
                text=g.answer(tok.decode(buf))
                record=dict(id=k,task=digest(t),prompt=digest(ids[j]),input_tokens=len(ids[j]),tokens=len(buf),
                            sequence=digest(buf),response=sha(text.encode()),text=text,finish=event.finish_reason)
                put(folder/(k+'.part'),record)
                (folder/(k+'.part')).rename(folder/(k+'.answer.json'))
                print(k,len(buf),event.finish_reason,bool(text.strip()),flush=True)
                del pending[event.uid]
        require(not pending,'unfinished recovery')
    finally:
        batch.close()
        mx.clear_cache()
    put(folder/'done.json',dict(count=len(tasks),elapsed=None,recovered=[t['id'] for t in missing],
        recovery_seconds=time.monotonic()-start,interruption='Metal resource limit',source=filehash(Path(__file__))))


if __name__=='__main__':
    bounded()
    if sys.argv[2]=='fresh':g.run(Path(sys.argv[1]),'fresh')
    elif sys.argv[2]=='retry':resume(Path(sys.argv[1]))
    else:raise ValueError('unknown run')

