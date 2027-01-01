"""Interactive graphic design studies. Generated targets are compiled and driven in Chromium."""
from v4_diversity import answer, user, fence, supervised
from v4_quality import preference_repairs

# Independent vector drawings. Every composition exposes a visual parameter t.
PRINTS=[
('Foil','a tunnel of rotating rectangular apertures','perspective twist',
'''{#each Array(26) as _,i}
  <rect x={i*7+25} y={i*4+20} width={430-14*i} height={260-i*8} rx={6+i}
    transform={'rotate('+(i*t*3)+' 240 150)'} fill="none" stroke={i%4?'currentColor':'var(--accent)'} stroke-width={i%4?1:6}/>
{/each}'''),
('Marea','a series of displaced contour lines','wave height',
'''{#each Array(28) as _,i}
  <path d={'M0 '+(60+i*8)+' Q100 '+(120+i*6)+' 180 '+(115+i*5)+' T330 '+(120+i*5-90*t*Math.sin(i/10))+' T480 '+(55+i*8)}
    stroke={i%7?'currentColor':'var(--accent)'} stroke-width={i%7?1:4} fill="none"/>
{/each}'''),
('Afterglow','a striped sun setting behind a diagonal ridge','sunset phase',
'''<circle cx="270" cy={86+t*136} r="86" fill="var(--accent)"/>
{#each Array(16) as _,i}
  <rect y={98+i*10} width="480" height={1+i*.28} fill="var(--paper)"/>
{/each}
<path d="M0 230L140 112L290 230L420 170L480 206V300H0Z"/>
<path d="M0 268L135 190L207 238L380 194L480 276V300H0Z" fill="var(--paper)"/>'''),
('Flora','a Fibonacci seed rosette','phyllotaxis angle',
'''{#each Array(230) as _,i}
  {const angle=$derived((2.39+t*.02)*i)}
  <circle cx={240+Math.cos(angle)*Math.sqrt(i)*8.8} cy={150+Math.sin(angle)*Math.sqrt(i)*8.8}
    r={1+Math.sqrt(i)*.28} fill={i%8?'currentColor':'var(--accent)'}/>
{/each}'''),
('Duet','two interlocking sets of hairline rings','stereo separation',
'''{#each [-1,1] as side}
  {#each Array(30) as _,i}
    <circle cx={240+side*(12+t*80)} cy="150" r={i*4.5} fill="none"
      stroke={side<0?'currentColor':'var(--accent)'} stroke-width="1.7"/>
  {/each}
{/each}'''),
('Register','overprinted kinetic type reading FORM','registration offset',
'''{#each [1,0] as layer}
  <text x={240+layer*(t-.5)*65} y={203-layer*t*33} text-anchor="middle" font-size="158"
    font-weight="950" font-family="system-ui" letter-spacing="-12" textLength="390" lengthAdjust="spacingAndGlyphs"
    fill={layer?'var(--accent)':'currentColor'}>FORM</text>
{/each}'''),
('Transit','an editorial rail map with a traveling marker','journey progress',
'''<path d="M12 245 H90 L198 137 H266 L385 18 H468 M60 16 V100 L208 248 H412"
   stroke="currentColor" fill="none" stroke-width="8"/>
<path d="M16 137H464" stroke="var(--accent)" stroke-width="14"/>
{#each [60,97,198,266,390] as x}
  <circle cx={x} cy="137" r="8" fill="var(--paper)" stroke="currentColor" stroke-width="3"/>
{/each}
<circle cx={16+448*t} cy="137" r="14" stroke="var(--paper)" stroke-width="4"/>'''),
('Prism','a paper accordion of alternating facets','fold height',
'''{#each Array(12) as _,i}
  {const x=$derived(24+36*i)}
  {const dy=$derived((i%2?1:-1)*(5+t*25))}
  <path d={'M'+x+' '+(66+dy)+' l36 '+(-2*dy)+' v168 l-36 '+(2*dy)+'Z'}
    fill={i%2?'currentColor':'var(--accent)'} opacity={.6+i/32}/>
{/each}'''),
('Pulse lab','a mirrored signal envelope','sample frequency',
'''{#each Array(80) as _,i}
  {const a=$derived(6+108*Math.abs(Math.sin(i*(.07+t*.3))*Math.sin(i*Math.PI/80)))}
  <path d={'M'+(4+i*6)+' '+(150-a)+'v'+2*a} stroke-width="4" stroke-linecap="round"
     stroke={i<80*t?'var(--accent)':'currentColor'}/>
{/each}'''),
('Eclipse','a solar eclipse and its corona','lunar transit',
'''{#each Array(72) as _,i}
  <path d={i%3?'M240 27v15':'M240 9v33'} stroke="currentColor" stroke-width="2" transform={'rotate('+i*5+' 240 150)'}/>
{/each}
<circle cx="240" cy="150" r="96" fill="var(--accent)"/>
<circle cx={108+264*t} cy="150" r="91" fill="var(--paper)"/>'''),
('Orbit','a tilted orbital model with satellites','orbital phase',
'''<circle cx="240" cy="150" r="35" fill="var(--accent)"/>
{#each [-38,0,38] as angle,i}
  {const phase=$derived(t*5*(i+1)+i)}
  <g transform={'rotate('+angle+' 240 150)'}>
    <ellipse cx="240" cy="150" rx="177" ry="54" fill="none" stroke="currentColor"/>
    <circle cx={240+177*Math.cos(phase)} cy={150+54*Math.sin(phase)} r={6+i*3}/>
  </g>
{/each}'''),
('Loom','a woven grid of displaced diagonals','warp tension',
'''{#each Array(16) as _,i}
  <path d={'M'+(i*33-60)+' 0q'+(140*t)+' 125 50 300'} stroke="currentColor" stroke-width="14" fill="none"/>
  <path d={'M0 '+(i*20)+' q235 '+(70*Math.cos(4*t+i/8))+' 480 0'}
    stroke="var(--accent)" stroke-width="6" fill="none"/>
{/each}''')
]
SOLIDS=[
 ('Core','subdivided icosahedron','IcosahedronGeometry(1.1,1)'),
 ('Vessel','faceted torus','TorusGeometry(.83,.31,10,24)'),
 ('Knot','trefoil','TorusKnotGeometry(.65,.16,68,6)'),
 ('Keystone','tapered column','CylinderGeometry(.46,.87,1.46,9,3)'),
 ('Geode','dodecahedron','DodecahedronGeometry(1.12)'),
 ('Lantern','octahedral grid','OctahedronGeometry(1.17,2)'),
 ('Latitude','spherical graticule','SphereGeometry(1.08,16,10)'),
 ('Module','subdivided rectangular solid','BoxGeometry(1.5,1.2,1.45,4,3,4)')]
