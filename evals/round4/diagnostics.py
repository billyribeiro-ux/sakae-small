"""Post-hoc evaluation of the optional diagnostic. Never accepts hidden inputs or generates repairs."""
from experiment import *
from checks import fixtures
sys.path.insert(0,str(ROOT/'runtime/v4_local'))
import precheck


def contract(t):
    group=t['track']
    if group in ('rust_build','rust_repair'):return 'rust'
    if group in ('review','wasm32'):return group
    if group=='ts_repair':return 'ts'
    if group=='shipping':return 'replacement'
    if group=='agent':return None
    if 'svelte fence' in t['prompt'].lower():return 'svelte'
    if 'html fence' in t['prompt'].lower():return 'html'
    raise ValueError(t['prompt'])


def run(base):
    tasks=rows(HERE/'briefs.jsonl')
    keys=read(HERE/'private.json')
    out=base/'diagnostics'
    out.mkdir(exist_ok=True)
    for t in tasks:
        name=contract(t)
        if not name:continue
        k=t['id']
        path=out/(k+'.json')
        if path.exists():continue
        good,_=fixtures(t,keys[k])
        raw=base/'fresh'/(k+'.answer.json')
        data={'contract':name,'control':precheck.inspect(good,name),'source':sha(good.encode())}
        limit=time.monotonic()+2400
        while not raw.is_file():
            require(time.monotonic()<limit,'missing answer')
            time.sleep(2)
        a=read(raw)
        data.update(submission=digest(a),issues=precheck.inspect(a['text'],name))
        put(path,data)
        print(k,name,len(data['control']),len(data['issues']),flush=True)
    while not (RESULTS/'scores.json').is_file():time.sleep(2)
    put(RESULTS/'diagnostics.json',totals(base))


def totals(base):
    keys=read(HERE/'private.json')
    grades=read(RESULTS/'scores.json')['decisions']
    results={}
    for t in rows(HERE/'briefs.jsonl'):
        name=contract(t)
        if not name:continue
        k=t['id']
        data=read(base/'diagnostics'/(k+'.json'))
        require(data['submission']==grades[k]['answer'] and data['contract']==name and
                data['source']==sha(fixtures(t,keys[k])[0].encode()),k)
        results[k]=data
    def matches(passed,flagged):
        return [k for k,v in results.items() if bool(v['issues'])==flagged and grades[k]['passed']==passed]
    return dict(post_hoc=True,advisory_only=True,controls=len(results),
        control_alerts=[k for k,v in results.items() if v['control']],
        flagged_failures=matches(False,True),missed_failures=matches(False,False),
        false_alarms=matches(True,True),unflagged_passes=matches(True,False),records=results)


if __name__=='__main__':run(Path(sys.argv[1]))

