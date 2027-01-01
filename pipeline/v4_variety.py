"""One-to-one remediation of the locked V4 supervised overlap graph."""
import collections, json, hashlib, re
from pathlib import Path
from v4_quality import ROOT, fingerprint
from v4_diversity_gate import DATA, read, key, question
from v4_diversity import supervised, fence
from v4_similarity import near, targets
import v4_variety_numeric as numeric
import v4_variety_art as art
import v4_variety_web as web
import v4_variety_repairs as repairs

REPORT=ROOT/'reports'
CERT=REPORT/'v4_variety.json'
BASE=REPORT/'v4_sft_core.json'
GRAPH=REPORT/'v4_similarity.json'

def load(path):return json.loads(path.read_text())
def require(cond,msg):
    if not cond:raise ValueError(msg)

def group(r):
    if r.get('pillar'):return r['pillar']
    if r.get('images'):return 'img'
    if r.get('tools'):return 'tools'
    if r.get('domain')=='rust_edition_2024' or r['id'].startswith(('v1_2_rs','v17_rust')):return 'rust'
    if r.get('domain') in ('core_stack','ui_motion_hygiene'):return 'ui'
    return 'audit'

# Each task asks for a different intervention given the recorded capture.
# The image-free cross-check exposed five additional pairs. Retain their
# original references and ask release questions about visible UI state.
EXTRA={'sakae_ent_ui_vlm_sft::ent_sft_train_vlm_build_fintech_ledger_135',
       *('forge_design_vlm_sft::ent_sft_train_vlm_build_'+name for name in
         ['cloud_deploy_373','cloud_deploy_368','ecom_admin_218','collab_workspace_530'])}
