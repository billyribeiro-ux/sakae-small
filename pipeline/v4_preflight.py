"""Verify local evidence against the published training package before a GPU run."""
from pathlib import Path
import argparse
import json
import re
import tomllib
from v4_quality import ROOT, verify_inputs, fingerprint, preference_repairs, normalized, prompt
from v4_inherited_rust import quarantined

LOCK=ROOT/'toolchains/v4/release.json'
KIT=LOCK.parent
DATA=ROOT/'data/sakae_mini_v4_apex'
BANK=DATA.parent/'rlvr_v3_prompts.jsonl'
REPORTS=ROOT/'reports'


def collect():
    paths=[DATA/'V4_APEX_CORPUS_RECEIPT.json',BANK]
    for pattern in ['V4_PLAN.md','v4_policy.py','sft.py','evals/sakae_small_promotion_gate.py','dpo_train_v4.py','rlvr_grpo_v[23].py','export_mlx6.py',
                    'runpod_v4_apex_pipeline.sh','SAKAE_LOCK_*.json','pipeline/*v4*.py','pipeline/v4_workshop/**/*','pipeline/v4_motion_studies/*','evals/test_grade_ship_auditor.py','evals/test_sakae_small_promotion_gate.py','data/sakae_mini_v4_ready/*.json*','data/sakae_mini_v4_rust_repair_replay/*.json*','data/sakae_mini_v4_firstpass_candidate/*.json*',
                    'tools/rehearse_v4_additions.py','tools/audit_v4_local.py','pipeline/v4_mined_index.json','pipeline/v4_mined_sources.json',
                    'pipeline/sakae_clean_v1_generators.py','evals/verify_forge_acp_greenfield_e2e.py',
                    'evals/run_sab70_pass2.py','evals/run_sakae_small_full_eval.py','evals/compare_sakae_exports.py','evals/grade_sakae_exports.py',
                    'pipeline/v4_examples/*.svelte','pipeline/v4_apps/**/*.svelte','evals/v4_*.py','runtime/*.py','runtime/references/*.svelte','pipeline/lora_pareto_soup.py','pipeline/build_rlvr_v3_prompts.py',
                    'pipeline/redteam_dataset_audit.py','evals/*grader.py','evals/grade_ship_auditor.py',
                    'evals/build_sakae_*.py','evals/run_sakae_*v4.py','evals/run_sakae_bench_200.py',
                    'evals/redteam_agentic_gate.py','evals/run_20k_qwen_stress_replay.py',
                    'evals/benchmarks/*.jsonl','evals/benchmarks/*LOCK.json','reports/v4_*.json',
                    'toolchains/v4/*_canon/Cargo.*','toolchains/v4/*_canon/src/lib.rs',
                    'toolchains/v4/*.lock','toolchains/v4/requirements.txt','toolchains/v4/versions.json',
                    'toolchains/v4/study/*.*','toolchains/v4/web/*.*','reports/v4_browser/architecture.html','reports/v4_browser/panels.html','reports/v4_browser/field.html','reports/v4_browser/interaction-lab.html','reports/v4_browser/index.html','reports/v4_browser/studies.html','reports/v4_browser/field-notes.html','reports/v4_references/*.png','reports/v4_browser/*.png','rlvr_grpo.py','tests/test_v4*.py']:
        paths.extend(p for p in ROOT.glob(pattern) if p.is_file() and not p.name.startswith('.'))
    return {str(p.relative_to(ROOT)):fingerprint(p) for p in sorted(set(paths))}


RUST_DRIVERS = (
    'pipeline/v4_rust_coverage.py', 'pipeline/v4_rust_repair.py', 'pipeline/v4_rust_fixture.py',
    'pipeline/v4_rust_probe.py', 'pipeline/v4_smoke_worker.py', 'pipeline/v4_smoke_relay.py',
    'evals/sakae_stack_100_grader.py', 'evals/sakae_bench_200_grader.py',
    'toolchains/v4/rust_2024_canon/Cargo.toml', 'toolchains/v4/rust_2024_canon/Cargo.lock',
    'data/sakae_mini_v4_ready/rlvr_v4_prompts.jsonl',
)