# CPU geometry, projected through a genuine perspective camera. The SVG is
# the drawing surface. No GPU context or permanent animation loop is required.
PROJECTION="""  import { GEOM, WireframeGeometry, PerspectiveCamera, Vector3, Euler } from 'three';
  const shape = new GEOMETRY;
  const wire = new WireframeGeometry(shape);
  const xyz = wire.getAttribute('position');
  const points = Array.from({length:xyz.count},(_,i)=>new Vector3().fromBufferAttribute(xyz,i));
  shape.dispose();
  wire.dispose();
  const camera = new PerspectiveCamera(38,480/300,.1,20);
  camera.position.z = 4.3;
  camera.updateMatrixWorld();
  function project(t:number) {
    const orientation = new Euler(.3+t*.77, t*Math.PI*1.6, -.18);
    const vertices = points.map(p=>p.clone().applyEuler(orientation).project(camera));
    return Array.from({length:vertices.length/2},(_,i)=>{
      const a=vertices[2*i], b=vertices[2*i+1];
      return {x1:240*(1+a.x),y1:150*(1-a.y),x2:240*(1+b.x),y2:150*(1-b.y),depth:a.z+b.z};
    }).sort((a,b)=>b.depth-a.depth);
  }
  let lines = $derived(project(t));"""