VISUAL={
135:('Reconcile the narrow Veridian ledger with its desktop table. Propose a responsive data parity test that would catch a dropped record.',
    'Desktop includes STL–9083 for Pacific Cloud Corp in Review. The phone capture ends after the Helvetia Cargo card. A screenshot cannot rule out pagination or content below the fold. Feed both layouts the same three batches. Scroll to the end, compare the ordered IDs, amounts and status text, and verify the desktop headers become accessible card labels. Include the $215,000.00 Review record.'),
368:('Use the light deployment captures to locate a narrow-screen navigation risk. Recommend a SvelteKit layout change and a keyboard regression.',
    'The quotas destination at the right of the Anvil phone header is cut off. Check whether the nav itself scrolls before calling it unreachable. At small widths let the links wrap within a min-width-zero container, or provide an explicit menu with a focusable trigger. Tab through the last link at 320 and 390 px and assert its focus ring is visible without scrolling the page horizontally.'),
373:('Read the Stratos deployment panel. Check the build duration and quota display, then design an accessible motion treatment for pipeline updates.',
    'The stage labels show 18, 12 and 8 seconds. Their sum matches the 38-second header for sequential execution. The edge meter reads 6.8M of 10.0M, consistent with 68% fill. Keep the denominators and duration text available while interpolating the meter from its left edge with transform-origin. Announce only stage changes through a polite live region. Under reduced motion, commit each state immediately. Test an interrupted update for stale progress.'),
218:('Audit Oakhaven bulk selection across the two captures. How should the Svelte state and a failed label request behave across a resize?',
    'Both rows are checked, and the fulfillment summary and bottom bar agree on two selected orders. Keep stable order IDs in a single reactive selection and derive both counts. Resizing should change layout without reinitializing that selection. Deselect 7812, switch widths, and check that only 7813 remains selected. Mock a rejected print request, restore the enabled action and show a retryable error while preserving the selection. Do not send a real print job.'),
530:('Plan a keyboard-accessible move of Nordic Transit between lanes. Use these captures to choose the source, destination and recovery behavior at both sizes.',
    'Nordic Transit is under Security Review. Offer a Move action on the card that opens a labeled destination list including Closing. The board collapses from three columns to stacked sections, so use lane IDs independent of visual order. Keep focus on the moved card and announce its new lane. Simulate a server conflict, restore its source position and counts, then announce the failure. Verify focus remains visible on the phone after both the move and rollback.'),

31:('Does the viewport capture establish an overflow bug? Specify a registration check before adjusting the layout.',
    'The measured horizontal and heading overflow are both zero. The 295 px drift calls for a coordinate check. Log the anchor and overlay bounds in the same animation frame. A missing canvas rectangle prevents attributing the offset to a particular WebGL layer. Compare their centers in CSS pixels before and after a scroll and a resize.'),
33:('How should we handle a missing canvas measurement while debugging an offset overlay? Include teardown.',
    'There is no canvas box in this sample. Reacquire the mounted node before mapping the pointer. Subtract the measured left and top from client coordinates, then scale by drawing-buffer size divided by CSS size. Invalidate bounds on scroll and resize. Disconnect the observer and cancel the pending frame at unmount. Check whether the recorded 295 px discrepancy clears.'),
37:('Triage the compiler output for the empty scene. Which diagnostic should the renderer owner investigate first?',
    'Start at shader line 2. Resolve uUndeclaredUniform against the host bindings, declare it with the type required by its use or fix the reference. Recompile before changing the constructor. If its diagnostic remains, count the supplied scalar components against the destination type.'),
38:('Should we retune the camera to recover this blank region? Outline an isolation probe.',
    'The canvas has nonzero extent and the compiler rejected an undeclared identifier. Camera tuning cannot repair that. Render a constant opaque color through a known-good program in the same viewport. Then restore the original stages one at a time, checking COMPILE_STATUS and LINK_STATUS and recording their logs.'),
39:('Specify a safe live shader reload policy for this failed preview and the observable recovery test.',
    'Keep the last linked program active while compiling a candidate. Report the unresolved uUndeclaredUniform with its stage and line. Free the failed candidate and use an accessible error panel if this was the initial load. Inject the bad source, verify the previous frame survives, then supply a valid program and confirm the panel clears and pixels change.'),
40:('Design a test that prevents this particular blank shader from passing a browser smoke test.',
    'Fail the build on either shader diagnostic in the capture. Require successful stage compilation and program linking, then bind the expected uniforms. Using a fixed resolution, sample pixels at two known phases before the buffer is discarded. Assert foreground coverage and phase-dependent change. A loaded page alone would miss the failed shader.'),
42:('Can the screenshot identify what moved? Explain how to find the contributing nodes in a browser replay.',
    'A single frame cannot locate a previous position. The run reports CLS 0.21285. Observe buffered layout-shift entries, remove those with recent input, and inspect each source node with its previous and current rectangles. Correlate the largest session window with the network and font timeline before choosing a fix.'),
43:('Propose a conditional layout reservation fix and a falsifiable cold-load check for this recorded shift.',
    'If delayed media is pushing the archive text, put intrinsic width and height on the element and reserve its aspect ratio in the skeleton. Throttle the asset, capture bounds just before and after decode and compare the heading position. Repeat with warm cache. The 0.21285 score alone does not establish which resource caused the shift.'),
44:('Separate a possible font swap from an animation-induced shift. What paired experiment should we run?',
    'Use a fixed viewport and cold cache. Run once with fallback type locked and once allowing the production face to load. Compare line boxes around document.fonts.ready. Repeat the pair with transitions disabled and inspect layout-shift timestamps. Only change fallback metrics if the shift tracks the swap. Check that any motion fix preserves reading order.'),
540:('Review the desktop and mobile Kanban captures together. Identify a navigation issue, a data question and a concrete acceptance test before shipping.',
    'The desktop rail becomes a wrapped header with /activity alone on its second line. Use a compact menu disclosure on narrow screens, give it an accessible name and return focus on Escape. Qualification and Closing each advertise two deals while one card is visible per lane. Check whether the totals include hidden records and label partial lists. Exercise all four destinations by keyboard at 390 px, verify focus order, and measure scrollWidth against clientWidth. The screenshots cannot establish those behaviors.')}
def image_task(row):
    i=int(row['id'].split('_')[-1])
    q,a=VISUAL[i]
    if i<100:
        telemetry=json.loads(row['messages'][0]['content'][0]['text'].split('telemetry: ')[1].split('`')[1])
        keys=['rect_drift_px','canvas_rect','horiz_overflow_px','h1_overflow_px'] if i<37 else ['webgl_errors','canvas_rect'] if i<=40 else ['cls','overlap_area_px2','horiz_overflow_px']
        q+='\nRecorded measurements '+json.dumps({k:telemetry[k] for k in keys})
    return q,a

def groups(rows):
    pool=collections.defaultdict(list)
    ids=set(load(BASE)['deferred'])|EXTRA
    for r in sorted(rows,key=lambda r:r['id']):
        if r['id'] in ids:pool[group(r)].append(r)
    require(sum(map(len,pool.values()))==len(ids)==1079,'incomplete replacement set')
    return pool

