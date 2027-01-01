"""Responsive perspective studies with a parametric mesh and depth-sorted SVG."""
import json, shutil, tempfile
from pathlib import Path
from v4_patterns import WEB, run, require, digest, fence
from v4_patterns_fragments import pack
from v4_patterns_kernels import compose
from v4_variety_art import CONTROLS,EASE

SURFACES=[
 ('Vessel','a fluted vase with a narrow waist','const r=.58+.15*Math.cos(v*5)+.05*Math.cos(9*u+v*3); return [r*Math.cos(u),v,r*Math.sin(u)]'),
 ('Lattice','a rolling sheet with diagonal ripples','const x=u/Math.PI-1; return [x,.26*Math.cos(5*x+4*v)+.15*Math.sin(6*v),v]'),
 ('Skein','a ribbon with a half twist','const w=.8+v*.34*Math.cos(u/2); return [w*Math.cos(u),v*.34*Math.sin(u/2),w*Math.sin(u)]'),
 ('Halo','a torus with a circular tube','const r=.8+.34*Math.cos(v*Math.PI); return [r*Math.cos(u),.34*Math.sin(v*Math.PI),r*Math.sin(u)]'),
 ('Dune','a corrugated saddle','const x=u/Math.PI-1; return [x,.44*(x*x-v*v)+.08*Math.sin(13*x),v]'),
 ('Corona','a crown with six raised points','const r=.68+.17*v; return [r*Math.cos(u),v*.56+(1+v)*.13*Math.cos(6*u),r*Math.sin(u)]'),
 ('Pinna','a two-turn helicoid with a hollow core','const r=.6+.42*v; return [r*Math.cos(2*u),u/Math.PI-1,r*Math.sin(2*u)]'),
 ('Silk','a draped radial canopy','const r=(1+v)*.53; return [r*Math.cos(u),.6-r*r+.19*r*Math.sin(7*u),r*Math.sin(u)]'),
 ('Orbit','a rippled globe','const r=Math.cos(Math.PI*v/2)*(1+.13*Math.cos(u*6)); return [r*Math.sin(u),Math.sin(v*Math.PI/2),r*Math.cos(u)]'),
 ('Chalice','a hyperboloid of revolution','const r=Math.hypot(.31,.81*v); return [r*Math.cos(u),v,r*Math.sin(u)]'),
 ('Reef','a torus knot band','const r=.72+.25*Math.cos(3*u)+v*.12; return [r*Math.cos(2*u),.4*Math.sin(3*u)+v*.13,r*Math.sin(2*u)]'),
 ('Basin','a dish with concentric waves','const r=.55*(v+1); return [r*Math.cos(u),.6*r*r+.09*Math.sin(16*r)-.24,r*Math.sin(u)]')]
CAMERAS=[
 ('axial turntable','const yaw=.25+3*t, pitch=.32'),
 ('overhead descent','const yaw=1.2, pitch=1.42-t*1.25'),
 ('diagonal orbit','const yaw=4*t, pitch=.35+t*.55'),
 ('pendulum sweep','const yaw=Math.sin(4*t), pitch=.23+.6*Math.cos(4*t)'),
 ('spiraling rise','const yaw=6*t, pitch=t*t*1.35-.32'),
 ('reverse yaw with a pitch arc','const yaw=3-5*t, pitch=.34+.45*Math.sin(t*Math.PI)'),
 ('quarter orbit with eased tilt','const yaw=Math.PI*t/2, pitch=Math.atan(t*2)'),
 ('low-angle tracking','const yaw=Math.PI/3+2*t, pitch=-.58+t*.22')]
