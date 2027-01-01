"""Interactive Svelte artwork, control contracts and focused reconstruction of existing browser fixtures."""
import json, re
from v4_diversity import fence
import v4_studio as studio
import v4_scroll as scroll

def print_task(key):
    r=next(x for x in studio.studies() if 'v4_print_'+x['key']==key)
    name,model,geometry=studio.SOLIDS[r['scene']-len(studio.PRINTS)]
    label,formula,response=studio.MAPS[r['curve']]
    ui,control,_=studio.CONTROLS[r['kind']]
    code=r['good']
    chunks=dict(solid='const shape = new '+geometry+';',mapping='let t = $derived('+formula+');',control=control)
    for text in chunks.values():
        if code.count(text)!=1:raise ValueError(key)
    q=(f'Svelte 5 and Three.js. Complete the {name} {model} print with {ui}. '
       f'Use {geometry.split("(")[0]} and a {response} ({formula}) from normalized tween x. '
       'Return a JSON object of replacement snippets for solid (declare shape), mapping (derive t) and control (markup). '
       'The host uses position from 0 to 100, seek(percent), and reset at 25. Menu and preset stops are 0, 25, 63, 100. Steps are 25.')
    return q,json.dumps(chunks,ensure_ascii=False)

def travel_task(key):
    i,j=map(int,key.split('_')[-2:])
    name,_,brief,_,_,_,geometry=scroll.SCENES[i]
    engine,imports,body=scroll.RUNTIMES[j]
    row=next(r for r,_,_ in scroll.examples() if r['id']==key)
    src=row['messages'][-1]['content']
    snippets=dict(imports=imports,driver=body,drawing=geometry)
    for k,v in snippets.items():
        if v and v not in src:raise ValueError((key,k))
    q=(f'Finish a Svelte 5 scroll illustration in a 560×300 SVG. {brief} Use {engine} for reversible progress. '
       'Supply JSON with imports, driver and drawing strings. The driver runs inside the motion-enabled effect. '
       'Use hero (element), distance() in pixels and paint(fraction) and return cleanup. The SVG sees p from 0 to 1. Use CSS variables for ink and paper.')
    q+=(' Register ScrollTrigger and refresh paint after layout changes. Kill the instance when unmounting.' if j else
        ' Listen passively, derive progress from the bounding box and disconnect the observer on teardown.')
    return q,json.dumps(snippets,ensure_ascii=False)

