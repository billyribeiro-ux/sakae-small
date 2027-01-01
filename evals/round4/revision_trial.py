"""One compiler-informed revision per seen case. No judge module or hidden witness in generation."""
from experiment import *
import candidate_context as contracts
sys.path.insert(0,str(ROOT/'runtime/v4_local'))
import feedback


def prepare(base):
    folder=base/'revision'
    folder.mkdir()
    for task in pilot():
        k=task['id']
        prev=read(base/'assisted'/(k+'.answer.json'))
        require(prev['task']==digest(task) and sha(prev['text'].encode())==prev['response'],k)
        notices=feedback.diagnostics(task['prompt'],prev['text'])
        put(folder/(k+'.context.json'),dict(task=digest(task),previous=prev['response'],issues=notices))
        print(k,len(notices),flush=True)


def run(base):
    out=base/'revision'
    model,tok,pin=model_details(base/'model')
    tasks=pilot()
    prompts=[]
    for task in tasks:
        k=task['id']
        prev=read(base/'assisted'/(k+'.answer.json'))
        ctx=read(out/(k+'.context.json'))
        require(ctx['previous']==prev['response'] and ctx['task']==digest(task),k)
        dialog=feedback.revision_messages(task['prompt'],prev['text'],contracts.context(task['prompt']),ctx['issues'])
        raw=tok.apply_chat_template(dialog,tokenize=False,add_generation_prompt=True,enable_thinking=False)
        prompts.append(tok.encode(raw,add_special_tokens=False))
    put(out/'meta.json',dict(model=pin['repo'],revision=pin['snapshot'],profile='precise',seed=SEED,
         system_context=True,feedback=True,attempts=2,development_only=True,limit=LIMIT,panel=digest(tasks),
         diagnostics=sha(Path(feedback.__file__).read_bytes()),template=sha(Path(contracts.__file__).read_bytes())))
    for i,ids,reason in engine.generate(model,tok,prompts,['precise']*len(tasks),LIMIT,SEED):
        t=tasks[i]
        text=tok.decode(ids)
        put(out/(t['id']+'.part'),dict(id=t['id'],task=digest(t),prompt=digest(prompts[i]),input_tokens=len(prompts[i]),
            tokens=len(ids),sequence=digest(ids),response=sha(text.encode()),text=text,finish=reason))
        (out/(t['id']+'.part')).replace(out/(t['id']+'.answer.json'))
        print(t['id'],len(ids),reason,flush=True)


if __name__=='__main__':
    base=Path(sys.argv[1])
    prepare(base)
    run(base)