MARKS=[
 ('enamel plates','<polygon points={points(f)} fill={f.band%3===0?accent:ink} stroke={paper} stroke-width=".52" opacity={.78+f.light*.2}/>'),
 ('a transparent wire cage','<polygon points={points(f)} fill="none" stroke={f.band%4===0?accent:ink} stroke-width={f.depth>0?.92:.51} opacity={f.depth>0?.95:.23}/>'),
 ('porcelain tiles','<polygon points={points(f)} fill={paper} stroke={ink} stroke-width=".82"/><polygon points={points(f)} fill={accent} opacity={f.light*.72}/>'),
 ('luminous nodes','<circle cx={f.corners[0].x} cy={f.corners[0].y} r={.58+2*f.light} fill={f.depth>0?ink:accent} opacity={.4+.5*f.light}/>'),
 ('inlaid ribbons','<polygon points={points(f)} fill={f.band%2===0?paper:ink} stroke={accent} stroke-width=".4" fill-opacity={.46+f.light*.54}/>'),
 ('duotone facets','<polygon points={points(f)} fill={accent} stroke={accent} stroke-width=".35"/><polygon points={points(f)} fill={ink} opacity={1-f.light}/>')
]
THEMES=[
 ('#162B36','#F5F1E6','#CA4C2C','Georgia,serif','book plate','header{border-block:1px solid;padding-block:.7rem}h1{font-style:italic}'),
 ('#EAFBD2','#0F251D','#A4D64C','system-ui','museum poster','h1{font-weight:825;letter-spacing:-.075em}header{border-top:4px solid;padding-top:1rem}'),
 ('#211731','#F1D8F0','#6547CC','ui-monospace,monospace','calibration sheet','header{flex-direction:row-reverse}h1{font-weight:400}figure{border:1px solid}'),
 ('#E4E0CE','#16161B','#F17B40','Georgia,serif','architectural catalog','header{border-bottom:1px solid;padding-bottom:.75rem}h1{font-weight:400}'),
 ('#F3F6FF','#142764','#75A1FB','system-ui','blueprint','h1{text-transform:uppercase;font-weight:900}figure{background:repeating-linear-gradient(0deg,#ffffff12 0 1px,transparent 1px 24px)}')]
BASE="""<script lang="ts">
  import {Tween,prefersReducedMotion} from 'svelte/motion'
  import {EASE} from 'svelte/easing'
  const ink='INK',paper='PAPER',accent='ACCENT'
  let p=$state(25)
  DECL
  const clock=new Tween(.25)
  function move(n:number){
    p=Math.max(0,Math.min(100,n))
    void clock.set(p/100,{duration:prefersReducedMotion.current?0:320,easing:EASE})
  }
  MESH
</script>
<section style:--ink={ink} style:--paper={paper} style:--accent={accent}>
  <header><h1>TITLE</h1><span>TYPE / EDITION</span></header>
  <figure>
    <svg viewBox="0 0 560 384" role="img" aria-label="BRIEF">
      DRAWING
    </svg>
    <figcaption>PATH · FINISH</figcaption>
  </figure>
  <footer><output aria-live="polite">{p}%</output>CONTROL</footer>
</section>
<style>
  section{background:var(--paper);color:var(--ink);padding:clamp(1rem,4vw,4rem);font:1rem FACE}
  header,footer{display:flex;align-items:center;justify-content:space-between;gap:.7rem;flex-wrap:wrap}
  h1{font-size:clamp(2.4rem,8vw,7rem);letter-spacing:-.05em;margin:0;line-height:1}
  span,figcaption,output{font:550 .75rem/1.5 ui-monospace,monospace;letter-spacing:.09em;text-transform:uppercase}
  figure{margin:1rem 0}figcaption{padding:.5rem;border-inline-start:3px solid var(--accent)}
  svg{display:block;width:100%;max-height:54svh}
  footer{padding-top:1rem;border-top:1px solid}output{margin-right:auto}
  footer :global(:is(button,input,select,label)){box-sizing:border-box;min-height:44px;max-width:100%;font:inherit;color:inherit;accent-color:var(--ink);vertical-align:middle}
  footer :global(:is(button,input[type=number],select)){background:var(--paper);border:1px solid;padding:.55rem .9rem}
  footer :global(button[aria-pressed=true]){background:var(--ink);color:var(--paper)}
  footer :global(:focus-visible){outline:3px solid var(--ink);outline-offset:3px}
  EXTRA
</style>"""
MESH="""function surface(u:number,v:number):[number,number,number]{
    SHAPE
  }
  function camera(t:number) {
    CAMERA
    function project(i:number,j:number){
      const [x,y,z]=surface(i*Math.PI/16,j/8-1)
      const right=x*Math.cos(yaw)+z*Math.sin(yaw)
      const back=z*Math.cos(yaw)-x*Math.sin(yaw)
      const up=y*Math.cos(pitch)-back*Math.sin(pitch)
      const depth=back*Math.cos(pitch)+y*Math.sin(pitch)
      const scale=565/(5-depth)
      return {x:280+scale*right,y:192-scale*up,depth}
    }
    const grid=Array.from({length:33},(_,i)=>Array.from({length:17},(_,j)=>project(i,j)))
    return Array.from({length:512},(_,i)=>{
      const col=Math.floor(i/16),band=i%16
      const a=grid[col],b=grid[col+1]
      const corners=[a[band],a[band+1],b[band+1],b[band]]
      const depth=corners.reduce((sum,p)=>sum+p.depth,0)/4
      return {corners,band,depth,light:Math.min(1,Math.max(0,.5+depth/3))}
    }).sort((a,b)=>a.depth-b.depth)
  }
  POINTS
  let faces=$derived(camera(clock.current))"""


