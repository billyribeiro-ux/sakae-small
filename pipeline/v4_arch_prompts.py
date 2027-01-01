"""Task-specific prompt repairs. Keep the answer grounded in the actual file under review."""
from copy import deepcopy
import json,re,itertools
from v4_patterns import tag,question,F,fence,text_only,targets,require,digest,clean
from v4_patterns_fragments import pack
from v4_quality import apply_patch
from v4_diversity import audit_cases
from v4_capabilities import releases
import v4_ready as ready

def ask(r,q):
    out=deepcopy(r)
    messages=out.get('prompt_messages') or out['messages']
    turn,=[t for t in messages if t['role']=='user']
    require(isinstance(turn['content'],str),'unhandled input '+r['id'])
    turn['content']=q
    return out

def audit_result(row,field):
    return json.loads(row[field] if field else row['messages'][-1]['content'])

def with_source(row,brief,code,expected):
    out=ask(row,brief+'\n'+fence('',code))
    for field in (['chosen','rejected'] if 'chosen' in row else [None]):
        a=audit_result(out,field)
        if a['verdict']=='PASS':continue
        patch,=a['patches']
        loc=code.index(patch['search'])
        a['findings'][0]['line']=code[:loc].count('\n')+1
        require(apply_patch(question(out),a)==expected,'review reconstruction '+row['id'])
        val=json.dumps(a,ensure_ascii=False,separators=(',',':'))
        if field:out[field]=val
        else:out['messages'][-1]['content']=val
    return out

def workshop(r):
    name,kind=r['id'][6:].rsplit('_',1)
    unit=next(x for x in ready.UNITS if x.name==name)
    num=int(kind=='review')
    risk,good,bad,issue,test=unit.tests[num]
    src=unit.source if kind=='clean' else unit.mutated(num)
    before,after=(good,bad) if kind=='clean' else (bad,good)
    require(src in question(r),name)
    lines=src.splitlines()
    pos=src[:src.index(before)].count('\n')
    width=before.count('\n')+1
    # Keep the source intact for broad review. For localized review provide an actual
    # excerpt, scoped acceptance test and relative lines. Validate a full-file replay too.
    for n in (2,4,1,7,0):
        start=max(0,pos-n)
        end=min(len(lines),pos+width+n)
        region='\n'.join(lines[start:end])
        contract=unit.brief
        request=(f'Inspect the {risk.replace("_"," ")} behavior in `{unit.path}`. The excerpt starts at file line {start+1}. '
                 'Use line numbers relative to this excerpt. Limit your verdict to the following check. '
                 +test+'\nProduct context. '+contract)
        require(src.count(before)==1 and src.replace(before,after)==(unit.mutated(0) if kind=='clean' else unit.source),name)
        yield with_source(r,request,region,region.replace(before,after))
    yield r

def ui_repair(r):
    xml='chosen' in r
    q=question(r)
    issue,raw=q.split(F+'svelte\n')
    src=raw.rsplit('\n'+F,1)[0]
    if xml:
        match=re.search(r'<parameter=old_string>\n(.*?)\n</parameter>',targets(r),re.S)[1]
    else:match=re.search(r'Replace `(.*?)` with',targets(r),re.S)[1]
    require(src.count(match)==1,r['id'])
    pos=src[:src.index(match)].count('\n')
    lines=src.splitlines()
    for n in ([5,3,9,1] if xml else [12,7,2,18]):
        lo=max(0,pos-n)
        hi=min(len(lines),pos+match.count('\n')+n+1)
        fragment='\n'.join(lines[lo:hi])
        if xml and any(src.count(x)!=fragment.count(x) for x in re.findall(r'<parameter=old_string>\n(.*?)\n</parameter>',r['rejected'],re.S)):continue
        yield ask(r,issue.strip()+f'\nFocused excerpt, lines {lo+1}–{hi}. Preserve the surrounding component.\n'+fence('svelte',fragment))
    yield r