def verify_rust_coverage(record):
    from v4_smoke_relay import contracts
    required={k for k,t in json.loads(contracts()).items() if t['track']=='rust_2024'}
    targets=dict(comments='incomplete_rust_contract',unused='untested_rust_entrypoint',called='cargo_test_ok')
    if (record['drivers']!={p:fingerprint(ROOT/p) for p in RUST_DRIVERS}
            or len(required)!=32 or record['results']!={k:targets for k in required}
            or not re.fullmatch(r'sha256:[a-f0-9]{64}',record['image'])):
        raise ValueError('Rust operation coverage evidence incomplete or stale')


def verify_additions(cpu, proof, coverage):
    import math
    from v4_repair_integration import REPLAY
    split=ROOT/'data/sakae_mini_v4_ready'
    original=json.loads((REPLAY/'cargo.json').read_bytes())
    if proof!=dict(original,image=coverage['image']):
        raise ValueError('Rust repair proof mismatch')
    expected={r['id']:len(r.get('images',[])) for r in map(json.loads,(split/'sft_train.jsonl').read_bytes().splitlines())
              if r['id'].startswith(('repair_','kinetic_','practice_'))}
    actual=cpu['rows']
    if (cpu['receipt']!=fingerprint(split/'V4_APEX_CORPUS_RECEIPT.json')
            or cpu['script']!=fingerprint(ROOT/'tools/rehearse_v4_additions.py')
            or cpu['saved_weights'] is not False or len(expected)!=72
            or expected!={key:x['images'] for key,x in actual.items()}
            or not all(0<x['labels']<x['tokens']<=24576 for x in actual.values())
            or [b['rows'] for b in cpu['batches']]!=[16,16,12,12,16]
            or sum(x['labels'] for x in actual.values())!=sum(b['labels'] for b in cpu['batches'])
            or not all(math.isfinite(b[k]) and b[k]>0 for b in cpu['batches'] for k in ('loss','norm'))):
        raise ValueError('Stale or incomplete local optimizer test')