PLANAR=[
 ('Radial','an origami sunburst','const a=i*Math.PI/24; const r=60+36*Math.cos(a*8+5*t); return [280+r*Math.cos(a),192+r*Math.sin(a),a*180/Math.PI+t*95,r]','<polygon points="0,-18 68,0 0,18" fill={color} opacity=".82"/>'),
 ('Strata','tilting strata','return [280+62*Math.sin(i*.115+4*t),64+i*5.4,18*Math.cos(i*.14+4*t),92+i*1.2]','<rect x={-w} y="-5" width={w*2} height="10" fill={paper} stroke={color}/>'),
 ('Fan','a fan of paper vents','return [280,240,(i-23.5)*(1+t*2.8),128+23*Math.cos(i*.56+t)]','<path d={`M-6 0L-14 -${w}L14 -${w}L6 0Z`} stroke={color} fill={paper}/>'),
 ('Arcade','nested arches','return [280+i*t,250-13*Math.sin(t*3+i*.2),0,163-i*3]','<path d={`M-${w} 44V0A${w} ${w} 0 0 1 ${w} 0V44`} fill="none" stroke={color} stroke-width="2"/>'),
 ('Fold','rising cubic curves','const h=Math.sin(i*.12+t*4); return [280,75+4.7*i,6*h,48*h]','<path d={`M-221 0Q-104 ${-w} 0 0T221 0`} fill="none" stroke={color}/>'),
 ('Rings','ellipses chasing an orbit','const u=i*Math.PI/24+t*3; return [280+64*Math.cos(u),192+34*Math.sin(u),130*t+i*3.75,Math.sin(u*3)*21+99]','<ellipse rx={w} ry={w*.6} fill="none" stroke={color}/>'),
 ('Signal','a symmetric waveform','const energy=Math.abs(Math.sin(i*.32+t*6)*Math.cos(i*.09-t*3)); return [68+i*9,192,0,8+120*energy]','<rect x="-3" y={-w} width="6" height={2*w} rx="3" fill={color}/>'),
 ('Marina','shifting wave crests','return [280,84+i*4.4,5*Math.cos(i/7+4*t),10+36*Math.sin(i/6+6*t)]','<path d={`M-212 0q53 ${w} 106 0t106 0t106 0t106 0`} stroke={color} fill="none"/>')]
