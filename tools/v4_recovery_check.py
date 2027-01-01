"""Capture smoke evidence without SSH details and verify the continuation from local files."""
from pathlib import Path
import hashlib
import json
import math
import subprocess
import sys
import zipfile
import v4_candidate as gate
from v4_candidate import ROOT, REPORT, DATA, require, read, put, filehash, digest, sha, check_smoke

DEST=ROOT/'reports/continuation'
LOCAL=ROOT/'evals/assisted6'
ATTEMPTS=['.v4-smoke6','.v4-smoke6-transport','.v4-smoke6-bootstrap']
KEEP=('Verified teardown','smoke.tgz: OK','V4 Round 6 verified','GPU OK:','Verified 420 files',
      'Pillow bootstrap ready','Disposable compiler ','Concurrent upload controls passed',
      '{"isolated_controls"','Starting disposable SFT','SFT passed, checking DPO','DPO passed, reloading',
      'V4_RUST_GROUP ','V4_SMOKE_RESULT ','RuntimeError:','TimeoutError:','ModuleNotFoundError:')


def capture():
    for idx,name in enumerate(ATTEMPTS):
        d=ROOT/'exports'/name
        r=read(d/'hardware.json')
        require(r['bundle']==read(d/'bundle.json') and r['terminated'] and r['mode']=='--smoke-only','bad hardware')
        require(r['name']==read(d/'pod.json')['name'] and r['bundle']['manifest']==gate.MANIFEST,'wrong pod')
        log=(d/'host.log').read_text()
        lines=[s for s in log.splitlines() if s.startswith(KEEP)]
        if idx==0:
            require('subprocess.TimeoutExpired' in log and 'smoke.tgz: OK' not in log,'transfer')
            lines.append('subprocess.TimeoutExpired (SSH command omitted)')
        if idx==1:require("No module named 'PIL'" in log,'Pillow bootstrap')
        put(DEST/f'pod{idx+1}.json',dict(run=r,log_sha256=filehash(d/'host.log'),evidence=lines))


def gpu():
    attempts=[read(DEST/f'pod{i}.json') for i in (1,2,3)]
    spent=0.
    for a in attempts:
        r=a['run']
        require(r['terminated'] and not r['training'] and r['mode']=='--smoke-only' and r['bundle']['manifest']==gate.MANIFEST
                and 0<r['rate']<=3.30 and math.isclose(r['estimated'],r['rate']*r['elapsed']/3600),'invalid run')
        spent+=r['estimated']
    earlier=sum(read(REPORT/f)['estimated'] for f in ('initial-hardware.json','hardware.json'))
    require(earlier+spent<5,'estimate exceeds limit')
    latest=attempts[-1]
    run=latest['run']
    require(run['limit_seconds']==1500 and run['bundle']['bootstrap']==filehash(ROOT/'tools/round6_remote.sh'),'wrong bootstrap')
    lines=latest['evidence']
    for mark in ('GPU OK:','Concurrent upload controls passed','Verified 420 files','V4 Round 6 verified','Verified teardown'):
        require(sum(s.startswith(mark) for s in lines)==1,mark)
    stages={key:any(s.startswith(label) for s in lines) for key,label in
            [('sft','SFT passed, checking DPO'),('dpo','DPO passed, reloading')]}
    groups=[json.loads(s.removeprefix('V4_RUST_GROUP ')) for s in lines if s.startswith('V4_RUST_GROUP ')]
    groups_by_kind={g['kind']:g for g in groups}
    require(len(groups)==len(groups_by_kind),'duplicate Rust group')
    for g in groups:
        require(len({len(g[k]) for k in ('rewards','passed','reasons','tokens','ended','answer_sha256')})==1,'group lengths')
    final=[json.loads(s.removeprefix('V4_SMOKE_RESULT ')) for s in lines if s.startswith('V4_SMOKE_RESULT ')]
    require(len(final)<=1,'duplicate smoke result')
    summary=dict(stages=stages,complete=bool(final),accepted=False,
        groups={g['kind']:dict(passed=sum(g['passed']),size=len(g['passed']),varied=g['nonconstant']) for g in groups},
        estimated_continuation=spent,estimated_including_earlier=earlier+spent,all_terminated=True)
    if final:
        stats=final[0]
        require(stats['attempts']==groups and all(stages.values()),'group replay')
        require(stats['temporary_adapter_removed'] and stats['revision']==gate.REVISION and
                stats['receipt']==filehash(DATA/gate.RECEIPT) and stats['bank']==filehash(DATA/gate.BANK),'identity')
        from v4_host_smoke import acceptance
        acc={k:acceptance(groups_by_kind[k],groups_by_kind.get(retry))
             for k,retry in [('build','revision'),('bug_fix','bug_revision')]}
        require(stats['acceptance']==acc,'acceptance mismatch')
        summary.update(acceptance=acc,positive_update_group=stats['positive_update_group'],
                       updates=stats.get('rl_updates',[]),temporary_adapter_removed=True)
        try:check_smoke(stats)
        except (ValueError,RuntimeError) as e:
            require(stats['passed'] is False,'unverified positive smoke')
            summary['blocked_by']=str(e)
        else:summary['accepted']=True
    require(summary['accepted']==bool(run.get('finished')),'controller disagrees')
    return summary