WIRE="""{#each lines as line,i}
  <line x1={line.x1} y1={line.y1} x2={line.x2} y2={line.y2}
    stroke={i>lines.length*.72?'var(--accent)':'currentColor'} stroke-width={i>lines.length*.72?2:1}
    stroke-opacity={.17+.83*i/lines.length}/>
{/each}"""
# Label, function of x, perceptual effect, control type. A rejected variant
# breaks one observed invariant. The browser checks all variants at three inputs.
MAPS=[
 ('Linear','x','direct position'),
 ('Soft start','x*x','quadratic acceleration'),
 ('Coast','1-(1-x)**2','quadratic deceleration'),
 ('Ease','x*x*(3-2*x)','smoothstep interpolation'),
 ('Pulse','1-Math.abs(2*x-1)','out-and-back sweep'),
 ('Hold','Math.min(1,x*2)','finish halfway and hold'),
 ('Delay','Math.max(0,x*2-1)','hold the first half'),
 ('Quantize','Math.floor(x*5)/5','five equal increments'),
 ('Snap','Math.round(x*4)/4','snap to quarter positions'),
 ('Sine','Math.sin(Math.PI*x/2)','sine ease out'),
 ('Return','(1-Math.cos(2*Math.PI*x))/2','smooth round trip'),
 ('Reverse','1-x','reverse direction'),
 ('Arc','Math.sqrt(1-(1-x)**2)','circular ease out'),
 ('Log','Math.log1p(9*x)/Math.log(10)','log compression'),
 ('Orbit','(1+Math.sin(2*Math.PI*x))/2','one sine cycle from center'),
 ('Focus','Math.sqrt(x)','square root response'),
 ('Fold','Math.abs(x*2-1)','fold around center'),
 ('Wind','x**3','cubic speedup'),
 ('Brake','1-(1-x)**3','cubic slowdown'),
 ('Sweep','(1-Math.cos(Math.PI*x))/2','cosine ease in-out'),
 ('Drift','1-Math.cos(Math.PI*x/2)','sine ease in'),
 ('Cut','x<.5?0:1','cut at halfway'),
 ('Double','(x*2)%1','two sawtooth cycles'),
 ('Bounce','Math.abs(Math.sin(2*Math.PI*x))','two arched peaks'),
 ('Split','x<.5?2*x*x:1-2*(1-x)**2','quadratic ease in-out'),
 ('Lift','1-Math.sqrt(1-x*x)','circular ease in'),
 ('Spring','Math.min(1,1-Math.exp(-6*x)*Math.cos(9*x))','damped spring with capped overshoot'),
 ('Trace','x**3*(x*(6*x-15)+10)','quintic smoothing'),
 ('Stairs','Math.ceil(x*6)/6','round up to sixths'),
 ('Mirror','1-x*x','reverse quadratic motion')]
PALETTES=[
 ('#f8eeda','#28211d','#bc3518','Georgia,serif'),
 ('#121920','#daedee','#7ce8bb','system-ui'),
 ('#1932a0','#fffbe7','#ffc252','ui-monospace,monospace'),
 ('#f2e4f1','#411439','#b82367','system-ui'),
 ('#ebede1','#143e37','#be4417','Georgia,serif')]
