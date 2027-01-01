"""Build the training view from the sealed base and independently tested workshop sources."""
import argparse,hashlib,json,sys,os,shutil,random
from pathlib import Path
from v4_quality import ROOT,apply_patch,fingerprint,verify_inputs
from v4_diversity_gate import DATA,BANK as BASE_BANK,read,question,metrics,key
import v4_arch_bank as rl_bank
from v4_workshop_cases import FRONT,BACK,SYSTEMS,HERE
from v4_workshop_gate import validate
from v4_engine_units import ENGINES
from v4_similarity import profile,near
import v4_kinetic as kinetic
import v4_practice as practice
import v4_repair_integration as repairs
from v4_lineage import direct
from v4_sft_core import direct as scan,choose,features
sys.path[:0]=[str(ROOT/'evals'),str(ROOT)]
from grade_ship_auditor import validate_auditor_response
from v4_policy import separate_batches

OUT=DATA.parent/'sakae_mini_v4_ready'
REPORT=ROOT/'reports'
CHECK=REPORT/'v4_workshop_checks.json'
BANK=OUT/rl_bank.NAME
RECEIPT='V4_APEX_CORPUS_RECEIPT.json'
F=chr(96)*3
UNITS=[*FRONT,*BACK,*SYSTEMS,*ENGINES]
PASS={'verdict':'PASS','escalation_reason':None,'findings':[],'patches':[],'regression_test_patch':None}
AUDIT='Review only the supplied file against its contract. Return strict JSON with verdict, escalation_reason, findings, patches and regression_test_patch. For a blocker give the exact file, one-based line, evidence, title, severity, impact, a unique verbatim search and replace patch, and a regression check. Leave clean code alone.'
def require(cond,msg):
    if not cond:raise ValueError(msg)