BANDS=[('every fourth line','i%4===0'),('the second half','i>=24'),('alternating elements','i%2===1'),('the middle third','i>=16&&i<32'),('both end groups','i<6||i>41')]
def catalog(three):
    groups=(SURFACES,CAMERAS,MARKS) if three else (PLANAR,BANDS,[('linear','p'),('accelerating','p*p'),('sinusoidal','Math.sin(p*Math.PI/2)')])
    for item,view,finish_rule,theme,j in compose((*groups,THEMES,range(len(CONTROLS))),285 if three else 112):
        label,request,decl,control,action,target=CONTROLS[j]
        ink,paper,accent,face,style,extra=theme
        ease=EASE[j]
        if three:
            title,brief,shape=item
            path,orbit=view
            finish,mark=finish_rule
            points='' if finish.endswith('nodes') else "const points=(f:ReturnType<typeof camera>[number])=>f.corners.map(p=>p.x+','+p.y).join(' ')"
            mesh=MESH.replace('SHAPE',shape).replace('CAMERA',orbit).replace('POINTS',points)
            drawing='{#each faces as f}\n        '+mark+'\n      {/each}'
            q=f'Model {brief} as a parametric surface in 3D. Render {finish} in a perspective SVG with back-to-front sorting. Use {path}'
        else:
            title,brief,shape,mark=item
            finish,condition=view
            path,curve=finish_rule
            mesh="function draw(i:number,p:number){\n    const t="+curve+"\n    "+shape+"\n  }"
            drawing="""{#each Array(48) as _,i}
        {const [x,y,angle,w]=$derived(draw(i,clock.current))}
        {const color=CONDITION?accent:ink}
        <g transform={`translate(${x} ${y}) rotate(${angle})`}>GLYPH</g>
      {/each}""".replace('CONDITION',condition).replace('GLYPH',mark)
            q=f'Illustrate {brief} using 48 SVG elements. Accent {finish}. Use a {path} response to the tweened value'
        q=(f'Create {title}, a responsive Svelte 5 {style} using {face}, {ink} ink on {paper} with {accent} accents. '
           +q+f' with {request}. Begin at 25%. Show the target percentage, use {ease} for 320 ms, and jump directly under reduced motion. Use strict TypeScript.')
        src=BASE
        for k,val in dict(MESH=mesh,DRAWING=drawing,TYPE='Object' if three else 'Graphic',EASE=ease,INK=ink,PAPER=paper,ACCENT=accent,
                DECL=decl,TITLE=title,EDITION=label,BRIEF=brief,PATH=path,FINISH=finish,CONTROL=control,FACE=face,EXTRA=extra).items():src=src.replace(k,val)
        meta=dict(title=title,control=label,action=action,target=target,genre='mesh' if three else 'graphic',study=[title,path,finish])
        yield q,src,meta,shape,orbit if three else curve,drawing,control

def fill(order,gate,fresh,ledger):
    pools={True:enumerate(catalog(True)),False:enumerate(catalog(False))}
    accepted=[]
    seen=set()
    endpoints=set()
    for i,r in enumerate(order):
        three=i%3!=1
        for n,(q,src,meta,shape,orbit,drawing,control) in pools[three]:
            sig=tuple(meta['study'])
            import math
            t=meta['target']/100
            response={'linear':t,'accelerating':t*t,'sinusoidal':math.sin(t*math.pi/2)}
            end=(sig[0],round(response.get(sig[1],t),9),sig[2]) if not three else sig
            if sig in seen or end in endpoints:continue
            fault=src.replace('p/100,{duration','p/200,{duration')
            require(fault!=src,'missing motion defect')
            def encode(s):return fence('svelte',s)
            base=q+' Return the complete component.'
            if 'chosen' in r:base=q+' Repair the current implementation. The visible artwork stops halfway.\n'+encode(fault)
            row=pack(r,base,encode(src),encode(fault),meta['genre']+'_svelte')
            variant='component'
            if not gate.accept(row):
                variant='integration'
                frame=src
                replacements={'geometry':shape,'drawing':drawing,'control':control,
                              'tween':next(l.strip() for l in src.splitlines() if 'void clock.set(' in l)}
                if three:replacements['camera']=orbit
                else:replacements['response']='const t='+orbit
                for key,value in replacements.items():
                    require(frame.count(value)==1,(key,meta))
                    frame=frame.replace(value,'⟦'+key+'⟧')
                def out(s):
                    values=dict(replacements)
                    if s==fault:values['tween']=values['tween'].replace('p/100','p/200')
                    recovered=frame
                    for k,v in values.items():recovered=recovered.replace('⟦'+k+'⟧',v)
                    require(recovered==s,'scene assembly')
                    return json.dumps(values,ensure_ascii=False)
                base=q+' Implement all marked sections in this host. Return one JSON object keyed by slot name.\n'+encode(frame)
                row=pack(r,base,out(src),out(fault),meta['genre']+'_svelte')
                if not gate.accept(row):continue
            seen.add(sig)
            endpoints.add(end)
            fresh[r['id']]=row
            ledger[r['id']]=dict(kind='gallery',genre=meta['genre'],index=n,variant=variant,source=digest(src),fault=digest(fault))
            accepted.append((src,fault,meta))
            break
        require(r['id'] in fresh,'No gallery match')
    return accepted