def verify(data,bank):
    coverage=json.loads((REPORTS/'v4_rust_coverage.json').read_text())
    verify_rust_coverage(coverage)
    verify_additions(json.loads((REPORTS/'v4_additions_cpu.json').read_bytes()),
                     json.loads((REPORTS/'v4_active_repair_replay.json').read_bytes()),coverage)
    receipt=verify_inputs(data,bank)
    # Full lineage is checked when sealing. A pod only needs the locked evidence.
    lineage=json.loads((REPORTS/'v4_inherited_rust.json').read_text())
    failed={rid for r in lineage['checks'] if not r['passed'] for rid in r['rows']
            if not lineage['projects'].get(rid,{}).get('passed')}
    if receipt['quarantined_rust_ids']!=sorted(failed):
        raise ValueError('Inherited Rust report mismatch')
    digest=fingerprint(data/'V4_APEX_CORPUS_RECEIPT.json')
    for name in ['exhaustive_e2e_audit','e2e_browser_build_gate','repairs','token_audit','contracts','integrations','diversity','gallery','scroll','similarity','sft_core','rebuild','regression','capabilities','routes']:
        doc=json.loads((REPORTS/f'v4_{name}.json').read_text())
        if doc['receipt']!=digest or doc.get('passed',True) is not True:
            raise ValueError('Stale evidence '+name)
        if name=='e2e_browser_build_gate' and (doc['lock']!=fingerprint(KIT/'web/pnpm-lock.yaml')
            or len(doc['results'])!=8 or any(x['errors'] or x['violations'] or x['overflow'] for x in doc['results'])):
            raise ValueError('Browser gate')
        if name=='token_audit' and (any(doc[s]['rows']!=receipt[f'final_{s}_rows'] or doc[s]['filtered'] for s in ('train','valid'))
            or [doc[key]['count'] for key in ('bench','stack','visual','transfer')]!=[200,100,6,6]
            or len(doc['stress'])!=3 or min(doc['stress'].values())<20000):
            raise ValueError('Tokenizer coverage')
        if name=='token_audit' and (doc['dpo']['pairs']!=receipt['dpo_pairs']
            or doc['rlvr']['count']!=192 or doc['train']['above_20k']<160 or doc['train']['max_length']>24576
            or doc['train']['images']+doc['valid']['images']!=314 or doc['dpo']['max_length']>20480):
            raise ValueError('Token coverage regression')
        if name=='exhaustive_e2e_audit':
            for field,count in {'dpo_pairs_verified':1829,'dpo_chosen_svelte564_0warn':488,
                'dpo_rejected_svelte564_compiled':281,'v4_sft_wasm32_live_checks':64,
                'v4_sft_rust_live_cargo_tests':307,'dpo_chosen_rust_live_cargo_tests':144,
                'ts71_ast_blocks_verified':1782,'ship_auditor_contract_verified':516}.items():
                if doc[field].split()[0]!=f'{count}/{count}':raise ValueError('Coverage regression '+field)
        if name=='routes':
            if (doc['lock']!=fingerprint(KIT/'web/pnpm-lock.yaml') or doc['driver']!=fingerprint(KIT/'web/routes.cjs')
                or set(doc['apps'])!={'current','beacon'} or len(doc['shots'])!=12
                or any(fingerprint(REPORTS/'v4_browser'/k)!=v for k,v in doc['shots'].items())):
                raise ValueError('Route build drift')
            for results in doc['apps'].values():
                if (len(results)!=9 or any(r['errors'] or not r['passed'] for r in results)
                    or {(r['engine'],r['width']) for r in results}!={(e,w) for e in ('chromium','webkit','firefox') for w in (320,390,1440)}):
                    raise ValueError('Multi-route coverage incomplete')
        if name=='capabilities':
            if (doc['published']!={'sft_train':dict(release=64,transaction=31,http=32,gpu=48),
                                   'dpo_v4_train':dict(release=224,transaction=18,http=224,gpu=175)}
                or doc['axum']!=dict(correct=256,controls=256,requests=3584)
                or doc['shipping']!=dict(patched=256,caught=256)
                or any(doc['postgres'][k]!=189 for k in ('checked','controls','rollbacks','races','tenant','stale','denied'))
                or {r['browser'] for r in doc['wgsl']}!={'chromium','webkit'}
                or any((r['checked'],r['detected'],r['samples'])!=(256,256,67) or r['worst']>=r['minBroken'] for r in doc['wgsl'])
                or len(doc['drivers'])!=6 or any(fingerprint(ROOT/k)!=v for k,v in doc['drivers'].items())):
                raise ValueError('Missing runtime evidence')
        if name=='contracts':
            if sum(doc['published'].values())!=receipt['dpo_pairs']:raise ValueError('Missing preference controls')
            for field,expected in {'motion_edits':300,'dpo_clean':60,'dpo_repairs':240,'sft_repairs':180,
                'rust_regressions_detected':300,'failing_ts_controls':960,'passing_ts_cases':780,'long_context_edits':160}.items():
                if doc[field]!=expected:raise ValueError('Missing contract checks '+field)
        if name=='integrations' and (doc['kit']!=144 or doc['wasm']!=60 or doc['shaders']!=144 or len(doc['results'])!=144):
            raise ValueError('Insufficient integration coverage')
        if name=='rebuild' and (doc['bank']!=fingerprint(bank) or doc['files']!=247):
            raise ValueError('Rebuild drift')
        if name=='regression':
            sft,dpo,rl=doc['dry_runs']
            if (not all(run['dry_run_ok'] for run in doc['dry_runs']) or
                rl['browser_grounded_audits']!=32 or rl['numeric_witnesses']!=32 or
                any(x['batch_conflicts']['after'] or x['batch_conflicts']['width']!=16 or x['batch_conflicts']['exposures']!=n
                    for x,n in [(sft,7636),(dpo,1829)]) or
                sft['density_adjusted_rows']!=1475 or sft['selection_rows']!=424 or
                dpo['density_adjusted_pairs']!=0 or dpo['tokenized_pairs']!=receipt['dpo_pairs']
                or dpo['sha256']!=receipt['dpo_sha256'] or rl['num_prompts']!=192):
                raise ValueError('Missing trainer dry run')
        if name=='sft_core':
            visible=set(doc['keep'])
            omitted=doc['deferred']
            ids={json.loads(line)['id'] for line in (data/'sft_train.jsonl').read_text().splitlines()}
            if (doc['similarity']!=fingerprint(REPORTS/'v4_similarity.json')
                or len(visible)!=len(doc['keep']) or visible & omitted.keys() or visible | omitted.keys()!=ids
                or doc['full']['comparisons']!=len(ids)*(len(ids)-1)//2 or doc['full']['edges']!=6505
                or len(visible)!=doc['core']['rows'] or doc['core']['edges'] or len(visible)<len(ids)//2):
                raise ValueError('Invalid SFT subset')
            adjacent={k:set() for k in ids}
            pairs=json.loads((REPORTS/'v4_similarity.json').read_text())['after']['training']['sft']['separate']
            for k,partners in pairs.items():
                for p in partners:
                    adjacent[k].add(p)
                    adjacent[p].add(k)
            if (any(adjacent[k]&visible for k in visible) or
                any(not v or set(v)!=adjacent[k]&visible for k,v in omitted.items())):
                raise ValueError('Incorrect SFT subset membership')
        if name=='similarity':
            stats=doc['after']
            transition=doc['transition']
            if (stats['near_frozen_prompts'] or len(transition['by_id'])!=965
                or transition['flagged_outcomes']!=dict(retired=524,reworked=336,retained_without_neighbor=105)
                or transition['previous']!=dict(comparisons=1464616,edges=4091,flagged=965)
                or transition['current']!=dict(comparisons=1671706,edges=0,flagged=0)
                or any(not stats['training'][k]['separate'] for k in ('sft','dpo'))):
                raise ValueError('Unverified near-copy transition')
            if (stats['valid_without_nearby']!=394 or len(stats['clean_calibration'])!=30 or
                any(stats['training'][k]['shared_both']!=n for k,n in [('sft',1475),('dpo',0)])):
                raise ValueError('Stale training neighborhood')
        if name=='scroll' and (doc['html']!=fingerprint(REPORTS/'v4_browser/field-notes.html')
            or doc['web_lock']!=fingerprint(KIT/'web/pnpm-lock.yaml') or doc['errors'] or len(doc['shots'])!=2
            or [(x['width'],x['checked'],x['caught'],x['ticker']) for x in doc['sizes']]!=[(1280,64,32,1),(390,64,32,1)]):
            raise ValueError('Scroll regression')
        if name=='gallery' and (doc['html']!=fingerprint(REPORTS/'v4_browser/studies.html')
            or doc['targets']!=420 or doc['errors'] or len(doc['shots'])!=2):
            raise ValueError('Gallery regression')
        if name=='diversity':
            after=doc['after']
            if (after['sft_prompt_forms']<4906 or after['sft_answer_forms']<4226 or after['clean_preferences']!=60
                or after['dpo']['visible_forms']<1770 or after['dpo']['chosen_forms']<1770
                or after['dpo']['token_shapes']<1512 or after['rlvr_prompt_forms']!=192 or after['dpo_prompt_forms']!=1829
                or after['sft_shared_code_blocks'] or after['dpo_code_in_validation'] or after['distinct_long_edits']!=160
                or after['frozen_exact_prompt_hits'] or after['dpo']['pairs']!=receipt['dpo_pairs']):
                raise ValueError('Diversity or isolation regression')
    numeric=json.loads((REPORTS/'v4_numerics.json').read_text())
    from v4_wasm_contracts import APIS, name as export_name
    secondary=[row['id'] for row in map(json.loads,bank.read_text().splitlines())
               if row['track']=='wasm32' and int(row['id'].split('_')[2]) in APIS]
    if (not numeric['passed'] or numeric['bank']!=fingerprint(bank) or numeric['source']!=fingerprint(ROOT/'pipeline/v4_numerics.py')
        or numeric['contracts']!=fingerprint(ROOT/'pipeline/v4_wasm_contracts.py')
        or numeric['active']!=fingerprint(ROOT/'data/sakae_mini_v4_ready/rlvr_v4_prompts.jsonl')
        or numeric['bindings']!=[export_name(dict(id=key)) for key in secondary]
        or len(secondary)!=8 or numeric['secondary']!=secondary
        or (numeric['native'],numeric['wasm'],numeric['partial'])!=(72,72,[])):
        raise ValueError('Numeric controls missing')
    matched=json.loads((REPORTS/'v4_matched_manifest.json').read_text())
    import sys
    if str(ROOT/'evals') not in sys.path:sys.path.insert(0,str(ROOT/'evals'))
    from v4_matched import tasks,signature
    if matched['tasks']!=tasks() or matched['manifest_sha256']!=signature(matched['tasks']) or matched['status']!='unmeasured':
        raise ValueError('Invalid comparison protocol')
    mined=json.loads((REPORTS/'v4_mined.json').read_text())
    if (not mined['passed'] or mined['source']!=lineage['inputs']['data/sakae_mini_v3_google_clean/sft_train.jsonl']
        or mined['index']!=fingerprint(ROOT/'pipeline/v4_mined_index.json')
        or (mined['rust'],mined['svelte'])!=(160,320)):
        raise ValueError('Mined control regression')
    studio=json.loads((REPORTS/'v4_studio.json').read_text())
    if (studio['web_lock']!=fingerprint(KIT/'web/pnpm-lock.yaml') or not studio['passed']
        or studio['source']!=fingerprint(ROOT/'pipeline/v4_studio.py')
        or studio['driver']!=fingerprint(KIT/'web/studio.cjs')
        or (studio['correct'],studio['detected'],studio['moving'],studio['captures'])!=(599,459,20,100)
        or {k[7:]:v for k,v in receipt['images'].items() if k.startswith('prints/')}!=studio['references']):
        raise ValueError('Stale render evidence')
    motion=json.loads((REPORTS/'v4_motion.json').read_text())
    if motion['html']!=fingerprint(REPORTS/'v4_browser/index.html') or not motion['passed'] or not motion['fallback'] or len(motion['results'])!=8:
        raise ValueError("Motion checks incomplete")
    sources={p.name:fingerprint(p) for p in (ROOT/'pipeline/v4_examples').glob('*.svelte')}
    if sources!=motion['files']:
        raise ValueError("Stale interface examples")
    for row in map(json.loads,(data/'sft_train.jsonl').read_text().splitlines()):
        if row["id"].startswith("v4_ui_"):
            name=row['id'][6:]+'.svelte'
            example=(ROOT/'pipeline/v4_examples'/name).read_text().strip()
            if row["messages"][-1]["content"]!='```svelte\n'+example+'\n```':
                raise ValueError(name)
            del sources[name]
    if sources:
        raise ValueError("Missing training targets")
    regression=json.loads((REPORTS/'v4_ui_regression.json').read_text())
    pairs=regression['results']
    ids={r['id'].removeprefix('dpo_ui_') for r in preference_repairs()}
    if (regression['receipt']!=digest or regression['lock']!=fingerprint(KIT/'web/pnpm-lock.yaml')
        or not regression['passed'] or len(pairs)!=len(ids) or {p['id'] for p in pairs}!=ids
        or any(p['chosen']['ok'] is not True or p['rejected']['ok'] is not False for p in pairs)):
        raise ValueError('UI regression checks incomplete')
    briefs={normalized(json.loads(s)['prompt']) for s in (ROOT/'evals/benchmarks/v4_visual_holdouts.jsonl').read_text().splitlines()}
    if len(briefs)!=6:
        raise ValueError('Incomplete visual holdout')
    for path in [data/'sft_train.jsonl',data/'sft_valid.jsonl',data/'dpo_v4_train.jsonl',bank]:
        with path.open() as f:
            for row in map(json.loads,f):
                question=prompt(row) if 'messages' in row else prompt({'messages':row['prompt_messages']}) if 'prompt_messages' in row else row['prompt']
                if normalized(question) in briefs:
                    raise ValueError('Visual holdout prompt reused by '+str(path))
    controls=json.loads((REPORTS/'v4_controls.json').read_text())
    if len(controls)!=2 or sum(d['pairs'] for d in controls.values())!=300:
        raise ValueError('Control coverage')
    for key,record in controls.items():
        if record['failures'] or record['sha256']!=fingerprint(ROOT/f'evals/benchmarks/{key}.jsonl'):
            raise ValueError(key)
    gpu=json.loads((REPORTS/'v4_gpu_cache.json').read_text())
    model,=[r for r in gpu if r['kind']=='model']
    ready=json.loads((REPORTS/'v4_ready_tokens.json').read_text())
    if (model['files']['tokenizer.json'][1]!=ready['tokenizer']
            or len([f for f in model['files'] if f.endswith('.safetensors')])!=4
            or ready['receipt']!=fingerprint(ROOT/'data/sakae_mini_v4_ready/V4_APEX_CORPUS_RECEIPT.json')
            or ready['rlvr']['count']!=192):
        raise ValueError('Training processor and GPU cache evidence differ')
    versions=json.loads((KIT/'versions.json').read_text())
    registry=json.loads((REPORTS/'v4_registry_versions.json').read_text())
    for group,pins in versions.items():
        for name,value in pins.items():
            evidence=registry[group][name]
            if value!=evidence['version'] or evidence['published'][:10]>registry['cutoff']:
                raise ValueError(name)
    for project in ['web','study']:
        pkg=json.loads((KIT/project/'package.json').read_text())
        if pkg['packageManager']!='pnpm@'+versions['npm']['pnpm']:
            raise ValueError('pnpm version')
        if project=='web' and pkg['engines']['node']!=versions['runtime']['node']:
            raise ValueError('node version')
        for name,pin in (pkg['dependencies']|pkg['devDependencies']).items():
            if versions['npm'][name]!=pin:
                raise ValueError(name)
    # Tokenizers 1.x conflicts with Transformers 5.27.1. Both resolvers must agree.
    python_pins=versions['pypi']|{'tokenizers':'0.23.3'}
    def parse_pins(path):
        return dict(re.findall(r'^([a-z0-9.-]+)==([^\s]+)',path.read_text(),re.M))
    req=parse_pins(KIT/'requirements.txt')
    for name in ('linux-cu.lock','macos-py313.lock'):
        pins=parse_pins(KIT/name)
        for lib in pins.keys() & python_pins.keys():
            if pins[lib]!=python_pins[lib]:
                raise ValueError(f'{name} incompatible {lib}')
        if name=='linux-cu.lock' and not req.items()<=pins.items():
            raise ValueError('Linux lock differs from training requirements')
    for manifest in KIT.glob('*_canon/Cargo.toml'):
        for name,dep in tomllib.loads(manifest.read_text())['dependencies'].items():
            if (dep if isinstance(dep,str) else dep['version'])!='='+versions['cargo'][name]:
                raise ValueError(name)
    return digest


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--seal',action='store_true')
    ap.add_argument('--data',type=Path,default=DATA)
    ap.add_argument('--bank',type=Path,default=BANK)
    ap.add_argument('--training-bank',type=Path)
    args=ap.parse_args()
    digest=verify(args.data,args.bank)
    from v4_ready import verify as verify_ready,BANK as training_bank
    if args.training_bank is not None and (args.training_bank.is_symlink()
            or fingerprint(args.training_bank)!=fingerprint(training_bank)):
        raise ValueError('Wrong V4 training prompt bank')
    verify_ready()
    files=collect()
    if args.seal:
        if sorted(quarantined())!=json.loads((DATA/'V4_APEX_CORPUS_RECEIPT.json').read_text())['quarantined_rust_ids']:
            raise ValueError('Inherited source lineage mismatch')
        LOCK.write_text(json.dumps(files,indent=2)+'\n')
    expected=json.loads(LOCK.read_text())
    if not expected or files!=expected or fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json')!=digest:
        raise ValueError('Training package differs from release lock')
    print(f'{len(expected)} files checked. Base receipt {digest}')
    print('Training receipt',fingerprint(DATA.parent/'sakae_mini_v4_ready/V4_APEX_CORPUS_RECEIPT.json'))


if __name__=='__main__':
    main()
