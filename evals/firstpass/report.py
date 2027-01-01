"""Recount sealed first attempts. Fail on missing, unbound, duplicated or inconsistent evidence."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import re
from infer import HERE, ROOT, sha, digest, inputs, prompt
from seal import validate, verify_controls

PUBLIC=ROOT/'reports/firstpass'
SIZES=dict(fresh=32,frozen=300,long=3,open=12)
VISUAL={'motion','layout','3d','svelte'}


def require(condition,message):
    if not condition:
        raise ValueError(message)


def load_rows(path):
    return list(map(json.loads,path.read_bytes().splitlines()))


def file_sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def bound_rows(records,order,scope):
    require(len(set(order))==len(order),'duplicate expectation '+scope)
    require([r['id'] for r in records]==order,'incomplete, reordered or duplicate row '+scope)


def verify_frames(frames,folder):
    for entry in frames.values():
        name=entry['file']
        require(re.fullmatch(r'[\w-]+\.png',name),'unsafe filename')
        require(file_sha(folder/name)==entry['sha256'],'changed image '+name)
    return len(frames)


def check_repairs():
    folder=PUBLIC/'repairs'
    repairs=json.loads((folder/'checks.json').read_bytes())
    require(repairs['model_updated'] is False,'unexpected model change')
    require(set(repairs['cases'])=={'single_entry','shared_handle','scope_guard','async_output'},'incomplete repairs')
    for key,item in repairs['cases'].items():
        require(item['failure']['passed'] is False,'failure not reproduced')
        require(item['corrected']['passed'] is True and item['corrected']['reward']==1,'repair failed')
        for suffix,field in [('.rs','after'),('.diff','patch')]:
            require(file_sha(folder/(key+suffix))==item[field],'patch mismatch')
    return dict(reproduced=4,patched_sources=4,model_updated=False,source=repairs['source'])


def count(rows):
    n=len(rows)
    hits=sum(r['grade']['passed'] for r in rows)
    return dict(passed=hits,total=n,percent=round(100*hits/n,3),at_token_limit=sum(r['capped'] for r in rows))


def table(rows):
    groups={}
    for r in rows:
        groups.setdefault(r['track'],[]).append(r)
    return {k:count(g) for k,g in groups.items()}


def check_grade(t,r,g):
    require(g['track']==t['track'] and g['submission']==digest(r),'incorrect binding '+t['id'])
    require(g['capped'] is (r['tokens']==r['cap']),'incorrect truncation flag')
    verdict=g['grade']
    require(type(verdict['passed']) is bool and isinstance(verdict['reason'],str),'invalid verdict')


def fresh_detail(t,g,frames):
    verdict=g['grade']
    passed=verdict['passed']
    track=t['track']
    wanted={'rust_build':'cargo_test','rust_repair':'cargo_test','wasm32':'native_test_and_wasm_export','agent':'correct_action'}
    require(passed is (verdict['reason']==wanted.get(track,'behavior_verified')),'inconsistent verdict')
    runs=verdict.get('runs',[])
    if runs or (passed and track in VISUAL|{'shipping','ts_repair'}):
        plain=track in {'shipping','ts_repair'}
        names=['chromium'] if plain or track=='3d' else ['chromium','firefox','webkit']
        scenarios=[(1280,False)] if plain else [(360,False),(1280,False),(360,True)]
        expected={(name,width,reduce) for name in names for width,reduce in scenarios}
        require(len(runs)==len(expected) and {(o['name'],o['width'],o['reduced']) for o in runs}==expected,
                'missing browser matrix '+t['id'])
        problems=bool(verdict.get('warnings'))
        for obs in runs:
            problems|=bool(obs['errors'] or obs['issues'] or obs['network'])
            if passed and not plain:
                require({'initial','end'}<=set(obs['frames']),'missing frames')
                if track in ('3d','motion'):
                    require('back' in obs['frames'] and obs.get('pixel_change'),'missing motion measurements')
                if track=='3d':
                    require(obs['gl']['matrices']>=3 and obs['gl']['perspective']>0 and obs['gl']['draws']>0,'no perspective evidence')
        require(passed is not problems,'inconsistent browser outcome')
    return len(runs),sum(verify_frames(o['frames'],frames) for o in runs)


def verify_extra(folder,key,tasks,bindings):
    extra=load_rows(folder/(key+'-extra.jsonl'))
    selected={t['id'] for t in tasks.values() if key=='open' or t['track'] in ('svelte5','motion_gsap_lenis','sk35_ts','drizzle_sk37')
              or t.get('subkind') in ('svelte','ts')}
    require(len(extra)==len(selected) and {r['id'] for r in extra}==selected,'missing supplemental inspection')
    parts=[]
    for row in extra:
        require(bindings[row['id']]==row['submission'],'diagnostic binding')
        parts.extend(row['parts'])
    svelte=[p for p in parts if p['kind']=='svelte']
    probes=[o for p in svelte for o in p.get('runs',[])]
    return dict(answers=len(extra),svelte_blocks=len(svelte),compiled=sum(p['compiled'] for p in svelte),
                bundled=sum(p['bundled'] for p in svelte),observations=len(probes),
                runtime_errors=sum(bool(o['errors']) for o in probes),
                overflow=sum(bool(o.get('overflow')) for o in probes),
                typed_blocks=sum(p['kind']=='ts' for p in parts),
                syntax_ok=sum(p.get('syntax',False) for p in parts),
                frames=sum(verify_frames(o['frames'],folder/'extra-frames') for o in probes))


def audit_suite(folder,key,pin,tok):
    tasks={t['id']:t for t in inputs(key)}
    meta=json.loads((folder/(key+'.json')).read_bytes())
    require(len(tasks)==SIZES[key] and meta['tasks']==digest(list(tasks.values())),'changed tasks '+key)
    require(meta['model']==pin['repo'] and meta['revision']==pin['snapshot'],'model mismatch')
    require(meta['runner']==file_sha(HERE/'infer.py') and meta['temperature']==0 and meta['attempts']==1
            and meta['suite']==key and meta['thinking'] is False,'wrong settings')
    require(meta['cap']==(6144 if key in ('fresh','open') else 4096),'output limit')
    batches={k:i for i,batch in enumerate(meta['batches']) for k in batch}
    order=[k for batch in meta['batches'] for k in batch]
    require(set(order)==set(tasks),'missing input')
    rows=load_rows(folder/(key+'.jsonl'))
    bound_rows(rows,order,key)
    grades=[] if key=='open' else load_rows(folder/(key+'-grades.jsonl'))
    if key!='open':
        bound_rows(grades,order,key+' grades')
    bindings={}
    frame_count=browsers=0
    for i,r in enumerate(rows):
        t=tasks[r['id']]
        bindings[r['id']]=digest(r)
        require(r['batch']==batches[r['id']] and r['task']==digest(t) and sha(r['text'].encode())==r['response'],'changed response')
        require(0<r['tokens']<=r['cap']==meta['cap'] and r['input_tokens']>0,'incorrect length')
        if tok is not None:
            ids=prompt(tok,t)
            require(digest(ids)==r['prompt'] and len(ids)==r['input_tokens'],'changed model input')
        if grades:
            check_grade(t,r,grades[i])
            if key=='fresh':
                runs,images=fresh_detail(t,grades[i],folder/'frames')
                frame_count+=images
                browsers+=runs
    result=dict(device=meta['device'],attempts_per_task=1,answers=len(rows),task_digest=meta['tasks'],
                answer_digest=digest(rows),max_input_tokens=max(r['input_tokens'] for r in rows),
                at_token_limit=sum(r['cap']==r['tokens'] for r in rows))
    result['unique_tokenized_prompts']=len({r['prompt'] for r in rows})
    result['lengths_by_track']={}
    for track in sorted({t.get('track','visual') for t in tasks.values()}):
        group=[r for r in rows if tasks[r['id']].get('track','visual')==track]
        lengths=[r['input_tokens'] for r in group]
        result['lengths_by_track'][track]=dict(minimum=min(lengths),maximum=max(lengths),
                unique_prompts=len({r['prompt'] for r in group}),tasks=len(group))
    if grades:
        result.update(count(grades),tracks=table(grades),grade_digest=digest(grades),
            failures={g['id']:g['grade']['reason'] for g in grades if not g['grade']['passed']})
        require(not any(g['grade']['reason']=='grader_exception' for g in grades),'unresolved rubric exception')
    if key=='fresh':
        result.update(observations=browsers,frames=frame_count)
        extras=load_rows(folder/'fresh-extra.jsonl')
        bound_rows(extras,order,'independent source diagnostics')
        outcomes={}
        for entry in extras:
            k=entry['id']
            require(entry['submission']==bindings[k],'changed diagnostic source')
            if 'standalone' in entry:
                outcomes[k]=entry['standalone']['status']
            for part in entry['parts']:
                box=folder/'extracted'/k/str(part['index'])/'frames'
                for obs in part['evidence'].get('runs',[]):
                    verify_frames(obs['frames'],box)
        result['independent_source_status']=outcomes
        forwards=json.loads((folder/'forward.json').read_bytes())
        bound_rows(forwards,order,'forward checks')
        require(all(bindings[r['id']]==r['submission'] for r in forwards),'forward binding')
        verified=[r for r in forwards if r['exact_retokenization']]
        result['prefix_checks']=dict(exact=len(verified),positions=sum(r['positions'] for r in verified),
                    lower_than_max=sum(r['lower_than_max'] for r in verified),
                    worst_rank=max(r['max_rank'] for r in verified),
                    max_gap=max(r['max_gap'] for r in verified))
        probes=load_rows(folder/'probes/records.jsonl')
        require(len({p['id'] for p in probes})==len(probes),'duplicate diagnostic')
        for p in probes:
            require(p['submission']==bindings[p['id']] and p['scored'] is False,'unexpected diagnostic credit')
            for obs in p['observed'].get('runs',[]):
                verify_frames(obs['frames'],folder/'probes')
        result['import_probes']=[p['id'] for p in probes if p['imports_changed']]
    if key=='frozen':
        split={k:count([g for g in grades if g['id'].startswith(prefix)]) for k,prefix in [('bench200','b200_'),('stack100','v4s_')]}
        require(split['bench200']['total']==200 and split['stack100']['total']==100,'incorrect split')
        native=load_rows(folder/'native.jsonl')
        expected={k for k,v in tasks.items() if v['track'] in ('rust_2024','wasm32') or v.get('subkind')=='wasm32'}
        require(len(native)==len(expected) and {r['id'] for r in native}==expected and
                all(bindings[r['id']]==r['submission'] for r in native),'compiler coverage incomplete')
        statuses={}
        for flag in [True,False]:
            block=[r for r in native if (r['track']=='rust_2024')==flag]
            statuses['rust' if flag else 'wasm']=dict(Counter(r['status'] for r in block))
        frequencies=Counter(msg for r in native if r['track']=='rust_2024' for msg in
                           {d['message'] for d in r['diagnostics'] if d['level']=='error'})
        audit=[g for g in grades if g['track']=='ship_auditor']
        result['audit_reasons']=dict(Counter(g['grade']['reason'].split(':')[0] for g in audit))
        result['defective_approved']=[g['id'] for g in audit if g['grade']['reason']=='verdict_mismatch:PASS!=FAIL']
        result.update(split=split,compiler=statuses,errors_by_submission=dict(frequencies.most_common(14)))
    if key in ('frozen','open'):
        result['diagnostics']=verify_extra(folder,key,tasks,bindings)
    return result


def recount(base,tok):
    gate=validate()
    require(verify_controls(inputs('fresh'),base/'controls')==gate['controls'],'changed control history')
    pin=json.loads((ROOT/'reports/v4_gpu_cache.json').read_bytes())[0]
    suites={s:audit_suite(base/'runs',s,pin,tok) for s in SIZES}
    return dict(model=pin['repo'],revision=pin['snapshot'],weight_updates=0,training_authorized=False,
                automatic_target_met=all(suites[s]['passed']==SIZES[s] for s in ('fresh','frozen','long')),
                artistic_quality='unscored',controls=64,repairs=check_repairs(),
                lock_sha256=file_sha(HERE/'lock.json'),prompt_hashes_recomputed=tok is not None,suites=suites)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('base',type=Path)
    ap.add_argument('--model',type=Path)
    ap.add_argument('--require-perfect',action='store_true')
    args=ap.parse_args()
    tok=None
    if args.model:
        from mlx_lm.tokenizer_utils import load
        tok=load(args.model)
    result=recount(args.base,tok)
    if tok is not None:
        (PUBLIC/'scores.json').write_text(json.dumps(result,indent=2)+'\n')
    else:
        saved=json.loads((PUBLIC/'scores.json').read_bytes())
        require(result|{'prompt_hashes_recomputed':True}==saved,'score drift')
    for key,r in result['suites'].items():
        print(key,r.get('passed','unscored'),r['answers'])
    if args.require_perfect and not result['automatic_target_met']:
        raise SystemExit(2)