def compact(obj):return json.dumps(obj,separators=(',',':'),ensure_ascii=False)
def digest(raw):return hashlib.sha256(raw).hexdigest()
def write(p,obj):p.write_text(json.dumps(obj,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
def msgs(user,system):
    return [dict(role='system',content=system),dict(role='user',content=user)]
def review(u,src,variant):
    brief=u.brief
    if u in BACK:brief+=' The connection module exports a Drizzle PostgreSQL client and the jobs and events tables. Only locals.user supplies authenticated identity, tenant and role.'
    request=['Check this proposed change before release.','Is this file safe to ship? Inspect behavior and edge cases.','Audit the change for a reproducible regression.'][variant%3]
    return msgs(request+'\nContract: '+brief+'\nFile: '+chr(96)+u.path+chr(96)+'\n'+F+'\n'+src+'\n'+F,AUDIT)
def finding(u,n,reverse=False):
    name,good,bad,issue,test=u.tests[n]
    src=u.mutated(n)
    if reverse:src,good,bad=u.source,bad,good
    idx=src.index(bad)
    line=src.count('\n',0,idx)+1
    evidence=src.splitlines()[line-1].strip()
    title=issue.split('.')[0]
    obj=dict(PASS,verdict='FAIL',findings=[dict(file=u.path,line=line,severity='blocker',title=title,evidence=evidence,impact=issue)],
             patches=[dict(file=u.path,search=bad,replace=good)],regression_test_patch=test)
    require(not validate_auditor_response(obj) and evidence,'bad review '+u.name)
    require(apply_patch(review(u,src,0)[1]['content'],obj)==(u.mutated(n) if reverse else u.source),'wrong patch '+u.name)
    return obj
def additions():
    supervised=[]
    preferences=[]
    ledger={}
    for i,u in enumerate(UNITS):
        lang='rust' if u in SYSTEMS else 'svelte' if u in FRONT else 'ts'
        domain='rust_2024' if lang=='rust' else 'svelte5' if lang=='svelte' else 'sk35_ts' if u in BACK else 'graphics'
        intro='Implement one complete, strict, production-quality file. Preserve accessibility, lifecycle and error contracts. Return a single fenced source block.'
        spec='Implement '+u.path+'. '+u.brief
        if u in SYSTEMS:spec+=' Use safe Rust 2024 with inline executable regression tests.'
        if u in BACK:
            shared=(HERE/'server/connection.ts').read_text().split('const host=')[0]
            spec+='\nUse db from ./connection.ts (Drizzle with PostgreSQL). Shared application types and schema:\n'+F+'ts\n'+shared+F
        if u.name=='Reef':
            spec+=' A previous build called renderer.dispose() but left four textures and three framebuffers per mount without explicit deletion. This canvas owns its context exclusively. Release the private context on final unmount when supported, without losing it during a motion preference change.'
        if u in FRONT:
            paths=[f'workshop/{u.name}-{w}.png' for w in (390,1280)]
            spec+=' The app uses Svelte 5 runes with strict TypeScript, global border-box sizing and zero body margin. Match the composition and typography in the mobile and desktop references. Keep the scene interactive and responsive.'
            spec=[dict(type='image',image=p) for p in paths]+[dict(type='text',text=spec)]
        if u in ENGINES:
            spec+='\nMeet these behavioral tests. The test module is imported as m.\n'+'\n'.join(u.checks)
        def sft(label,messages,text,kind):
            supervised.append(dict(id='ready_'+u.name+'_'+label,domain=domain,mode='instruct',pillar=kind,
                messages=messages+[dict(role='assistant',content=text)]))
        sft('implement',msgs(spec,intro),F+lang+'\n'+u.source+'\n'+F,'runtime_'+domain)
        if u in FRONT:supervised[-1]['images']=paths
        sft('review',review(u,u.mutated(1),i+2),compact(finding(u,1)),'ship_auditor')
        for reject in [True,False]:
            label='fix' if reject else 'clean'
            text=u.mutated(0) if reject else u.source
            critique=finding(u,0,reverse=not reject)
            chosen,other=(critique,PASS) if reject else (PASS,critique)
            preferences.append(dict(id='ready_'+u.name+'_'+label,category='ship_auditor_contrastive',
                prompt_messages=review(u,text,i+int(reject)),chosen=compact(chosen),rejected=compact(other)))
        ledger[u.name]=dict(source=digest(u.source.encode()),mutations={t[0]:digest(u.mutated(j).encode()) for j,t in enumerate(u.tests)})
    return supervised,preferences,ledger

def merged_bytes(name,extra):
    base=(DATA/name).read_bytes()
    require(base.endswith(b'\n'),name)
    return base+b''.join((compact(x)+'\n').encode() for x in extra)

def parent_corpus():
    from v4_variety import rebuild
    base=verify_inputs(DATA,BASE_BANK)
    validate(json.loads(CHECK.read_text()))
    s,d,ledger=additions()
    return base,{'sft_train.jsonl':rebuild(merged_bytes('sft_train.jsonl',s)),
        'sft_valid.jsonl':(DATA/'sft_valid.jsonl').read_bytes(),'dpo_v4_train.jsonl':merged_bytes('dpo_v4_train.jsonl',d)},ledger

def pattern_corpus():
    from v4_patterns import rebuild
    base,blobs,ledger=parent_corpus()
    return base,rebuild(blobs),ledger

def corpus():
    from v4_arch import rebuild
    base,blobs,ledger=pattern_corpus()
    return base,extend(rebuild(blobs)),ledger

def extend(blobs):
    train=blobs['sft_train.jsonl']
    rust,_=repairs.build(train)
    added=rust+kinetic.rows()
    require(len(added)==56 and len({r['id'] for r in added})==56,'Missing repair or design case')
    return dict(blobs,**{'sft_train.jsonl':practice.append(train+b''.join((compact(r)+'\n').encode() for r in added))})

def artwork():
    return {f'workshop/{u.name}-{w}.png':REPORT/f'v4_browser/workshop-{u.name}-{w}.png'
            for u in FRONT for w in (390,1280)} | kinetic.artwork()

def make_receipt(base,blobs,ledger):
    _,proof=repairs.build(repairs.parent_bytes(blobs['sft_train.jsonl']))
    resp=dict(schema='sakae-mini-v4-ready-6',practice=practice.verified()[1],rust_repair=proof,kinetic=fingerprint(kinetic.PROOF),architecture=fingerprint(REPORT/'v4_architecture.json'),patterns=fingerprint(REPORT/'v4_patterns.json'),variety=fingerprint(REPORT/'v4_variety.json'),parent=fingerprint(DATA/RECEIPT),workshop=fingerprint(CHECK),
              rlvr_sha256=digest(rl_bank.verified()),rlvr_evidence=fingerprint(rl_bank.REPORT),images=base['images']|{k:fingerprint(p) for k,p in artwork().items()},new_units=ledger)
    for split in ('train','valid'):
        blob=blobs['sft_'+split+'.jsonl']
        resp['final_'+split+'_rows']=len(blob.splitlines())
        resp[split+'_sha256']=digest(blob)
        resp['post_audit_'+split]=dict(passed=True,sha256=digest(blob),base_audit=base['post_audit_'+split]['sha256'],
            workshop_checks=fingerprint(CHECK) if split=='train' else None)
    resp.update(dpo_sha256=digest(blobs['dpo_v4_train.jsonl']),dpo_pairs=len(blobs['dpo_v4_train.jsonl'].splitlines()))
    return resp

def analyze(folder):
    train,valid,dpo=[read(folder/k) for k in ('sft_train.jsonl','sft_valid.jsonl','dpo_v4_train.jsonl')]
    bank=read(folder/rl_bank.NAME)
    for group in (train,valid,dpo,bank):require(len(group)==len({r['id'] for r in group}),'duplicate ID')
    require(len({key(question(r)) for r in dpo})==len(dpo),'duplicate DPO prompts')
    changed=set(load(REPORT/'v4_architecture.json')['updated'])
    new=[r for r in train+dpo if r['id'] in changed or r['id'].startswith(('ready_','refit_','pattern_','repair_','kinetic_','practice_'))]
    require(len(new)==4637 and sum(r['id'].startswith('pattern_') for r in new)==3416,'incomplete additions')
    from v4_variety import scrubbed
    require(not scrubbed(train),'supervised overlap ignoring image metadata')
    from v4_arch import prompts,peers
    require(not any(peers(train+dpo,'code').values()),'shared target, code or structure')
    overlap=prompts(train+dpo+bank)
    require(not any(overlap.values()),'similar training prompts')
    frozen=[r for name in ['sakae_bench_200_v1','sakae_stack_100_v4','v4_visual_holdouts','v4_transfer_holdouts','ship_auditor_bench_v2_2026']
            for r in read(ROOT/f'evals/benchmarks/{name}.jsonl')]
    for group,held in [(train+dpo+bank,frozen),(new+bank,valid)]:
        hits=[(i,j) for i,j,_ in near([question(r) for r in group+held]) if i>=len(group)>j]
        require(not hits,'training/held-out neighbor '+str(hits[:3]))
    print('Validation and frozen prompt separation passed',flush=True)
    stats=profile(train,valid,dpo,bank)
    prior=json.loads((REPORT/'v4_similarity.json').read_text())['after']
    require(set(stats['exclude_from_independent_panel'])<=set(prior['exclude_from_independent_panel'])
            and set(prior['clean_calibration'])<=set(stats['clean_calibration']),'new validation overlap')
    stats['eligible_clean_calibration']=stats['clean_calibration']
    stats['clean_calibration']=prior['clean_calibration']
    # Record the actual scan, while freezing the selection panel across experiments.
    stats['checkpoint_exclusions']=prior['exclude_from_independent_panel']
    require(not stats['training']['sft']['neighbors'],'supervised near duplicates')
    info,degrees=direct(dpo)
    require(not degrees and not stats['training']['dpo']['neighbors'],'joint DPO overlap')
    receipt=fingerprint(folder/RECEIPT)
    sim=folder/'similarity.json'
    write(sim,dict(receipt=receipt,after=stats,frozen_checked=len(frozen),new_checked=len(new),training_prompts=len(train+dpo+bank),prompt_edges=overlap,scrubbed_sft_edges=0,near_frozen_prompts=[],dpo=info))
    print('DPO independent scan',info,flush=True)
    graph=scan(train)
    images=json.loads((folder/RECEIPT).read_text())['images']
    attrs={r['id']:features(r,images) for r in train}
    core=choose(graph,attrs)
    require(all(not graph[k]&core for k in core),'core collision')
    require(all(r['id'] in core for r in train if r['id'].startswith(('ready_','repair_','kinetic_','practice_'))),'missing new core example')
    require({k:len(v) for k,v in graph.items() if v}==stats['training']['sft']['neighbors'],'index discrepancy')
    write(folder/'core.json',dict(receipt=receipt,similarity=fingerprint(sim),core=dict(rows=len(core),edges=0),
        full=dict(rows=len(train),edges=sum(map(len,graph.values()))//2,comparisons=len(train)*(len(train)-1)//2),
        keep=[r['id'] for r in train if r['id'] in core],deferred={k:sorted(graph[k]&core) for k in sorted(graph.keys()-core)}))
    print('SFT',len(train),'valid',len(valid),'preferences',len(dpo),'core',len(core),flush=True)

def materialize(folder):
    base,blobs,ledger=corpus()
    folder.mkdir(exist_ok=False)
    for k,v in blobs.items():(folder/k).write_bytes(v)
    shutil.copytree(DATA/'vlm_images',folder/'vlm_images')
    (folder/'vlm_images/workshop').mkdir()
    for k,p in artwork().items():shutil.copyfile(p,folder/'vlm_images'/k)
    (folder/rl_bank.NAME).write_bytes(rl_bank.verified())
    write(folder/RECEIPT,make_receipt(base,blobs,ledger))
    verify_inputs(folder,folder/rl_bank.NAME)
    analyze(folder)




TOKENS=REPORT/'v4_ready_tokens.json'
RUNS=REPORT/'v4_ready_runs.json'

def load(path):
    return json.loads(path.read_bytes())

def manifest(folder):
    paths=sorted(folder.rglob('*'))
    require(not folder.is_symlink() and not any(p.is_symlink() for p in paths),'Non-portable training package')
    return {str(p.relative_to(folder)):fingerprint(p) for p in paths if p.is_file()}

def check_runs(data,receipt,token,runs):
    s,d,r=runs
    require(all(x['dry_run_ok'] is True for x in runs),'Dry run failed')
    require((s['train_rows'],s['valid_rows'],s['density_adjusted_rows'],s['selection_rows'],
             s['vlm_images_resolved'])==(5215,547,0,424,340),'SFT schedule')
    require(d['sha256']==receipt['dpo_sha256'] and d['density_adjusted_pairs']==0
            and d['num_pairs']==d['tokenized_pairs']==receipt['dpo_pairs']
            and d['max_length']==token['dpo']['max_length'],'DPO rehearsal')
    require(r['bank_sha256']==receipt['rlvr_sha256'] and r['num_prompts']==192 and r['browser_grounded_audits']==r['numeric_witnesses']==32
            and len(set(r['first_6_scheduled_tracks']))==6 and not r['frozen_bench_leaks'],'RL rollout coverage')
    prior=os.environ.get('SAKAE_V4_SIMILARITY')
    try:
        os.environ['SAKAE_V4_SIMILARITY']=str(data/'similarity.json')
        profile=load(data/'similarity.json')['after']
        for split,filename,run,seed in [('sft','sft_train.jsonl',s,20261214),('dpo','dpo_v4_train.jsonl',d,20261229)]:
            rows=read(data/filename)
            random.Random(seed).shuffle(rows)
            tail=data/'core.json' if split=='sft' else None
            n=round(len(rows)*1.5) if tail else len(rows)
            plan,layout=separate_batches(rows,profile,split,16,n,distinct_tail=tail)
            require(layout==run['batch_conflicts'] and not layout['after'] and not layout.get('tail_edges')
                    and not layout.get('tail_outside_core') and {x['id'] for x in plan[:len(rows)]}==
                    {x['id'] for x in rows},'Schedule drift '+split)
    finally:
        if prior is None:os.environ.pop('SAKAE_V4_SIMILARITY',None)
        else:os.environ['SAKAE_V4_SIMILARITY']=prior

def check_tokens(token,receipt,stamp):
    require(token['receipt']==stamp and token['tokenizer']==load(REPORT/'v4_token_audit.json')['tokenizer'],
            'Wrong processor or corpus')
    for split in ('train','valid'):
        t=token[split]
        require(t['rows']==receipt['final_'+split+'_rows'] and t['min_labels']>0 and not t['filtered']
                and t['max_length']<=24576,'Dropped or invalid '+split+' sequence')
    require(token['train']['images']+token['valid']['images']==token['image_positions_verified']==340 and token['train']['above_20k']>=160
            and token['rlvr']['count']==192 and token['dpo']['pairs']==receipt['dpo_pairs']
            and token['dpo']['max_length']<=20480 and len(token['stress'])==3
            and min(token['stress'].values())>=20000,'Incomplete processor coverage')
    probes=token['host_probes']
    require(all(probes[k]['length']==token[k]['max_length'] for k in ('train','dpo'))
            and probes['vision']['length']>=10282,'Invalid host examples')

def check_endpoints(doc):
    require(doc['bundle']==fingerprint(REPORT/'v4_browser/interaction-lab.html') and not doc['errors']
            and len(doc['results'])==doc['matched']==123,'missing interaction replay')
    for i,entry in enumerate(doc['results']):
        animated,instant=entry['animated'],entry['instant']
        require(entry['index']==i and animated['frames']>=2 and instant['frames']==0
                and animated['initial']!=animated['end']
                and all(animated[k]==instant[k] for k in ['initial','end','pixels']),
                'animation endpoint mismatch '+str(i))

def verify_material(folder):
    check_endpoints(load(REPORT/'v4_interaction_stability.json'))
    from v4_remount import validate as check_remount
    check_remount(load(REPORT/'v4_remount.json'))
    receipt=verify_inputs(folder,folder/rl_bank.NAME)
    base,blobs,ledger=corpus()
    require(receipt==make_receipt(base,blobs,ledger),'Training rows differ from verified sources')
    stamp=fingerprint(folder/RECEIPT)
    sim=load(folder/'similarity.json')
    core=load(folder/'core.json')
    require(stamp==sim['receipt']==core['receipt'] and core['similarity']==fingerprint(folder/'similarity.json'),
            'Wrong schedule inputs')
    n=receipt['dpo_pairs']
    size=receipt['final_train_rows']
    require((size,n,len(receipt['images']))==(5215,1881,268) and len(ledger)==26,'Missing supervision')
    require(sim['prompt_edges']==dict(full=0,text=0) and sim['training_prompts']==7288 and sim['new_checked']==4637 and sim['scrubbed_sft_edges']==0 and sim['frozen_checked']==382 and not sim['near_frozen_prompts']
            and sim['dpo']==dict(comparisons=n*(n-1)//2,edges=0,flagged=0)
            and sim['after']['training']['dpo']['shared_both']==0,'Overlap or unverified coverage')
    require(core['full']==dict(rows=size,comparisons=size*(size-1)//2,edges=0)
            and core['core']==dict(rows=size,edges=0) and not core['deferred']
            and core['keep']==[r['id'] for r in read(folder/'sft_train.jsonl')]
            and sim['after']['training']['sft']==dict(neighbors={},separate={},shared_both=0,max_neighbors=0)
            and sim['after']['clean_calibration']==load(REPORT/'v4_similarity.json')['after']['clean_calibration']
            and sim['after']['checkpoint_exclusions']==load(REPORT/'v4_similarity.json')['after']['exclude_from_independent_panel'],'Invalid core')
    token=load(TOKENS)
    check_tokens(token,receipt,stamp)
    return receipt,token

def counts(folder):
    result=metrics(read(folder/'sft_train.jsonl'),read(folder/'sft_valid.jsonl'),
                   read(folder/'dpo_v4_train.jsonl'),read(folder/rl_bank.NAME))
    require(result['dpo']['pair_forms']==result['dpo_prompt_forms']==1881 and result['clean_preferences']==86
            and result['dpo_noncanonical']['visible_forms']==1795
            and all(result[s+'_to_valid']==0 for s in ['sft','dpo','rlvr']),'Diversity or split regression')
    return result

def check_app(app,stamp):
    require(app['receipt']==stamp and app['passed'] is True and app['gallery']==10
            and app['lock']==fingerprint(ROOT/'toolchains/v4/web/pnpm-lock.yaml')
            and len(app['results'])==8 and {r['width'] for r in app['results']}=={320,390,768,1440}
            and len({(r['width'],r['reducedMotion']) for r in app['results']})==8
            and not any(r['overflow'] or r['errors'] or r['violations'] for r in app['results']),
            'Combined app failed')

def record(directory):
    import re
    files=manifest(OUT)
    require(files==manifest(directory/'rebuild') and len(files)==275,'Reproduction failed')
    audit=load(directory/'reports/v4_exhaustive_e2e_audit.json')
    previous=load(REPORT/'v4_exhaustive_e2e_audit.json')
    stable=lambda doc:{k:v for k,v in doc.items() if k!='elapsed_sec'}
    require(audit['passed'] and stable(audit)==stable(previous),'Base rerun changed')
    log=(directory/'current.log').read_text().strip().splitlines()[-1]
    require(re.fullmatch(r'\d+ passed(?:, \d+ warnings?)? in [\d.]+s(?: \(.+\))?',log) is not None,'Incomplete test suite '+log)
    grader_log=(directory/'evaltests').read_text().strip().splitlines()[-1]
    require(grader_log.startswith('21 passed in '),'Grader tests incomplete')
    redteam=(directory/'redteam').read_text().strip()
    require('gold=14/14 PASS, negative=14/14 FAIL' in redteam,'Red team controls')
    receipt,token=verify_material(OUT)
    runs=[load(directory/('dry'+k)) for k in 'SDR']
    check_runs(OUT,receipt,token,runs)
    app=load(directory/'appcheck/reports/v4_e2e_browser_build_gate.json')
    check_app(app,fingerprint(OUT/RECEIPT))
    result=dict(app=app,receipt=fingerprint(OUT/RECEIPT),rebuilt_files=len(files),files=files,token_audit=fingerprint(TOKENS),
                dry_runs=runs,coverage=counts(OUT),base_replay=audit,tests=log,grader_tests=grader_log,redteam=redteam,
                cuda_tested=False,training_started=False)
    write(RUNS,result)

def verify(folder=OUT):
    info=load(RUNS)
    require(info['files']==manifest(folder) and len(info['files'])==info['rebuilt_files']==275,
            'Changed package or unverified rebuild')
    receipt,token=verify_material(folder)
    require(info['receipt']==fingerprint(folder/RECEIPT) and info['token_audit']==fingerprint(TOKENS),
            'Stale V4 run record')
    check_app(info['app'],info['receipt'])
    check_runs(folder,receipt,token,info['dry_runs'])
    require(info['coverage']==counts(folder),'Training coverage changed')
    print('Combined V4 verified. 5,215 training rows, 547 validation rows, 1,881 preferences and 192 RL prompts.')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['build','verify','record'])
    parser.add_argument('path',type=Path,nargs='?')
    args=parser.parse_args()
    if args.action=='build':materialize(args.path or OUT)
    elif args.action=='record':
        if not args.path:parser.error('record requires a replay directory')
        record(args.path)
    else:verify(args.path or OUT)