# Title, art direction, ink / stock / accent, scene-specific responsive SVG.
SCENES=[
('Interlace','Bend a woven field of cubic threads toward the bottom right. Alternate warm and cool strands.',
 '#faf2df','#161434','#ff8b62',"""  {#each Array(32) as _,i}
    <path d={'M24 '+(30+8*i)+' C170 '+(310-8*i)+' 290 '+(20+i*t*11)+' 456 '+(275-7*i)}
      fill="none" stroke={i%3?'currentColor':'var(--accent)'} stroke-width={1+i/32}/>
  {/each}"""),
('Egress','Use diminishing portal frames to suggest a moving vanishing point on a tunnel wall.',
 '#142822','#e4e9d9','#ab3d17',"""  {#each Array(19) as _,i}
    <rect x={i*10+30+t*i*2} y={18+7*i} width={420-20*i} height={264-14*i}
      transform={'rotate('+(i*t*2-10)+' 240 150)'} rx={3+i/2}
      fill="none" stroke={i%4?'currentColor':'var(--accent)'} stroke-width={1+i/8}/>
  {/each}"""),
('Corona','Place triangular rays around a warm solar disc and fold them tangentially as the control advances.',
 '#ffdfb1','#522131','#fa7445',"""  <g transform="translate(240 150)">
    {#each Array(60) as _,i}
      <path transform={'rotate('+i*6+')'} d={'M0 -62 L'+(42*t)+' -138 L5 -62Z'}
        fill={i%5?'currentColor':'var(--accent)'}/>
    {/each}
    <circle r={25+30*t} fill="var(--accent)"/>
  </g>"""),
('Orbitals','Stage elliptical electron paths in a rotating ring system. Make the satellites drift at independent angular rates.',
 '#eff4ff','#12275c','#f7d33c',"""  <g transform="translate(240 150)">
    {#each Array(8) as _,i}
      <g transform={'rotate('+(i*22.5+t*42)+')'}>
        <ellipse rx="133" ry={36+i*5} stroke="currentColor" fill="none"/>
        <circle cx={133*Math.cos((i+2)*t)} cy={(36+i*5)*Math.sin((i+2)*t)} r={4+i/2} fill="var(--accent)"/>
      </g>
    {/each}
  </g>"""),
('Marée','Stack cut-paper waves, varying phase with depth. Leave a rising sun visible behind the crest.',
 '#2d204f','#f5d1e3','#d13220',"""  <circle cx={90+300*t} cy={84-24*t} r="48" fill="var(--accent)"/>
  {#each Array(13) as _,i}
    {const y=$derived(116+13*i)}
    {const lift=$derived(40*Math.cos(i*.32+5*t))}
    <path d={'M0 '+y+' Q60 '+(y+lift)+' 120 '+y+' T240 '+y+' T360 '+y+' T480 '+y+' V300 H0Z'}
      fill={i%2?'var(--sheet)':'currentColor'}/>
  {/each}"""),
('Parallax','Draw a cubical lattice in perspective. Rotate about Y and shrink distant spheres with projected depth.',
 '#c1f4f2','#0e2c36','#efb453',"""  {#each Array(125) as _,i}
    {const a=$derived((i%5-2)*33)}
    {const b=$derived((Math.floor(i/25)-2)*33)}
    {const theta=$derived(t*1.4)}
    {const z=$derived(b*Math.cos(theta)-a*Math.sin(theta))}
    {const scale=$derived(320/(320+z))}
    <circle cx={240+scale*(a*Math.cos(theta)+b*Math.sin(theta))}
      cy={150+scale*((Math.floor(i/5)%5-2)*33+.17*z)}
      opacity={scale*.61} r={scale*5} fill={i%5===2?'var(--accent)':'currentColor'}/>
  {/each}"""),
('Traverse','Reveal an expedition path over a graticule. Tie the dash offset to travel distance, and keep the route visible underneath.',
 '#192738','#f4efd9','#ab3217',"""  {#each Array(15) as _,i}
    <path d={'M'+(30+30*i)+' 20v260'} stroke="currentColor" stroke-opacity=".3"/>
  {/each}
  {#each [false,true] as active}
    <path d="M28 250Q90 220 100 140T205 124T335 110T450 28" fill="none"
      pathLength="1" stroke-width={active?8:2} stroke-linecap="round"
      stroke={active?'var(--accent)':'currentColor'} stroke-dasharray={active?'1 1':'none'} stroke-dashoffset={active?1-t:0}/>
  {/each}"""),
('Relay','Arrange radiating arcs and a rotating sweep like a marine radar with scattered echoes.',
 '#c2f3c6','#122d23','#fc9551',"""  <g transform="translate(240 150)">
    {#each Array(6) as _,i}
      <circle r={22+22*i} stroke="currentColor" fill="none" stroke-opacity=".6"/>
      <circle cx={22*i*Math.sin(i*2)} cy={22*i*Math.cos(i*2)} r={2+i/2} fill="var(--accent)"/>
    {/each}
    <path transform={'rotate('+t*340+')'} d="M0 0L0 -132A132 132 0 0 0 -100 -86Z" fill="currentColor" opacity=".26"/>
    <path transform={'rotate('+t*340+')'} d="M0 0V-132" stroke="var(--accent)" stroke-width="3"/>
  </g>"""),
('Bellows','Open a concertina of alternating paper folds around the center. Vary width and perspective together.',
 '#2e1857','#ece5ff','#bf2851',"""  {#each Array(18) as _,i}
    {const w=$derived(8+14*t)}
    {const start=$derived(240+(i-9)*w)}
    {const y=$derived(i%2?20:0)}
    <path d={'M'+start+' '+(30+y)+' l'+w+' '+(20-2*y)+' v220 l-'+w+' '+(2*y-20)+' Z'}
      fill={i%2?'currentColor':'var(--accent)'}/>
  {/each}"""),
('Flux','Make a mirrored spectrum of vertical capsules with a bright crest, sampled from two coupled oscillations.',
 '#f4eaca','#202136','#ffa347',"""  {#each Array(48) as _,i}
    {const h=$derived(6+91*Math.abs(Math.sin(.15*i+t*5)*Math.cos(.22*i-t*4)))}
    <rect x={26+i*9} y={150-h} width="5" height={2*h} rx="2.5"
      fill={h>68?'var(--accent)':'currentColor'}/>
  {/each}"""),
('Cairn','Assemble an axonometric tower of floating rhombi with offset shadows. Compress the stack smoothly.',
 '#173233','#e6f4e3','#ae3c25',"""  {#each Array(9) as _,i}
    <g transform={'translate('+(240+12*Math.sin(i+t*4))+' '+(246-i*(22-t*12))+')'}>
      <path d="M-90 0L0 -36L90 0L0 36Z" fill={i===8?'var(--accent)':'currentColor'}/>
      <path d="M-90 0L0 36L90 0L90 5L0 41L-90 5Z" fill="var(--sheet)"/>
    </g>
  {/each}"""),
('Helix','Project two helical strands and their crossbars. Use radius and opacity as depth cues.',
 '#ffeda7','#331b31','#ff857c',"""  {#each Array(33) as _,i}
    {const angle=$derived(i*.28+t*5)}
    {const x=$derived(28+i*13)}
    <line x1={x} x2={x} y1={150-90*Math.sin(angle)} y2={150+90*Math.sin(angle)} stroke="currentColor" opacity=".4"/>
    {#each [-1,1] as side}
      {const z=$derived(side*Math.cos(angle))}
      <circle cx={x} cy={150+side*90*Math.sin(angle)} r={6+3*z}
        opacity={.72+.27*z} fill={side===1?'currentColor':'var(--accent)'}/>
    {/each}
  {/each}""")]