BASE="""<script lang="ts">
  import { Tween, prefersReducedMotion } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';
  let position = $state(25);
  const playhead = new Tween(.25);
  function seek(n:number) {
    position = Math.min(100,Math.max(0,n));
    void playhead.set(position/100,{duration:prefersReducedMotion.current?0:320,easing:cubicOut});
  }
  let x = $derived(playhead.current);
  let t = $derived(RESPONSE);
PROJECTION
</script>
<section aria-label="TITLE study">
  <header><strong>TITLE</strong><span>EDITION</span></header>
  <svg viewBox="0 0 480 300" aria-hidden="true" fill="currentColor">
DRAWING
  </svg>
  <footer>
    <div><span>PARAMETER</span><output aria-live="polite">{Math.round(t*100)}%</output></div>
    CONTROL
  </footer>
</section>
<style>
  section {--paper:PAPER;--accent:ACCENT; font:1rem/1.4 system-ui; color:INK; background:var(--paper); padding:clamp(1rem,4vw,2.8rem); container-type:inline-size}
  header,footer div {display:flex; align-items:baseline; justify-content:space-between; gap:.7rem; flex-wrap:wrap}
  header {padding-bottom:.9rem; border-bottom:1px solid currentColor}
  strong {font:WEIGHT clamp(2.2rem,10cqw,6rem)/1.05 FACE; letter-spacing:-.055em}
  header span,output {font:600 .82rem ui-monospace,monospace; text-transform:uppercase; letter-spacing:.07em}
  svg {display:block; width:100%; max-height:58svh; margin:.6rem auto}
  footer {border-top:1px solid currentColor; padding-top:1rem}
  footer div {margin-bottom:.5rem}
  :focus-visible {outline:3px solid currentColor; outline-offset:3px}
CONTROLSTYLE
  LAYOUT
</style>"""
CONTROLS=[
 ('a labeled range and reset button',"""<input type="range" min="0" max="100" aria-label="Progress" value={position} oninput={e=>seek(+e.currentTarget.value)}/>
    <button type="button" onclick={()=>seek(25)}>Reset</button>""",
  'input {display:block;width:100%;margin:0;min-height:44px;accent-color:var(--accent)}'),
 ('four selectable preset buttons',"""{#each [0,25,63,100] as v}
      <button type="button" aria-pressed={position===v} onclick={()=>seek(v)}>{v}%</button>
    {/each}""",'button[aria-pressed=true] {background:var(--accent);color:var(--paper)}'),
 ('an accessible select menu with four stops',"""<select aria-label="Position" value={position} onchange={e=>seek(+e.currentTarget.value)}>
      {#each [0,25,63,100] as v}<option value={v}>{v}%</option>{/each}
    </select>""",'select {min-height:44px;width:100%;padding:.5rem;color:inherit;background:var(--paper);font:inherit;border:1px solid}'),
 ('previous and next controls with bounded steps',"""<button type="button" disabled={position===0} onclick={()=>seek(position-25)}>Back</button>
    <button type="button" disabled={position===100} onclick={()=>seek(position+25)}>Next</button>""",
  'button:disabled {opacity:.58;cursor:default}'),
 ('a slider with arrow key and Home/End support',"""<input type="range" aria-label="Scroll through poses" min="0" max="100" value={position} oninput={e=>seek(+e.currentTarget.value)}/>""",
  'input {min-height:44px;display:block;width:100%;margin:0;accent-color:var(--accent)}')]
BUTTONS='button {min-height:44px;min-width:44px;margin:.2rem .2rem .2rem 0;border:1px solid;background:transparent;color:inherit;font:inherit;cursor:pointer;padding:.4rem .65rem}'
LAYOUTS=['','@container (width>580px){header {flex-direction:row-reverse}footer {display:grid;grid-template-columns:1fr 1fr;gap:.5rem;align-items:center}}',
         'header {align-items:flex-start;flex-direction:column} strong {font-style:italic}',
         '@container (width>640px){footer {display:flex;gap:.6rem;align-items:center}footer div {flex:1; margin:0}}']