KERNEL={
 '01':'Export v4_dot_norm_00. Take two f32 slices, multiply aligned elements up to the shorter length, ignore nonfinite products but divide by the full overlap length. For zero overlap return 0.',
 '02':'Advance a damped spring batch using semi-implicit Euler. v4_spring_step_01 takes mutable position and velocity slices, target slice, stiffness, damping and dt. Update their common prefix, velocity before position. Bound dt to [0,.05] seconds, substituting zero for a nonfinite dt. Return the prefix length.',
 '03':'Write v4_clamp_gain_02 for finite audio samples. Apply gain in place and symmetrically limit the result. Report the final peak magnitude. Use gain in [0,4] and ceiling in [.05,1], defaulting nonfinite parameters to 1 and .95 respectively.',
 '04':'Smooth a sample strip with v4_box_blur_03(input:&[f32],radius:usize). Center each neighborhood on the output index and clip to available neighbors. Nonfinite samples contribute zero but remain in the denominator. Return an owned floating-point vector, empty for empty input.'}
WASM=['Restore falloff towards the frame boundary without indexing past the packed buffer.',
 'Return the luma distribution for all complete pixels and visualize the bins.',
 'Separate red and blue sampling while keeping the canvas draw call in the binding.',
 'Make inversion and contrast configurable through the exported filter object.',
 'Expose intensity through the constructor so that one filter can be reused across frames.',
 'Advance the particle buffer with damping. Keep ownership of the simulation in the exported type.',
 'Allocate the reusable blur buffer by width and height. Surface allocation or dimension failures through its fallible constructor.',
 'Keep source and destination byte arrays separate. Handle a channel offset near either edge.',
 'Drive the color pattern from phase and draw directly to the supplied 2D canvas context.']
DESIGN={
 '1315':'Check the type mask at small scale. Preserve the small serifs where the two printing plates overlap.',
 '1306':'Make the broken square return legible at the limits of the alignment control. The negative space between impressions is part of the lettering.',
 '1316':'Account for the suspension points when applying the local impulse. Verify that a paused single step changes the suspended structure only once.',
 '1302':'Keep the tokens visible while the lift advances. Check a local tap near the edge of the simulation and teardown during motion.',
 '1214':'Keep relay selection independent of the queue mutation. Check that the selected job really changes runs on transfer.',
 '1212':'Make the bottle return workflow clear at touch width. Keep job selection and destination feedback legible after moving a record.',
 '629':'Anchor the scrubbing readout to the gust trace. Treat the record as an illustration and distinguish it from live weather observations.',
 '633':'Keep the visibility scale legible as the scrubber crosses a low point. Label the data as an illustration.',
 '624':'Allow examination of the cap and stem as the sighting window moves. Keep identifying marks distinguishable when motion is reduced.',
 '626':'Keep the silhouette and observation controls distinct. Inspect the head and tail at opposite ends of the viewer.'}
TOOL={
 '01_axum':'The health endpoint uses a GET handler. Check how the router imports its method helpers before touching the implementation.',
 '08_post':'A successful create must respond with HTTP 201 while preserving the returned record. Check the handler’s success branch.',
 '_156':'A missing store entry must be handled without panicking. Preserve the success path and the handler response type.',
 '_216':'The DTO declaration export fails. Trace where the TypeScript declaration is produced and keep the exported API intact.',
 '02_axum':'The winch clearing action is a POST. Check the method constructor against the installed Axum API.',
 '05_dup':'Check route registration for duplicate paths and preserve both HTTP methods when combining handlers.',
 '11_axum':'The request test harness fails to resolve its request body type. Separate the HTTP request import from the Axum body import.',
 '09_trim':'Reject a tower identifier containing only whitespace. Make validation operate on the cleaned input.'}