# Input API, local state, component, test actions via native DOM and expected final position.
CONTROLS=[
 ('Fine tune','a native range from zero to 100 with a return-to-origin button','',
  """<input aria-label="Fine tune" type="range" min="0" max="100" value={p} oninput={e=>move(e.currentTarget.valueAsNumber)}/>
    <button onclick={()=>move(25)}>Reset</button>""","range",66),
 ('Print run','an edition selector with proof, press and final stages at 25%, 75% and 100%','',
  """<select aria-label="Print stage" value={p} onchange={e=>move(Number(e.currentTarget.value))}>
      <option value="25">Proof</option><option value="75">Press</option><option value="100">Final</option>
    </select>""","select",75),
 ('Compare','a toggle for comparing the original quarter pose with a completed study','',
  """<button aria-pressed={p===100} onclick={()=>move(p===100?25:100)}>Compare final</button>""","click",100),
 ('Frame walk','two buttons that move by a fifth of the range. Disable stepping at the corresponding endpoint','',
  """<button disabled={p===0} onclick={()=>move(p-20)}>Previous</button>
    <button disabled={p===100} onclick={()=>move(p+20)}>Next</button>""","last",45),
 ('Exposure','a luminance control where the input is squared and scaled to a percentage','',
  """<input type="range" min="0" max="10" step="1" aria-label="Exposure" value={Math.round(Math.sqrt(p))}
      oninput={e=>move(e.currentTarget.valueAsNumber**2)}/>""","square",81),
 ('Sequence','a single button cycling from draft to a near-complete image, an empty plate and back to draft',
  'const frames = [25,90,0] as const; let frame=$state(0);',
  """<button onclick={()=>{frame=(frame+1)%frames.length;move(frames[frame])}}>Cycle pose</button>""","click",90),
 ('Doubling','a button to double progress up to the limit and one to halve it','',
  """<button onclick={()=>move(p*2)}>Double</button>
    <button onclick={()=>move(Math.round(p/2))}>Halve</button>""","click",50),
 ('Exposure pair','a native checkbox switching between 25 and 85 percent','',
  """<label><input type="checkbox" checked={p===85} onchange={e=>move(e.currentTarget.checked?85:25)}/> High exposure</label>""","check",85),
 ('Position','a numeric form that commits a bounded percentage on submit','let draft=$state(25);',
  """<form onsubmit={e=>{e.preventDefault();if(Number.isFinite(draft))move(draft)}}>
      <input type="number" min="0" max="100" required aria-label="Position" bind:value={draft}/>
      <button type="submit">Apply</button>
    </form>""","form",58),
 ('Flip','a pair of controls to reflect about the midpoint and to return to the original','',
  """<button onclick={()=>move(100-p)}>Invert</button>
    <button onclick={()=>move(25)}>Original</button>""","click",75),
 ('Plates','a group of three mutually exclusive buttons at 25, 62 and 96 percent','',
  """{#each [25,62,96] as value}
      <button aria-pressed={p===value} onclick={()=>move(value)}>{value}%</button>
    {/each}""","last",96)]