def transform(rows):
    pool=groups(rows)
    changed={r['id']:r for r,c in repairs.pairs(pool)}
    tx,gpu=dict(web.transactions()),dict(web.compute())
    metrics,paths,cards=iter(numeric.metrics_cases()),iter(numeric.paths()),iter(art.cards())
    for g in sorted(pool):
        for old in pool[g]:
            rid=old['id']
            if rid in changed:continue
            fmt='rust'
            if g=='rust_service_metrics':q,a=next(metrics)[:2]
            elif g=='rust':q,a=next(paths)[:2]
            elif g=='wasm32_canon':q,a=numeric.wasm(rid)[:2]
            elif g in ('ui','svelte5_core'):q,a=next(cards)[:2];fmt='svelte'
            elif g=='kit_drizzle':q,a=web.query(rid);fmt='ts'
            elif g=='drizzle_write':q,a=tx[rid];fmt='ts'
            elif g=='webgpu_motion':q,_,a=gpu[rid];fmt='wgsl'
            elif g=='glsl_motion':q,a=web.shader(rid);fmt='glsl'
            elif g=='spatial_ui':q,a=art.print_task(rid);fmt=None
            elif g=='motion_gsap_lenis':q,a=art.travel_task(rid);fmt=None
            elif g=='img':q,a=image_task(old);fmt=None
            else:raise ValueError(g)
            pillar={'img':'visual_review','rust':'rust_path_geometry','ui':'svelte5_core'}.get(g,g)
            r=supervised(rid,q,fence(fmt,a) if fmt else a,pillar)
            if old.get('images'):
                r['images']=old['images']
                r['messages'][0]['content']=[*[dict(type='image',image=p) for p in old['images']],dict(type='text',text=q)]
            changed[rid]=r
    require(set(changed)==(set(load(BASE)['deferred'])|EXTRA),'ID mismatch')
    for rid,row in changed.items():
        row['id']='refit_'+row['pillar']+'_'+hashlib.sha256(rid.encode()).hexdigest()[:16]
    return [changed.get(r['id'],r) for r in rows]


def digest(r):return hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def lineage(before,after):
    previous=load(GRAPH)['after']['training']['sft']
    degrees=previous['neighbors']
    drop=load(BASE)['deferred']
    require(len(before)==len(after) and len(degrees)==1475 and sum(degrees.values())==13010 and
            len(drop)==1074 and drop.keys()<=degrees.keys(),'wrong baseline')
    require(all(a in drop or b in drop for a,partners in previous['separate'].items() for b in partners),'incomplete edge cover')
    require(len(EXTRA & degrees.keys())==1 and not EXTRA & drop.keys(),'visual supplement changed')
    replaced=set(drop)|EXTRA
    ledger={}
    for old,new in zip(before,after,strict=True):
        rid=old['id']
        require((old!=new)==(rid in replaced) and old.get('images')==new.get('images'),'unexpected change '+rid)
        if rid not in degrees and rid not in EXTRA:continue
        record=dict(action='replace' if rid in replaced else 'retain',former_degree=degrees.get(rid,0),
            before=digest(old),after=digest(new),new_id=new['id'],source=group(old),destination=group(new))
        if rid in replaced:
            require((targets(old)!=targets(new) or targets(new)==json.dumps(repairs.PASS)) and key(question(old))!=key(question(new)) and new['id'].startswith('refit_'),rid)
        ledger[rid]=record
    require(ledger.keys()==(degrees.keys()|EXTRA) and len({r['id'] for r in after})==len(before),'lost IDs')
    return ledger

def text_only(row):
    return '\n'.join(m['content'] if isinstance(m['content'],str) else
        '\n'.join(z['text'] for z in m['content'] if z.get('type')=='text')
        for m in row['messages'] if m['role']=='user')

def scrubbed(rows):
    # Remove media paths and collapse source file names to avoid hiding a template.
    pairs={(i,j) for i,j,_ in near([text_only(r) for r in rows])}
    hidden=[re.sub(r'(src/[^ /]+/)[\w.]+',r'\1file',targets(r)) for r in rows]
    return sorted((rows[i]['id'],rows[j]['id']) for i,j,_ in near(hidden) if (i,j) in pairs)

def coverage(rows):
    qs=[question(r) for r in rows]
    ans=[targets(r) for r in rows]
    left={(i,j) for i,j,s in near(qs)}
    right={(i,j) for i,j,s in near(ans)}
    return dict(rows=len(rows),prompt_forms=len(set(map(key,qs))),visible_forms=len(set(map(key,ans))),
                prompt_pairs=len(left),target_pairs=len(right),joint=len(left&right),
                domains=dict(collections.Counter(group(r) for r in rows)))