def build(items,out,*,isolate=False):
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        (root/'node_modules').symlink_to(WEB/'node_modules',target_is_directory=True)
        shutil.copyfile(WEB/'package.json',root/'package.json')
        (root/'vite.config.ts').write_text("""import {defineConfig} from 'vite-plus'
import {svelte} from '@sveltejs/vite-plugin-svelte'
export default defineConfig({plugins:[svelte({compilerOptions:{runes:true}})],build:{modulePreload:false,rolldownOptions:{output:{codeSplitting:false}}}})""")
        (root/'tsconfig.json').write_text(json.dumps(dict(contentMappers=[dict(package='@sveltejs/ts-content-mapper')],
            compilerOptions=dict(module='esnext',target='es2023',moduleResolution='bundler',strict=True,noEmit=True,skipLibCheck=True,verbatimModuleSyntax=True))))
        for i,(good,bad,_) in enumerate(items):
            (root/f'Exhibit{i}.svelte').write_text(good)
            (root/f'Fault{i}.svelte').write_text(bad)
        for cmd in [('tsc','--noEmit','--runExternalCode'),('svelte-check','--tsconfig','./tsconfig.json','--fail-on-warnings')]:
            print(run(root,WEB/'node_modules/.bin'/cmd[0],*cmd[1:],timeout=480)[-100:],flush=True)
        html="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Form &amp; field · Sakae</title><style>body{margin:0;background:#191919;color:white;font:14px system-ui}nav{display:flex;gap:.7rem;align-items:center;flex-wrap:wrap;padding:1rem}
strong{margin-right:auto;letter-spacing:.16em}select,button{font:inherit}nav :is(select,button){color:white;background:transparent;border:1px solid #888;padding:.6rem;min-height:44px;max-width:100%;min-width:44px}nav select{background:#191919}nav button{cursor:pointer}nav button:hover{color:#131313;background:#eee}@media (max-width:760px){nav{padding:.55rem 1rem;gap:.5rem}nav select{order:2;width:100%}}</style>
<nav><strong>FORM / FIELD</strong><button aria-label="Previous study">←</button><select aria-label="Choose a study"></select><button aria-label="Next study">→</button></nav><main></main>"""
        if isolate:
            # Keep the gallery navigation styles out of the examples being measured.
            css,suffix=html.split('</style>')
            css=css.replace('nav select{background:', 'nav select{height:max(44px,2.75rem);background:')
            html=css.replace('nav','body>nav').replace('strong{','body>nav strong{')+'</style>'+suffix
        (root/'index.html').write_text(html+'<script type="module" src="/index.js"></script></html>')
        for name,filename in [('Exhibit','field.html'),('Fault','fault.html')]:
            views=[name+str(i) for i in range(len(items))]
            imports='\n'.join(f"import {v} from './{v}.svelte'" for v in views)
            (root/'index.js').write_text(imports+'\nconst views=['+','.join(views)+']\nwindow.plan='+json.dumps([m for _,_,m in items])+"""
import {mount,unmount,flushSync} from 'svelte'
const menu=document.querySelector('nav select')
window.plan.forEach((m,i)=>menu.add(new Option([String(i+1).padStart(3,"0"),m.title,m.study[1],m.control].join(' / '),i)))
let live
let queue=Promise.resolve()
window.openStudy=i=>queue=queue.then(async()=>{
  if(live) await unmount(live)
  menu.value=String((i+views.length)%views.length)
  live=mount(views[Number(menu.value)],{target:document.querySelector('main')})
  flushSync()
})
menu.onchange=()=>window.openStudy(Number(menu.value))
document.querySelectorAll('nav button').forEach((b,i)=>b.onclick=()=>window.openStudy(Number(menu.value)+(i?1:-1)))
window.openStudy(0)
""")
            if isolate:
                js=root/'index.js'
                js.write_text(js.read_text().replace('m.title,m.study[1],m.control',
                    'm.title,...(innerWidth<761?[]:[m.study[1],m.control])'))
            print(run(root,WEB/'node_modules/.bin/vp','build',timeout=360)[-180:],flush=True)
            js,=(root/'dist/assets').glob('*.js')
            css,=(root/'dist/assets').glob('*.css')
            (out/filename).write_text(html+'<style>'+css.read_text()+'</style><script type="module">'+js.read_text().replace('</script','<\\/script')+'</script></html>')