STYLES=[
('left-weighted monograph with a spanning caption',
 '@container (min-width:46rem){article{display:grid;grid-template-columns:3fr 7fr;align-items:center}footer{grid-column:span 2}h1{font-size:5cqw}}'),
('poster with a centered italic title',
 'h1{font-style:italic;text-align:center}header{text-align:center}'),
('bottom-captioned print on wide screens',
 '@container (min-width:40rem){article{display:flex;flex-direction:column}header{order:1}footer{order:2}svg{max-height:50vh}}'),
('editorial folio with a hairline title rule',
 'header{border-bottom:1px solid;display:flex;align-items:baseline;justify-content:space-between;flex-wrap:wrap}'),
('right-aligned atlas caption',
 'header{text-align:right}h1{font-weight:400}')]
EASE=['cubicInOut','sineOut','quadInOut','quartOut','cubicOut','quintInOut','sineInOut','quadOut','cubicIn','quartInOut','quintOut']
def cards():
    for i,(title,brief,fg,bg,accent,svg) in enumerate(SCENES):
        for j,(label,request,decl,control,action,target) in enumerate(CONTROLS):
            if i==j and i<9:continue
            style,extra=STYLES[(i+j)%len(STYLES)]
            ease=EASE[j]
            face=['Georgia,serif','system-ui','ui-monospace,monospace'][(i+2*j)%3]
            q=(f'Build “{title}” as a responsive Svelte 5 art panel in strict TypeScript. {brief} '
               f'Use a {style} with {face} type. Paper {bg}, foreground {fg}, accent {accent}. '
               f'Provide {request}. Begin at 25%. Show the destination percentage and tween the art with {ease} over 320 ms, instant under reduced motion.')
            code=f"""<script lang="ts">
  import {{Tween, prefersReducedMotion}} from 'svelte/motion'
  import {{{ease}}} from 'svelte/easing'
  let p=$state(25)
  {decl}
  const progress=new Tween(.25)
  function move(n:number) {{
    p=Math.min(100, Math.max(0,n))
    void progress.set(p/100,{{duration:prefersReducedMotion.current?0:320, easing:{ease}}})
  }}
  let t=$derived(progress.current)
</script>

<section aria-label="{title}">
  <article>
    <header><span>{label}</span><h1>{title}</h1></header>
    <svg viewBox="0 0 480 300" role="img" aria-label="{brief.split('.')[0]}">
{svg}
    </svg>
    <footer>
      <output aria-live="polite">{{p}}%</output>
      {control}
    </footer>
  </article>
</section>

<style>
  section{{--sheet:{bg};--accent:{accent};background:var(--sheet);color:{fg};container-type:inline-size}}
  article{{padding:clamp(16px,4cqw,60px);font:1rem system-ui}}
  h1{{font:600 clamp(2.4rem,9cqw,7rem)/1.08 {face};letter-spacing:-.055em;margin:.5rem 0}}
  span,output{{font:600 .87rem ui-monospace,monospace;text-transform:uppercase;letter-spacing:.1em}}
  svg{{display:block;width:100%;max-height:56vh;margin:1rem auto}}
  footer{{width:100%;border-top:1px solid;display:flex;gap:.5rem;flex-wrap:wrap;align-items:center;padding-top:1rem}}
  output{{margin-right:auto}}
  footer :global(:is(input,button,label,select)){{font:inherit;color:inherit;accent-color:var(--accent);min-height:44px;max-width:100%;box-sizing:border-box;vertical-align:middle}}
  footer :global(:is(button,select,input[type=number])){{border:1px solid;background:var(--sheet);padding:.55rem .9rem;cursor:pointer}}
  footer :global(button[aria-pressed=true]){{color:var(--sheet);background:{fg}}}
  footer :global(:focus-visible){{outline:3px solid;outline-offset:3px}}
  {extra}
</style>"""
            yield q,code,dict(action=action,target=target,title=title,control=label)


