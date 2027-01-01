"""Prospective scene test with explicit size guidance. No retries or answer transformations."""
import agent8 as engine
from agent8 import *
from quality8 import inspect_task
from concurrent.futures import ThreadPoolExecutor
RUN=REPORT/'confirm'
GUIDE="""Keep the composition small and legible. Choose 4 to 7 different moving parts. Draw each only once. Use distinct geometry for every part. No repeated faces. Use exactly the same start and end pivot for rotation alone, with a 90 degree turn on only the requested axis. For translation, all degrees are zero. Mentally check the start, halfway and final positions before returning JSON."""
SCALE={
 'motion':"""Keep all moving points including their radii inside a local box from (-60,-45) to (60,45). Example pivot paths are (95,135) to (385,135) or (240,65) to (240,205). A rotation can use a pivot at (240,135). Use whole pixel coordinates. Place background shapes in board coordinates.""",
 '3d':"""Keep the moving assembly within a radius of about 1.3 from its local origin. Example travel along one axis is from -1.3 to 1.3 or back. Keep its other coordinates near zero. Use fractional sizes around 0.2 to 1.6. The fixed support uses world coordinates."""}
def items():
    tests=read(HERE/'confirm8.json')
    need(len(tests)==len(set(t[0] for t in tests))==8 and sum(t[1]=='3d' for t in tests)==4,'panel')
    return [dict(id=k,track=track,design=desc,axis=axis,oracle=dict(title=title,button=button,output=out,atEnd=True,exact=True))
        for k,track,title,button,out,desc,axis in tests]
def guided(t):
    msg=instructions(t)
    msg[0]['content']+='\n'+GUIDE+'\n'+SCALE[t['track']]
    return msg
def configuration():
    return dict(parent=engine.training_plan()['model'],arms=list(ARMS),first=stamp(REPORT/'agent/plan.json'),pilot=stamp(TRAIN/'fit.json'),
        protocol='greedy, nonthinking, one call, unchanged geometry, all checks required',seed=SEED,cap=CAP,
        overlap=stamp(RUN/'overlap.json'),inputs=digest([guided(t) for t in items()]),panel=digest(items()),
        files={n:stamp(HERE/n) for n in ['confirm8.py','confirm8.json','skill8.py','agent8.py','skill_grade.py','quality8.py','geometry.cjs','web.cjs','browser.py','tune.py']})
def check(m,live=False):
    spec=configuration()
    need(read(RUN/'plan.json')==spec and m in ARMS,'plan')
    folder=RUN/m
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(MODEL,local_files_only=True)
    def one(t):
        k=t['id']
        a=read(folder/(k+'.answer.json'))
        ids=tok.encode(tok.apply_chat_template(guided(t),tokenize=False,add_generation_prompt=True,enable_thinking=False),add_special_tokens=False)
        need(a['mode']==m and a['id']==k and a['request']==digest(ids) and sha(a['text'].encode())==a['hash']
            and 0<len(a['seq'])==a['tokens']<=CAP and tok.decode(a['seq'])==a['text'],'decode')
        return k,inspect_task(t,folder,live)
    done=read(folder/'done.json')
    want={'base':None,'current':stamp(TRAIN/'pilot.safetensors'),'prior':stamp(OLD/'pilot.safetensors')}[m]
    need(done['plan']==digest(spec) and done['adapter']==want,'model')
    with ThreadPoolExecutor(3) as p:results=dict(p.map(one,items()))
    f=RUN/(m+'.results.json')
    if live:save(f,results)
    need(results==read(f),'grade drift')
    print(m,'interaction',sum(r['original_pass'] for r in results.values()),'strict',[k for k,r in results.items() if r['passed']],flush=True)
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='seal':
        from overlap8 import sources,older,grams
        older.DATA=ROOT/'data/sakae_mini_v4_candidate8'
        cards=[dict(id=x['id'],prompt=x['design']) for x in items()]
        scan=older.audit(cards)
        _,_,old=sources()
        old.extend(x['prompt'] for x in panel())
        old.extend(x['design'] for x in panel2())
        high=max(len(a&b)/len(a|b) for a in [grams(x['prompt']) for x in cards] for b in map(grams,old))
        need(high<.8 and scan['highest']<.8,'overlap')
        save(RUN/'overlap.json',dict(scan=scan,history=high,briefs=digest(cards)))
        save(RUN/'plan.json',configuration())
    elif cmd in ARMS:
        engine.RUN,engine.plan,engine.panel2,engine.instructions=RUN,configuration,items,guided
        engine.decode(cmd)
    elif cmd=='grade':check(sys.argv[2],True)
    elif cmd=='verify':
        for m in ARMS:check(m)
    else:raise ValueError(cmd)
