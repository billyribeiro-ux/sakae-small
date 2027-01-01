"""Post hoc WebGL adaptation study. The demonstration is separate from every training split."""
import json,sys,shutil,tarfile,os
from pathlib import Path
from v4_replay_mlx import ROOT,frozen,start,decode,chat,sha
from v4_score_pilot import stack,bench
from v4_canvas_verify import works
SRC=ROOT/'runtime/references/Orbit.svelte'
ART=ROOT/'reports/v4_browser'
REPORT=ROOT/'reports/v4_orbit.json'
RAW=ROOT/'exports/v4_orbit_20261231.jsonl'
DEMO='Build an interactive orbital exhibit in a Svelte TypeScript figure. Render a shaded torus with WebGL2, include a local still image, pause, context recovery and reduced motion.'
def items():
    before=[dict(role='user',content=DEMO),dict(role='assistant',content=chr(96)*3+'svelte\n'+SRC.read_text()+chr(96)*3)]
    cases=[dict(t,messages=before+chat(t)) for t in frozen() if t.get('subtrack')=='svelte5_webgl_canvas']
    if len(cases)!=5:raise ValueError('Canvas panel missing')
    return cases

def save(folder):
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(str(Path.home()/'models/sakae-mini'),local_files_only=True)
    stages=json.loads((folder/'orbit-replay-browser.json').read_text())
    candidates=[r for r in stages['rows'] if r['stage']=='orbit-replay']
    reference,=[r for r in stages['rows'] if r['stage']=='orbit']
    control,=[r for r in stages['rows'] if r['id']=='webgl']
    if not works(control) or not works(reference) or not all(v.get('pauseResumeAndPreferenceChange') for v in reference['views'] if not v['reduced']):
        raise ValueError('Reference controls')
    grade=stack.grade_v4_task(items()[0]['messages'][1]['content'],dict(track='motion_gsap_lenis'))
    if not grade['passed'] or reference['response']!=sha(SRC.read_bytes()):raise ValueError(grade)
    raw=(folder/'orbit.jsonl').read_bytes()
    results=[]
    for case,row,view in zip(items(),map(json.loads,raw.splitlines()),candidates,strict=True):
        ids=tok.encode(tok.apply_chat_template(case['messages'],enable_thinking=False,
                tokenize=False,add_generation_prompt=True),add_special_tokens=False)
        if (case['id']!=row['id'] or view['id']!=row['id'] or sha(row['text'].encode())!=view['response']
            or sha(json.dumps(ids).encode())!=row['prompt_hash'] or row['think'] or row['cap']!=3072):
            raise ValueError('Replay mismatch')
        g=stack.grade_v4_task(row['text'],case)
        code=bench.extract_code_block(row['text'],('svelte','html'))
        results.append(dict(id=row['id'],frozen=g['passed'],reason=g['reason'],webgl=works(view),
                both=bool(g['passed'] and works(view)),exact_copy=code==SRC.read_text().strip(),
                requested_name_present=case['prompt'].split(chr(96))[1].split('.')[0] in code))
    images={}
    for width in [390,1440]:
        for mode in ['true','false']:
            path=ART/('orbit-'+str(width)+('-poster' if mode=='true' else '')+'.png')
            shutil.copyfile(folder/('orbit-replay-browser.json.'+str(width)+'.'+mode+'.png'),path)
            images[path.name]=sha(path.read_bytes())
    if RAW.exists() and RAW.read_bytes()!=raw:raise ValueError('Prior replay exists')
    RAW.write_bytes(raw)
    RAW.chmod(0o600)
    report=dict(method='Exploratory new reference after observing failures. No training updates. Shared task template.',
        source=sha(SRC.read_bytes()),raw=sha(raw),screenshots=images,cases=results,browser=stages)
    REPORT.write_text(json.dumps(report,indent=2)+'\n')
    print(results)

def verify():
    record=json.loads(REPORT.read_text())
    if sha(SRC.read_bytes())!=record['source'] or sha(RAW.read_bytes())!=record['raw']:
        raise ValueError('Orbit source or replay changed')
    if len(record['screenshots'])!=4 or any(sha((ART/k).read_bytes())!=v for k,v in record['screenshots'].items()):
        raise ValueError('Orbit capture changed')
    rows=record['browser']['rows']
    reference,=[r for r in rows if r['stage']=='orbit']
    if not works(reference) or reference['response']!=record['source']:
        raise ValueError('Reference changed')
    if not all(v.get('pauseResumeAndPreferenceChange') for v in reference['views'] if not v['reduced']):
        raise ValueError('Untested preference change')
    scenarios=[r for r in rows if r['stage']=='orbit-replay']
    for case,row,view,grade in zip(items(),map(json.loads,RAW.read_text().splitlines()),scenarios,record['cases'],strict=True):
        if not case['id']==row['id']==grade['id']==view['id'] or sha(row['text'].encode())!=view['response']:
            raise ValueError('Response changed')
        g=stack.grade_v4_task(row['text'],case)
        if grade['frozen']!=g['passed'] or grade['webgl']!=works(view) or grade['both']!=(g['passed'] and works(view)):
            raise ValueError('Graphics score changed')
    print('Five responses and four screenshots verified')

if __name__=='__main__':
    if len(sys.argv)==1:
        verify()
        raise SystemExit(0)
    folder=Path(sys.argv[1])
    if sys.argv[2]=='decode':
        if (folder/'orbit.jsonl').exists():raise FileExistsError('Existing responses')
        decode(*start(6),items(),folder/'orbit.jsonl',3072,False,5)
    elif sys.argv[2]=='save':save(folder)