def build(dest):
    from v4_workshop_gate import WEB, run
    import shutil,tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        (d/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        shutil.copyfile(WEB/'package.json',d/'package.json')
        (d/'vite.config.ts').write_text("""import {defineConfig} from 'vite-plus'
import {svelte} from '@sveltejs/vite-plugin-svelte'
export default defineConfig({plugins:[svelte({compilerOptions:{runes:true}})],build:{modulePreload:false,rolldownOptions:{output:{codeSplitting:false}}}})""")
        (d/'tsconfig.json').write_text(json.dumps(dict(contentMappers=[dict(package='@sveltejs/ts-content-mapper')],
            compilerOptions=dict(module='esnext',target='es2023',moduleResolution='bundler',strict=True,noEmit=True,skipLibCheck=True,verbatimModuleSyntax=True))))
        imports=[]
        records=[]
        for i,(q,code,meta) in enumerate(cards()):
            (d/f'Art{i}.svelte').write_text(code)
            imports.append(f"import Art{i} from './Art{i}.svelte'")
            records.append(meta)
        body="""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Interaction studies · Sakae</title>
<style>body{margin:0;background:#18181a}nav{display:flex;gap:1rem;flex-wrap:wrap;align-items:center;justify-content:space-between;color:#eee;padding:1rem;font:500 14px system-ui}
nav select{font:inherit;max-width:100%;padding:.5rem;background:#18181a;color:#eee}</style>
<nav><strong>SAKAE / INTERACTION STUDIES</strong><select aria-label="Choose a study"></select></nav><main></main>"""
        (d/'index.html').write_text(body+'<script type="module" src="/lab.js"></script></html>')
        (d/'lab.js').write_text('\n'.join(imports)+'\nconst views=['+','.join(f'Art{i}' for i in range(len(records)))+']\nwindow.plan='+json.dumps(records)+"""
import {mount,unmount,flushSync} from 'svelte'
let current
const menu=document.querySelector('nav select')
const title=document.createTextNode('')
window.plan.forEach((s,i)=>menu.add(new Option(s.title+' / '+s.control,i)))
window.switchStudy=async i=>{
  if(current)await unmount(current)
  menu.value=String(i)
  current=mount(views[i],{target:document.querySelector('main')})
  flushSync()
}
menu.onchange=()=>window.switchStudy(Number(menu.value))
window.switchStudy(0)
""")
        for cmd in [('tsc','--noEmit','--runExternalCode'),('svelte-check','--tsconfig','./tsconfig.json','--fail-on-warnings'),('vp','build')]:
            print(run(d,WEB/'node_modules/.bin'/cmd[0],*cmd[1:])[-200:],flush=True)
        js,=(d/'dist/assets').glob('*.js')
        css,=(d/'dist/assets').glob('*.css')
        dest.write_text(body+'<style>'+css.read_text()+'</style><script type="module">'+js.read_text().replace('</script','<\\/script')+'</script></html>')