VISION={
 '0026':('Which layout dimensions block shipment? Propose a narrow-screen check.',
         'The heading exceeds its box by 1,878 px and the document is 2,847 px too wide. Inspect min-content sizing and forced single-line styling before changing the composition. Allow the heading to wrap and retest at 320 px after fonts settle. Require the rightmost glyph to remain visible.'),
 '0027':('How would you isolate whether the title is the only source of page overflow?',
         'Measure the rightmost client rectangles and compare the title with its containing block. The title reports 1,789 px of excess while the root reports 2,759 px. Temporarily constrain the title and remeasure the document. Inspect neighboring tracks for a second intrinsic size constraint if scrolling remains.'),
 '0010':('Assess the proposed dark theme. Specify a release test for paragraph readability.',
         'The foreground and surface are nearly the same dark tone. The measured ratio of 1.12:1 fails for ordinary copy. Use a light foreground on this surface. Verify at least 4.5:1 after background layers and opacity are composited. Include the selected state in the test.'),
 '0011':('Would an adjustment to font weight alone address the text problem? Explain how to validate the fix.',
         'Weight alone leaves the color ratio at 1.12:1. Trace inherited ink and opacity to the component theme. Give the label a contrasting color and measure it against the immediate background at both breakpoints. Preserve a visible focus ring when overriding the foreground.'),
 '0046':('What additional evidence is needed before signing off on the reduced-motion experience?',
         'Record a cold load with reduced motion and a second run switching preferences during playback. The active frame count alone cannot identify what is moving. Track the illustrated layer and confirm it settles immediately, the title remains readable and the control still updates the static scene.'),
 '0029':('Explain how to debug the recorded mismatch between the DOM and canvas during scroll.',
         'The reported drift reaches 295 px. Sample both rectangles in the same animation frame and compare their coordinate spaces. Subtract the canvas origin from viewport positions, convert CSS pixels to drawing-buffer units once and refresh after resize. Repeat the measurement during reverse scrolling and after a device scale change.')}


def controller(good,bad,mode):
    def transform(src):
        lines=src.splitlines()
        if 'function parse(' in src:
            head,guard,trim,test,ret,end=lines
            if mode==1:return '\n'.join([head,'  if (raw != null) {','  '+trim,'  '+test,'  '+ret,'  }','  return null;',end])
            if mode==2:return '\n'.join([head,'  function serialize(s:string){','  '+test,'  '+ret,'  }','  return raw===null ? null : serialize(raw.trim());',end])
            if mode==3:return '\n'.join([head,'  const s=raw?.trim();','  if(s===undefined) return null;',test,ret,end])
            if mode==4:return '\n'.join([head,'  const present=(value:string|null):value is string=>typeof value==="string";','  if(!present(raw)) return null;',trim,test,ret,end])
            if mode==5:return '\n'.join([head,'  switch(raw){','    case null: return null;','    default: {','    '+trim,'    '+test,'    '+ret,'    }','  }',end])
        else:
            head,line,ret,end=lines
            if mode==1:return '\n'.join([head,'  function frame(t:number){','  '+ret,'  }',line,'  return frame(t);',end])
            if mode==2:return '\n'.join([head,'  const seek=(x:number)=>{','  '+line,'    return t;','  };','  const t=seek(x);',ret,end])
            if mode==3:return '\n'.join([head,line,'  const result = '+ret.strip()[7:],'  return result;',end])
            if mode==4:return '\n'.join([head,line,'  const render=()=>{','  '+ret,'  };','  return render();',end])
            if mode==5:return '\n'.join([head,'  return ((x:number)=>{','  '+line,'  '+ret,'  })(x);',end])
        return src
    return transform(good),transform(bad)

def review_options(r,program):
    original,broken,probe=program
    actual=question(r)
    live=clean(targets(r))
    require((original if live else broken) in actual,r['id'])
    brief=actual.split(F)[0].strip()
    for variant in range(6):
        mode=(variant+int(digest(r['id'])[:4],16))%6
        good,bad=controller(original,broken,mode)
        src=good if live else bad
        want=bad if live else good
        out=ask(r,brief+'\n'+fence('',src))
        for key in (['chosen','rejected'] if 'chosen' in out else [None]):
            obj=audit_result(out,key)
            if obj['verdict']=='PASS':continue
            line=next(i for i,(x,y) in enumerate(zip(src.splitlines(),want.splitlines())) if x!=y)
            old,new=src.splitlines()[line],want.splitlines()[line]
            obj['patches'][0].update(search=old,replace=new)
            obj['findings'][0].update(line=line+1,evidence=old.strip())
            require(apply_patch(question(out),obj)==want,'patch mismatch')
            value=json.dumps(obj,ensure_ascii=False)
            if key:out[key]=value
            else:out['messages'][-1]['content']=value
        yield out,(good,bad,probe)

