from experiment import *

def mark(base):
    from checks import previous,grade,GROUPS
    out=base/'revision'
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
            put(RESULTS/'revision.json',dict(development_only=True,decisions=results,passed=sum(results.values()),total=len(results)))
            return
        time.sleep(3)
    raise TimeoutError('assisted comparison')


if __name__=='__main__':mark(Path(sys.argv[1]))
