"""A separate, explicitly assisted calibration experiment on previously seen tasks."""
from experiment import *
import candidate_context as contracts


def run(base):
    model,tok,pin=model_details(base/'model')
    tasks=pilot()
    out=base/'assisted'
    out.mkdir()
    prompts=[contracts.prompt(tok,t['prompt']) for t in tasks]
    put(out/'meta.json',dict(model=pin['repo'],revision=pin['snapshot'],profile='precise',
        system_context=True,development_only=True,seed=SEED,limit=LIMIT,panel=digest(tasks),
        template=sha(Path(contracts.__file__).read_bytes()),runtime=sha(Path(engine.__file__).read_bytes())))
    for i,ids,reason in engine.generate(model,tok,prompts,['precise']*len(tasks),LIMIT,SEED):
        t=tasks[i]
        text=tok.decode(ids)
        put(out/(t['id']+'.part'),dict(id=t['id'],task=digest(t),prompt=digest(prompts[i]),input_tokens=len(prompts[i]),
            tokens=len(ids),sequence=digest(ids),response=sha(text.encode()),text=text,finish=reason))
        (out/(t['id']+'.part')).replace(out/(t['id']+'.answer.json'))
        print(t['id'],len(ids),reason,flush=True)


def mark(base):
    from checks import previous,grade,GROUPS
    out=base/'assisted'
    truth=previous.data()[1]
    start=time.monotonic()
    while time.monotonic()-start<1800:
        results={}
        for task in pilot():
            k=task['id']
            answer=out/(k+'.answer.json')
            file=out/(k+'.grade.json')
            if not answer.exists():continue
            raw=read(answer)
            if not file.exists():
                g=previous.grade(task,raw['text'],truth[k],out)
                after=grade(task,raw['text'],truth[k],out) if task['track'] in GROUPS['native'] else g
                put(file,dict(id=k,submission=digest(raw),grade=g,corrected=after['passed'],corrected_reason=after['reason']))
                print(k,g['passed'],after['passed'],after['reason'][:54],flush=True)
            results[k]=read(file)['corrected']
        if len(results)==len(PILOT):
            put(RESULTS/'assisted.json',dict(development_only=True,decisions=results,passed=sum(results.values()),total=len(results)))
            return
        time.sleep(3)
    raise TimeoutError('assisted comparison')


if __name__=='__main__':(run if sys.argv[2]=='generate' else mark)(Path(sys.argv[1]))