def program_map():
    data={}
    for i,_,_,_,_,good,bad,test in audit_cases():
        for name in ('dpo_review_','v4_review_fail_','v4_review_pass_'):
            data[name+str(i)]=(good,bad,test)
    for r,g,b,a in releases():data[r['id']]=(g,b,json.loads(a)['regression_test_patch'])
    return data

def inherited(r):
    q=question(r)
    # Keep the exact program under review. Focus an independent pass on its own contract.
    yield r
    if F not in q:return
    head,code=q.split(F,1)
    path=re.findall(r'`([^`\n]+\.[a-z0-9]+)`',head)
    if not path:return
    fp=path[-1]
    ext=fp.split('.')[-1]
    tasks={
     'svelte':'Trace state ownership from initialization through repeated input and unmount. Check stale reads, derived values and whether an update can outlive the component.',
     'ts':'Trace each success and failure exit, including early returns and exceptions. Check resource lifetimes and which requests can observe the result.',
     'toml':'Inspect package and dependency feature selection. Check the exact spelling of the enabled features and whether the intended build has access to its required macros or bindings.',
     'rs':'Trace the Rust success path and failure path. Verify route registration, return types and the behavior of library calls on the failing boundary before suggesting any edit.'}
    checklist=tasks.get(ext,'Check the stated interface and all callers visible here.')
    yield ask(r,'Inspect `'+fp+'` for release. '+checklist+' Report only a reproducible blocker using the specified JSON schema. The review is limited to this file.\n'+F+code)
    if ext=='svelte' and '<style' in code and '<script' in code and clean(targets(r)):
        yield ask(r,f'Review the script and template of `{fp}` for a state synchronization defect. Styling is outside scope. '+checklist+'\n'+F+code.split('<style')[0].rstrip()+'\n'+F)
    if ext=='toml' and '[dependencies]' in code and clean(targets(r)):
        deps=code.split('[dependencies]')[1].split('\n[')[0].split('\n'+F)[0]
        yield ask(r,f'Do the dependency declarations in `{fp}` have a concrete feature-selection blocker? Inspect only the dependencies table. Use the review JSON contract.\n'+fence('toml','[dependencies]'+deps.rstrip()))

def options(r,programs):
    g=tag(r)
    rid=r['id']
    if rid in programs:
        yield from review_options(r,programs[rid])
        return
    def variants():
        if g=='workshop':
            yield from workshop(r)
        elif g in ('dpo_ui','v4_fix'):
            yield from ui_repair(r)
        elif g in ('audit','v4_aud'):
            yield from inherited(r)
        elif g=='v4_wasm32':
            yield ask(r,KERNEL[rid[-2:]]+' Use safe Rust 2024 with wasm_bindgen. Return one Rust block.')
        elif g=='v4_shader':
            q=question(r)
            goal=q.split('Draw a ')[1].split('. Use vec2')[0]
            yield ask(r,'In a GLSL ES 3.00 fragment shader, draw a '+goal+'. Expose resolution in pixels and phase in radians. Center the signed distance field, use derivatives for edge coverage and blend coral into gold over navy.')
            yield ask(r,'Motion study — '+goal+'. Use GLSL ES 3.00 with resolution and phase uniforms. Composite a derivative-smoothed silhouette in warm tones against navy, with square world coordinates on portrait screens.')
            yield r
        elif g=='audit_bugfix':
            q,a=VISION[rid[-4:]]
            evidence=json.loads(text_only(r).split('telemetry: ')[1].split('`')[1])
            keys={'0026':['h1_overflow_px','horiz_overflow_px'],'0027':['horiz_overflow_px','cls','h1_overflow_px'],
                  '0010':['fg_color','bg_color','wcag_contrast_ratio'],'0011':['wcag_contrast_ratio','horiz_overflow_px'],
                  '0046':['active_rafs_during_run','cls'],'0029':['rect_drift_px','canvas_rect']}[rid[-4:]]
            yield pack(r,q+' Relevant measurements '+json.dumps({k:evidence[k] for k in keys}),a,pillar='visual_review')
        elif g=='core_stack':
            suffix=['12_vignette_mask','06_histogram_equalizer','025_chromatic_shift_inspector','02_invert_contrast','01_sepia_canvas','08_particle_integrator','03_box_blur_buffer','09_chromatic_shift','043_plasma_wave_inspector']
            spec=next(s for k,s in zip(suffix,WASM) if rid.endswith(k))
            api=re.findall(r'pub fn [^{]+',targets(r))
            yield ask(r,question(r)+' '+spec+' Keep these exported Rust signatures.\n'+'\n'.join(x.strip() for x in api))
        elif g=='other':
            yield ask(r,question(r)+' '+DESIGN[rid.split('O')[-1]])
        elif g=='tool':
            yield ask(r,next(v for k,v in TOOL.items() if k in rid)+' '+question(r))
        else:raise ValueError(rid)
    for v in variants():yield v,None

