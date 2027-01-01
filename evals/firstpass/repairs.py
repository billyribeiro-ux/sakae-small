"""Reproduce the four failures and test the minimal changes independently."""
import difflib
import json
from pathlib import Path
import sys
import zipfile
from infer import ROOT, sha
from v4_smoke_relay import evaluate, payload
from v4_rust_fixture import bug_task
from v4_rust_repair import UPLOAD
from sakae_bench_200_grader import extract_code_block

OUT=ROOT/'reports/firstpass/repairs'
FIXES={
    ('locked11','build',2):('shared_handle','router(counts, slots, fail)','router(counts, slots.clone(), fail)'),
    ('locked11','bug_fix',2):('scope_guard','let Ok(_) = b.slots','let Ok(_permit) = b.slots'),
    ('locked11','bug_fix',6):('async_output',None,None),
    ('second11','build',4):('single_entry',None,None),
}


def source(row):
    return extract_code_block(row['text'],('rust','rs'))+'\n'


def run():
    archive=ROOT/'exports/v4-local-rust-evidence.zip'
    record=json.loads((ROOT/'reports/rust_local_trials.json').read_bytes())
    if sha(archive.read_bytes())!=record['archive_sha256']:
        raise ValueError('unverified historical archive')
    bank=(ROOT/'data/sakae_mini_v4_ready/rlvr_v4_prompts.jsonl').read_bytes()
    task,=[r for r in map(json.loads,bank.splitlines()) if r['id']==UPLOAD]
    checks={}
    OUT.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        for name in record['selected']:
            history=z.read(name+'/generations.jsonl')
            trial=record['trials'][name]
            if sha(history)!=trial['generations_sha256']:
                raise ValueError(name)
            rows=list(map(json.loads,history.splitlines()))
            for row in rows:
                if row['attempt'] or row['grade']['passed']:
                    continue
                kind,i=row['kind'],row['index']
                issue,old,new=FIXES[name,kind,i]
                revised,=[r for r in rows if r['attempt']==1 and r['kind']==kind and r['index']==i]
                before=source(row)
                if issue=='async_output':
                    match,=[line for line in before.splitlines() if line.strip().startswith('assert_eq!') and 'WATCH.get()' in line]
                    old,new=match,match+'\n            Ok(())'
                if issue=='single_entry':
                    old='    let _ = app.counts.entry(channel).or_insert(0);\n    let mut entry = app.counts.get_mut(&channel).unwrap();\n    *entry += 1;'
                    new='    *app.counts.entry(channel).or_default() += 1;'
                if before.count(old)!=1:
                    raise ValueError('ambiguous repair '+issue)
                after=before.replace(old,new)
                if after!=source(revised):
                    raise ValueError('differs from reviewed source '+issue)
                spec=bug_task(task) if kind=='bug_fix' else task
                failure=evaluate(trial['worker'],payload(spec,row['text']))
                verdict=evaluate(trial['worker'],payload(spec,revised['text']))
                if failure!=row['grade'] or verdict!=revised['grade'] or not verdict['passed'] or verdict['reward']!=1.0:
                    raise ValueError(issue)
                diff=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
                                'a/src/lib.rs','b/src/lib.rs',n=3))
                (OUT/(issue+'.diff')).write_text(diff)
                (OUT/(issue+'.rs')).write_text(after)
                checks[issue]=dict(run=name,kind=kind,index=i,before=sha(before.encode()),after=sha(after.encode()),
                    patch=sha(diff.encode()),failure=failure,corrected=verdict)
                print(issue,failure['reason'],verdict['reason'],flush=True)
    if len(checks)!=4:
        raise ValueError('missing original failure')
    result=dict(source=record['archive_sha256'],image=trial['worker'],cases=checks,model_updated=False)
    (OUT/'checks.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':
    run()
