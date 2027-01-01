"""Post-hoc visual regression sources. Never imported by inference or the sealed scorer."""
from score_round import DEST,Path,sys,json,require,read,lines,sha,verify_frames,data,grade
from stage import block


def run(base,keys):
    tasks,checks=data()
    tasks={t['id']:t for t in tasks}
    grades={g['id']:g for g in lines(base/'unseen/grades.jsonl')}
    out=base/'diagnostics/visual'
    out.mkdir(exist_ok=True,parents=True)
    for k in keys:
        require(k in grades and not grades[k]['grade']['passed'],k)
        cfg=checks[k]
        suffix='svelte' if cfg['component'] else 'html'
        f=DEST/'regressions'/(k+'.'+suffix)
        src=f.read_text()
        result=grade(tasks[k],block(suffix,src),cfg,out)
        print(k,result['passed'],result['reason'][:180],flush=True)
        for r in result.get('runs',[]):verify_frames(r['frames'],out/'frames')
        record=dict(id=k,source=sha(src.encode()),grade=result,track=tasks[k]['track'])
        (out/(k+'.json')).write_text(json.dumps(record,indent=2)+'\n')
    require(all(read(out/(k+'.json'))['grade']['passed'] for k in keys),'regression failures')


if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2:])