def validate(info,ledger):
    require(info['lineage']==ledger and info['base']==fingerprint(BASE) and info['graph']==fingerprint(GRAPH),
            'replacement ledger mismatch')
    require(info['sources']==sources(),'stale variety evidence')
    expected={'metrics':240,'paths':153,'wasm':37}
    for group,n in expected.items():
        e=info['numeric'][group]
        require(e['passed']==e['caught']==e['distinct_vectors']==n and e['scalar_checks']>0,group)
    require(info['endpoint']==dict(passed=113,caught=113,checks=1356),'PostgreSQL coverage')
    e=info['edits']
    require(e['passed']==e['caught']==e['distinct_vectors']==222 and e['probes']==2220 and
            e['labels']=={'edit':152,'FAIL':34,'PASS':16,'ESCALATE':20},'edit coverage')
    shader=info['shader']['results']
    require({r['id'] for r in shader}=={k for k,v in ledger.items() if v['source']=='glsl_motion' and v['action']=='replace'}
            and len(shader)==len({str(r['frames']) for r in shader})==68,'render coverage')
    b=info['browser']
    require(b['bundle']==fingerprint(REPORT/'v4_browser/interaction-lab.html') and b['errors']==[] and
            [(v['width'],v['reduced']) for v in b['runs']]==[(320,True),(1200,False)],'browser coverage')
    for v in b['runs']:
        require(len(v['frames'])==len(set(v['frames']))==123,'repeated frame')
        for i in [14,33,65,103]:
            require(fingerprint(REPORT/f"v4_browser/study-{i}-{v['width']}.png")==v['frames'][i],'wrong preview')
    require(len(info['scrubbed_pairs'])==5 and info['remediated']['prompt_forms']==1475 and
            info['remediated']['joint']==0,'secondary scan')
    require(info['original']['joint']==6505 and info['replacement']['joint']==info['replacement']['prompt_pairs']==0 and
            info['replacement']['prompt_forms']==1079,'overlap regression')
    require(set(info['replayed_gates'])==set(GATES) and info['mined']==480,'base verification missing')

def sources():
    paths=[*Path(__file__).parent.glob('v4_variety*.py'),web.WEB/'interaction-lab.cjs',web.WEB/'shaders.cjs']
    return {p.name:fingerprint(p) for p in paths}

GATES='integration_gate capability_gate contracts studio_gate scroll_gate ui_regression gallery routes showcase numerics repairs controls workshop_gate remount'.split()
def record(directory):
    rows=read(DATA/'sft_train.jsonl')
    after=transform(rows)
    ledger=lineage(rows,after)
    gates=(directory/'gateresults').read_text().splitlines()
    require(gates==[s+' 0' for s in GATES],'failed base gates')
    mined=(directory/'mine').read_text().splitlines()
    require('svelte 320' in mined and 'rust 160' in mined,'missing mined controls')
    info={k:load(directory/(k+'.json')) for k in ('endpoint','edits','numeric','shader','browser')}
    intermediate=[a if a['id'] in EXTRA else b for a,b in zip(rows,after,strict=True)]
    extra=scrubbed(intermediate)
    require(len(extra)==5 and all(len(set(pair)&EXTRA)==1 for pair in extra),'additional pairs changed')
    info.update(scrubbed_pairs=extra,remediated=coverage([b for a,b in zip(rows,after,strict=True)
                    if a['id'] in ledger and ledger[a['id']]['former_degree']]),lineage=ledger,base=fingerprint(BASE),graph=fingerprint(GRAPH),sources=sources(),replayed_gates=GATES,
                mined=480,original=coverage([r for r in rows if r['id'] in ledger and ledger[r['id']]['former_degree']]),
                replacement=coverage([r for r in after if r['id'].startswith('refit_')]))
    validate(info,ledger)
    print(info['original'],info['replacement'])
    CERT.write_text(json.dumps(info,sort_keys=True,indent=2)+'\n')

def rebuild(blob):
    raw=blob.splitlines(keepends=True)
    old=[json.loads(line) for line in raw]
    rows=transform(old)
    validate(load(CERT),lineage(old,rows))
    return b''.join(line if r==s else (json.dumps(s,separators=(',',':'),ensure_ascii=False)+'\n').encode()
                    for line,r,s in zip(raw,old,rows,strict=True))

def exercise(directory):
    """Replay every newly authored program on the local pinned toolchain."""
    import subprocess
    pool=groups(read(DATA/'sft_train.jsonl'))
    def keys(name):return [r['id'] for r in pool[name]]
    directory.mkdir(parents=True,exist_ok=True)
    def write(name,obj):(directory/(name+'.json')).write_text(json.dumps(obj))
    write('edits',repairs.exercise(pool))
    write('numeric',numeric.exercise(keys('wasm32_canon')))
    write('endpoint',web.check_endpoints(keys('kit_drizzle')))
    write('shader',web.check_glsl(keys('glsl_motion')))
    art.build(directory/'lab.html')
    subprocess.run(['node',web.WEB/'interaction-lab.cjs',directory/'lab.html',directory/'browser.json',directory],check=True)

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['record','exercise'])
    p.add_argument('directory',type=Path)
    args=p.parse_args()
    (record if args.action=='record' else exercise)(args.directory.resolve())

