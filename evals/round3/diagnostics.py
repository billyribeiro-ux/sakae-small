"""Post-hoc component checks. The strict first-pass decisions are read-only."""
from score_round import check,lines,Path,sha,digest,require,sys,verify,data,grade,json,verify_frames
from diagnose import diagnosis
import re


def run(base,mode):
    tasks={t['id']:t for t in verify(base)[0]}
    hidden=data()[1]
    raw={r['id']:r for r in lines(base/'unseen/answers.jsonl')}
    out=base/'diagnostics'
    out.mkdir(exist_ok=True)
    results=[]
    for entry in lines(base/'unseen/grades.jsonl'):
        k=entry['id']
        t=tasks[k]
        typ=t['track']
        native=typ in ('rust_build','rust_repair','wasm32')
        if native!=(mode=='native'):continue
        result=entry['grade']
        text=raw[k]['text']
        require(entry['submission']==digest(raw[k]) and sha(text.encode())==raw[k]['response'],k)
        item=dict(id=k,submission=entry['submission'],track=typ,original=result['reason'],
                  tokens=raw[k]['tokens'],fences=text.count('```'),lines=len(text.splitlines()),distinct_lines=len(set(text.splitlines())))
        if native:
            sources=re.findall(r'```(?:rust|rs)[ \t]*\n(.*?)(?:```|\Z)',text,re.S)
            item['fragments']=[]
            for s in sources or [text]:
                diag=diagnosis(s,typ=='wasm32')
                diag.pop('tail',None)
                item['fragments'].append(dict(source=sha(s.encode()),**diag))
            print(k,[(d['status'],[x['code'] for x in d['diagnostics'] if x['level']=='error'][:4]) for d in item['fragments']],flush=True)
        elif not result['passed'] and (typ=='ts_repair' or 'component' in hidden[k]):
            fmt='(?:typescript|ts)' if typ=='ts_repair' else 'svelte' if hidden[k]['component'] else 'html'
            files=re.findall(r'```'+fmt+r'[ \t]*\n.*?```',text,re.S)
            if len(files)==1 and files[0]!=text.strip():
                item['single_block']=grade(t,files[0],hidden[k],out)
                for obs in item['single_block'].get('runs',[]):verify_frames(obs['frames'],out/'frames')
                print(k,item['single_block']['reason'][:80],flush=True)
        results.append(item)
    require(len(results)==(10 if mode=='native' else 28),'partial diagnostic')
    (out/(mode+'.json')).write_text(json.dumps(results,indent=2)+'\n')


if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2])

