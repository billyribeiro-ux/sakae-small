"""Remediate two evaluation defects for reuse outside the frozen first-pass panel."""
from score_round import DEST,Path,sys,data,grade,digest,sha,json,require
from stage import block


def retest(base):
    tasks,checks=data()
    tasks={t['id']:t for t in tasks}
    folder=base/'diagnostics'
    fixes={}
    k='change'
    task=tasks[k]|dict(prompt='In /workspace/cinema/src/routes/Queue.svelte replace the unique text "Requeue job" with "Try again". Issue a single edit.')
    cfg=checks[k]
    def call(value):
        return '<tool_call>'+json.dumps(dict(name=cfg['tool'],arguments=cfg['args']|dict(new_string=value)))+'</tool_call>'
    fixes[k]=dict(previous=digest(tasks[k]),revised=task,oracle=cfg,
                  positive=grade(task,call('Try again'),cfg,folder),negative=grade(task,call('Try again once'),cfg,folder))
    k='units'
    original=checks[k]
    source='export const radians=(deg:number)=>deg*(Math.PI/180)'
    task=tasks[k]|dict(prompt=tasks[k]['prompt'].replace(original['source'],source))
    from boundaries import JS
    cfg=original|dict(test=JS[k],source=source)
    decision=json.dumps(dict(verdict='PASS',findings=[],patches=[],escalation_reason=None,regression_test_patch=None))
    positive=grade(task,decision,cfg,folder)
    negative=grade(tasks[k],decision,original|dict(test=JS[k]),folder)
    fixes[k]=dict(previous=digest(tasks[k]),revised=task,oracle=cfg,positive=positive,negative=negative)
    for key,r in fixes.items():
        print(key,r['positive']['reason'],r['negative']['reason'])
        require(r['positive']['passed'] and not r['negative']['passed'],'fixture '+key)
    (DEST/'revised-fixtures.json').write_text(json.dumps(dict(rescored=False,cases=fixes),indent=2)+'\n')


if __name__=='__main__':retest(Path(sys.argv[1]))