def studies():
    for scene in range(20):
        if scene<len(PRINTS):
            name,description,parameter,drawing=PRINTS[scene]
            projection=''
        else:
            name,label,geom=SOLIDS[scene-len(PRINTS)]
            description=f'a depth-sorted wireframe of a Three.js {label} in perspective'
            projection=PROJECTION.replace('GEOMETRY',geom).replace('GEOM',geom.split('(')[0])
            parameter='turntable angle'
            drawing=WIRE
        paper,ink,accent,face=PALETTES[scene%5]
        for i,(edition,mapping,effect) in enumerate(MAPS):
            kind=(scene+i)%5
            ui,control,style=CONTROLS[kind]
            layout=LAYOUTS[(scene+i)%4]
            fields={'CONTROLSTYLE':style+('\n  '+BUTTONS if '<button' in control else ''),'CONTROL':control,
                     'EDITION':edition,'TITLE':name,'PARAMETER':parameter.capitalize(),'PROJECTION':projection,
                     'DRAWING':drawing,'RESPONSE':mapping,'PAPER':paper,'INK':ink,'ACCENT':accent,
                     'FACE':face,'WEIGHT':'500' if face.startswith('Georgia') else '770','LAYOUT':layout}
            code=BASE
            for k,v in fields.items(): code=code.replace(k,v)
            q=(f'Create {name}, a responsive Svelte 5 interactive print showing {description}. Use {ui} to adjust {parameter}. '
               f'Start at 25 percent. Use {effect} with t = {mapping} for x between 0 and 1. Show the rounded mapped percentage. '
               f'Tween interrupted changes from the visible position and respect reduced motion. Use {ink} on {paper} with {accent} accents.')
            # Observable faults, never just a different code comment or filename.
            fault=(scene*3+i)%5
            src,replace,issue=[
                ('seek(n:number) {','seek(n:number) { n=25;','Changing the control leaves the print at its initial position.'),
                ('position/100','position*.005','The playhead only covers half its range.'),
                ('prefersReducedMotion.current?0:320','320','The print still animates with reduced motion enabled.'),
                ('Math.round(t*100)','Math.round(t*100)+1','The readout is one point above the mapped position.'),
                ('width:100%; max-height:58svh','width:58rem; max-height:58svh','The drawing overflows a narrow phone.')
            ][fault]
            if code.count(src)!=1:raise ValueError(src)
            bad=code.replace(src,replace)
            # Copy/paste errors between two different artworks can typecheck.
            # Use a distinct incorrect response for each task and replay it.
            if i>=22:
                wrong=MAPS[20 if scene==18 else scene][1]
                bad=code.replace('let t = $derived('+mapping+');','let t = $derived('+wrong+');')
                fault=1
                issue='The playhead uses a response curve copied from another print. Restore the specified response.'
            path='src/lib/prints/'+name.replace(' ','')+'/'+edition.replace(' ','')+'.svelte'
            yield dict(path=path,key=f'{scene}_{i}' ,scene=scene,curve=i,kind=kind,fault=fault,prompt=q,issue=issue,
                       good=code,bad=bad,mapping=mapping)

def ui_pairs():
    yield from preference_repairs()
    for r in studies():
        # Reserve independent control/curve combinations for the supervised split.
        if r['curve']>=15 or (r['curve']==14 and r['scene']<17):continue
        why='Check input, interpolated geometry and the displayed percentage at matching positions.'
        yield dict(id='dpo_print_'+r['key'],category='svelte5_sk37_canon',
                   prompt_messages=[user(r['prompt']+' Fix this regression. '+r['issue']+'\n'+fence('svelte',r['bad']))],
                   chosen=answer(fence('svelte',r['good']),why),rejected=answer(fence('svelte',r['bad']),why))

def ui_sft():
    for r in studies():
        if r['curve']<15:continue
        row=supervised('v4_print_'+r['key'],r['prompt'],fence('svelte',r['good']),'spatial_ui' if r['scene']>=12 else 'vector_ui')
        if r['curve'] in range(15,20):
            image='prints/'+r['key']+'.png'
            row.update(images=[image],is_multimodal=True)
            row['messages'][0]['content']=[dict(type='image',image=image),dict(type='text',text='Use the reference composition. '+r['prompt'])]
        yield row