def generate(rows,selection):
    programs=program_map()
    out={}
    work=[]
    for r in rows:
        rid=r['id']
        if rid in selection:
            row,entry=next(itertools.islice(options(r,programs),selection[rid],None))
            out[rid]=row
            if entry:work.append(entry)
    return out,work

def choose(group):
    from v4_arch import gate_search
    programs=program_map()
    def opts(r):
        for k,(row,_) in enumerate(options(r,programs)):yield k,row
    return gate_search(group,{x['id'] for x in group},opts)

def check(programs):
    from v4_patterns import WEB,run
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        entries=[]
        for i,(good,bad,test) in enumerate(programs):
            for case,src in [('ok',good),('fault',bad)]:
                (d/f'{case}{i}.ts').write_text(src+'\n'+test+'\n')
            entries.append(f"""await import('./ok{i}.ts')
try {{await import('./fault{i}.ts');throw Error('survived {i}')}} catch(e) {{
 if(!/invalid input accepted|valid boundary lost|incorrect /.test(e.message)) throw e
}}""")
        (d/'check.mjs').write_text('\n'.join(entries))
        (d/'tsconfig.json').write_text(json.dumps(dict(compilerOptions=dict(target='es2023',module='esnext',types=[],strict=True,noEmit=True))))
        run(d,WEB/'node_modules/.bin/tsc','--runExternalCode','--pretty','false')
        run(d,'node','check.mjs')
    return len(programs)


PRINT_PROBES={
 '14_17':('Test every preset with the keyboard. At 63 percent selection the trefoil should read 25 percent after settling. The active button reflects the selection, even while the angle is easing.',63,25),
 '12_15':('Choose the 63 percent stop from the menu, then return to the quarter pose. The readout should descend from 79 to 50 percent and the projected facets must return to their original orientation.',63,79),
 '15_15':('Verify the reset path from the maximum. Reset must return the range to 25 and the mapped readout to 50 without losing keyboard focus on the button.',25,50),
 '15_18':('Starting from the initial quarter pose, one forward step selects 50. At rest the cubic slowdown should display 88 percent. Disable forward navigation at the upper bound.',50,88),
 '16_16':('Test both ends of the fold. The first and last options should show the same mapped endpoint, while the 63 percent option should land at 26 percent.',63,26),
 '13_15':('Exercise Previous twice from the quarter stop. It should stop at zero. Two forward steps should then show 71 percent without an extra frame of stale text.',50,71),
 '14_15':('Confirm that Home reaches zero and End reaches the final rotation. Move the thumb to 36 and check the angle at the 60 percent mark. Keep the native keyboard semantics.',36,60),
}
def print_rows(rows):
    from v4_patterns_fragments import PRINTS
    from math import sqrt,floor
    pending={'pattern_'+digest('v4_print_'+k)[:20]:k for k in PRINT_PROBES}
    out={}
    for row in rows:
        rid=row['id']
        if rid not in pending:continue
        k=pending[rid]
        addition,x,y=PRINT_PROBES[k]
        p=x/100
        fn={'x**3':p**3,'Math.sqrt(x)':sqrt(p),'Math.abs(x*2-1)':abs(2*p-1),'1-(1-x)**3':1-(1-p)**3}
        require(floor(fn[PRINTS[k]['mapping']]*100+.5)==y,'print behavior')
        new=deepcopy(row)
        msg=next(m for m in new['messages'] if m['role']=='user')
        part,=[p for p in msg['content'] if p['type']=='text']
        part['text']=addition+'\n'+part['text']
        out[rid]=new
    require(len(out)==len(pending),'print references')
    return out

