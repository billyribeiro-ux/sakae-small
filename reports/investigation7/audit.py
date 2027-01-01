"""Recompute costs, observed throughput and historical controls from disk. No network or GPU."""
import collections, hashlib, gzip, json, math, pathlib, re, sys, zipfile
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parents[1]
read=lambda file:json.loads(file.read_bytes())
sha=lambda file:hashlib.sha256(file.read_bytes()).hexdigest()
def count(files):
    n=p=0
    for f in files:
        with f.open('rb') as stream:
            header=json.loads(stream.read(int.from_bytes(stream.read(8),'little')))
        for name,t in header.items():
            if name!='__metadata__':
                n+=1
                p+=math.prod(t['shape'])
    return dict(tensors=n,values=p)
def collect():
    candidate=ROOT/'reports/candidate7'
    timings=read(candidate/'timings.json')
    for name,h in timings['source_sha256'].items(): assert sha(ROOT/name)==h,name
    prior=ROOT/'exports/sakae_small_v1'
    receipt=read(prior/'v3_google_sft_r64_adapter/SFT_RECEIPT.json')
    v3,v4=[read(HERE/'workload.json')['sakae_mini_'+x] for x in ['v3_google_clean','v4_candidate7']]
    assert receipt['base_revision']==timings['revision']==read(HERE/'pilot/plan.json')['model']
    assert receipt['opt_steps']==v3['updates'] and receipt['elapsed_sec']==timings['sft_seconds']
    rates={v['gpuId']:v['securePricePerHr'] for v in read(HERE/'rates.json')['rates'] if v['available'] and v['secureCloud']}
    a,h=rates['NVIDIA A100-SXM4-80GB'],rates['NVIDIA H100 NVL']
    bill=read(HERE/'billing.json')
    assert len(bill['matched'])==5 and math.isclose(sum(v['totalAmount'] for v in bill['matched'].values()),bill['total_usd'])
    elapsed=receipt['elapsed_sec']
    scenario={}
    for name,ratio in [('v3_at_quote',1),('scale_tokens',v4['scheduled']['tokens']/v3['scheduled']['tokens']),('scale_updates',v4['updates']/v3['updates'])]:
        scenario[name]=dict(hours=ratio*elapsed/3600,compute_usd=ratio*elapsed*a/3600)
    fresh=read(ROOT/'reports/round6/fresh.json')
    done=read(ROOT/'exports/.v4round6/fresh/done.json')
    assert done['elapsed']==fresh['elapsed'] and done['count']==len(fresh['decisions'])==38
    lengths=[v['tokens'] for v in fresh['decisions'].values()]
    screen=dict(seconds=fresh['elapsed'],compute_usd=h*fresh['elapsed']/3600,tokens=sum(lengths),longest=max(lengths),cap=fresh['config']['cap'],passed=fresh['total']['passed'],peak_bytes=done['peak'])
    units=collections.Counter(r['budget'] for r in read(ROOT/'reports/v4_matched_manifest.json')['tasks'].values())
    pod=read(ROOT/'reports/continuation/pod3.json')
    cuda=json.loads(next(s.split('V4_SMOKE_RESULT ')[1] for s in pod['evidence'] if s.startswith('V4_SMOKE_RESULT ')))
    peaks={r['gpu']:{k:r[k] for k in ('peak_allocated_bytes','peak_reserved_bytes','passed','temporary_adapter_removed')} for r in [cuda,read(ROOT/'reports/host_smoke_2026-12-31.json')['final_smoke']]}
    hist={}
    for name in ('sft','dapo16','dapo32'):
        d=read(ROOT/('reports/bench200_v3_google_'+name+'_q8.json'))
        x={r['id']:r['passed'] for r in d['results']}
        match=(d['bench_sha256'],d['temperature'],set(x))
        if name=='sft':ref=match;base=x
        assert ref==match and len(x)==200 and sum(x.values())==d['passed']
        hist[name]=dict(passed=d['passed'],vs_sft_gains=sum(x[k] and not base[k] for k in x),
          vs_sft_losses=sum(base[k] and not x[k] for k in x),tracks={k:r['passed'] for k,r in d['per_track'].items()})
    log=(prior/'v3_google_dapo_r64_adapter/v3_rlvr_stage2.log').read_text()
    log=log[:log.index('elapsed=5639s')+len('elapsed=5639s')]
    steps=collections.Counter(re.findall(r'step=\d+/64 track=(\w+)',log))
    assert sum(steps.values())==timings['rl_updates']==33
    skips=collections.Counter(re.findall(r'skip zero-var task=\S+ track=(\w+)',log))
    groups=collections.defaultdict(dict)
    counts=collections.Counter()
    with gzip.open(ROOT/'exports/v4_comparison_generations_20261231.jsonl.gz') as f:
        for line in f:
            g=json.loads(line)
            assert g['cap']==1024
            counts[g['bits']]+=1
            assert groups[g['bits']].setdefault(g['batch'],g['elapsed_batch_s'])==g['elapsed_batch_s']
    mlx={k:dict(batch_seconds=sum(group.values()),batches=len(group),tasks=counts[k]) for k,group in groups.items()}
    bundle=ROOT/'exports/sakae-mini-v4-candidate7.zip'
    digest=sha(bundle)
    assert digest=='6e7e21928810385fde0411a78b0dc4490ec0cb65e046a3dcb9c00d470e448f3c'
    with zipfile.ZipFile(bundle) as archive:
        entries=[i for i in archive.infolist() if not i.is_dir()]
        for info in entries:
            assert (ROOT/info.filename).resolve().is_relative_to(ROOT) and archive.read(info)==(ROOT/info.filename).read_bytes(),info.filename
    return dict(candidate_zip=dict(sha256=digest,verified_files=len(entries)),unspent_measurement_usd=5-bill['total_usd'],sft_scenarios=scenario,old_screen=screen,
        matched_budgets=units,smoke_peaks=peaks,cuda_rust=cuda['acceptance'],history=hist,benchmark=ref[0],temperature=ref[1],
        rl_before_step33_end=dict(took_seconds=timings['rl_seconds'],updates=steps,zero_variance_skips=skips),
        local_history_cap1024=mlx,base=count((ROOT/'exports/.v4round6/model').glob('*.safetensors')),
        old_lora=count([prior/'v3_google_sft_r64_adapter/adapter_model.safetensors']),
        dpo={k:sum(x[k] for x in v4['dpo'].values()) for k in ('tokens','pairs','answer_tokens')})
if __name__=='__main__':
    doc=json.loads(json.dumps(collect()))
    path=HERE/'audit.json'
    if sys.argv[1:]==['--record']:
        with path.open('x') as f:json.dump(doc,f,indent=2);f.write('\n')
    assert read(path)==doc
    print('Audit verified.')