def probe():
    sys.path.insert(0,str(LOCAL))
    import mini_update
    fit,valid=mini_update.selection()
    m=read(DEST/'mini-update.json')
    require(m['source']==filehash(LOCAL/'mini_update.py') and m['revision']==gate.REVISION and
            len(m['updates'])==2 and not m['checkpoint_saved'] and m['trainable_tensors']==14,'wrong probe')
    for group,items in [('train',fit),('validation',valid)]:
        rows=[x['id'] for x in items]
        for when in ['before','after']:
            values=m[when]
            require(all(digest(x)==values[x['id']]['row'] and values[x['id']]['tokens']>0 for x in items),'probe binding')
            avg=sum(values[k]['tokens']*values[k]['nll'] for k in rows)/sum(values[k]['tokens'] for k in rows)
            require(math.isclose(avg,m[group][when]),'loss report')
        require(sum(m['before'][k]['nll']>m['after'][k]['nll'] for k in rows)==m[group]['lower'],'count')
    return dict(train=m['train'],validation=m['validation'])


def diagnostic():
    from score6 import checks
    d=ROOT/'reports/assisted6'
    s=read(d/'scope.answer.json')
    r=read(d/'scope-import/result.json')
    require(r['original']==digest(s) and r['affects_score'] is False and
            r['modified']==sha(s['text'].replace(r['before'],r['after']).encode()),'scope comparison')
    for run in r['grade']['runs']:checks.verify_frames(run['frames'],d/'scope-import/frames')
    return r['grade']['reason']


def permits():
    from runtime.v4_candidate.permit import inspect
    from runtime.v4_local.feedback import file_block
    out={}
    for name,d in [('pilot',ROOT/'reports/rust-prefix'),('replication',ROOT/'reports/rust-replication')]:
        counts=dict(total=0,passed=0,alerts=0,passed_with_alert=0,early_release=0,early_release_with_alert=0)
        for src in sorted(d.rglob('bug_fix-*.answer.json')):
            txt=read(src)['text']
            grade=read(src.with_name(src.name.replace('.answer.json','.grade.json')))
            block=file_block(txt)
            flagged=bool(block and block[0] in ('rs','rust') and inspect(block[1]))
            early=any('slot was released before' in message for message in grade['diagnostics'])
            counts['total']+=1
            counts['passed']+=grade['passed']
            counts['alerts']+=flagged
            counts['passed_with_alert']+=flagged and grade['passed']
            counts['early_release']+=early
            counts['early_release_with_alert']+=early and flagged
        require(counts['total']==(16 if name=='pilot' else 32),'incomplete repair study')
        out[name]=counts
    return out


def verify():
    gate.preflight()
    gate.request_packet()
    for script in ['measure.py','score_examples.py','score_visual.py','rust_prefix.py','replicate.py','permit_control.py']:
        subprocess.run([sys.executable,str(LOCAL/script)],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable,'tests/test_round6_policy.py'],check=True,cwd=ROOT)
    subprocess.run([sys.executable,'tests/test_permit_advisory.py'],check=True,cwd=ROOT)
    summary=dict(gpu=gpu(),mini=probe(),scope=diagnostic(),permits=permits())
    path=DEST/'summary.json'
    if sys.argv[1:]==['--summarize']:put(path,summary)
    if path.exists():require(read(path)==summary,'calculated summary changed')
    print(json.dumps(summary,indent=2))


if __name__=='__main__':
    if sys.argv[1:]==['--capture']:capture()
    verify()
