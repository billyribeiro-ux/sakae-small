"""Responsive interaction studios. Generate and test real component sources for both outcomes."""
import json,re,itertools,subprocess
from v4_patterns import CERT,digest,load,WEB,question,require,fence
from v4_patterns_art import catalog,build as bundle
from v4_patterns_fragments import pack

# Each brief has a different hierarchy at desktop and mobile widths.
LAYOUTS=[
('split specimen card with a stacked caption and control column on wide screens',
'''section{display:grid;gap:1.25rem;min-height:68svh;align-content:center}
header{align-items:start;flex-direction:column}
figure{border:1px solid;padding:.8rem}
@media(min-width:820px){
 section{grid-template-columns:2fr minmax(18rem,1fr);align-items:center}
 figure{grid-area:1/1/3/2} header{align-self:end} footer{align-self:start}
 h1{font-size:clamp(2rem,5.5vw,6rem)}
}'''),
('centered engraved medallion with a circular field and a narrow control strip',
'''section{text-align:center}
header{display:grid;justify-items:center;justify-content:center;border:none}
figure{position:relative;isolation:isolate;margin:2rem auto;max-width:62rem}
figure::before{content:"";position:absolute;inset:0 0 2rem;margin:auto;aspect-ratio:1;height:78%;z-index:-1;border-radius:50%;background:color-mix(in oklab,var(--accent) 13%,transparent);box-shadow:0 0 0 .5px,0 0 0 1rem var(--paper),0 0 0 16.5px}
figcaption{border:0}footer{max-width:38rem;margin:auto}
@media(max-width:420px){figure::before{height:60%}}'''),
('instrument panel with a ruled grid and controls above the live viewport',
'''section{display:flex;flex-direction:column;gap:1.1rem}
figure{order:2;background:linear-gradient(90deg,currentColor 1px,transparent 1px),linear-gradient(currentColor 1px,transparent 1px);background-size:32px 32px;background-color:var(--paper);background-blend-mode:overlay;outline:1px solid}
footer{order:1;justify-content:end;border-top:0}
figcaption{background:var(--ink);color:var(--paper);padding:1rem}
@media(min-width:760px){header{align-items:baseline}h1{font-size:4.7vw}}'''),
('print spread with a vertical title rail and bottom action bar that wraps on phones',
'''section{display:grid;gap:.8rem}
header{border-bottom:3px double}
figure{border-inline-start:.4rem solid var(--accent)}
@media(min-width:850px){
 section{grid-template-columns:minmax(7rem,1fr) 5fr}
 header{writing-mode:vertical-rl;transform:rotate(180deg);border:0;justify-content:center}
 h1{font-size:min(6vw,10svh)} footer{grid-column:1/-1} figcaption{text-align:right}
}'''),
('exhibition banner with a wide masthead, shadowed inset print and centered controls',
'''section{background:var(--ink);color:var(--paper)}
figure{margin-block:1.5rem;background:var(--paper);color:var(--ink);padding:1rem;box-shadow:.55rem .55rem var(--accent)}
header{align-items:baseline;border:none}h1{font-size:clamp(2.2rem,9vw,6rem)}
footer{justify-content:center;border-top:none}
footer :global(:is(button,select,input,label)){color:var(--ink);background:var(--paper)}
footer :global(:focus-visible){outline-color:var(--paper)}
footer :global(button[aria-pressed=true]){box-shadow:inset 0 0 0 2px var(--paper)}
output{margin:0}'''),
('compact player with a diagonal ribbon, progress rule and a caption docked to the lower edge',
'''section{position:relative;isolation:isolate;display:grid;gap:1.2rem}
section::before{content:"";position:absolute;inset:0;z-index:-1;background:linear-gradient(112deg,transparent 46%,color-mix(in oklab,var(--accent) 18%,transparent) 46% 62%,transparent 62%)}
figure{border-bottom:2px solid;margin:0}
figure::after{content:"";display:block;background:var(--accent);height:.4rem;width:var(--seek)}
footer{border:0}figcaption{border:0;text-align:right}
@media(min-width:900px){section{grid-template-columns:1fr 2fr}figure{grid-row:span 2}header{display:grid}h1{font-size:5vw}}'''),
('gallery label with the live plate above the title and an offset metadata block',
'''section{display:flex;flex-direction:column;gap:1rem}
figure{order:-1;display:grid;background:color-mix(in srgb,var(--accent) 8%,var(--paper));margin:0}
figcaption{justify-self:end;max-width:18rem}
header{padding-block:.6rem;border-block:1px solid}footer{border:0}
@media(min-width:840px){header{justify-content:start;gap:3rem}h1{font-size:4rem}}'''),
('asymmetric catalog with a numbered baseline, side caption and separate interaction tray',
'''section{counter-reset:panel 1}
header::before{content:counter(panel,decimal-leading-zero);font:italic 2rem Georgia}
header{justify-content:start;gap:1rem}figcaption span{font-weight:700}
footer{border:1px solid;border-radius:1.4rem;padding:.7rem 1rem}
@media(min-width:720px){figure{display:grid;grid-template-columns:1fr 10rem;align-items:end}footer{max-width:40rem;margin-inline:auto}}
''')]

# A point enters each lens after yaw and pitch. Depth is also used for painter sorting.
LENSES=[
 ('a long lens','const k=1070/(9-depth); return {x:280+k*right,y:192-k*up,depth}'),
 ('an orthographic camera','return {x:280+116*right,y:192-116*up,depth}'),
 ('oblique cabinet projection','const shift=depth*.34; return {x:280+101*(right+shift),y:192-101*(up-shift),depth}'),
 ('a cylindrical lens','const d=5-depth; return {x:280+559*Math.atan2(right,d),y:192-559*up/Math.hypot(right,d),depth}'),
 ('a radial fisheye lens','const r=Math.hypot(right,up); const s=r===0?0:470*Math.atan2(r,4-depth)/r; return {x:280+s*right,y:192-s*up,depth}'),
 ('a vertically shifted perspective','const s=550/(5-depth); return {x:280+right*s,y:170-(up-.2)*s,depth}'),
 ('stereographic projection','const r=5-depth; const k=1070/(Math.hypot(r,right,up)+r); return {x:280+k*right,y:192-k*up,depth}'),
 ('a wide perspective','const scale=408/(3.9-depth); return {x:280+right*scale,y:192-up*scale,depth}')]

CLOCKS=[
('a Svelte Tween with the reduced-motion preference checked on input',
'''const clock=new Tween(.25)
  function move(n:number){
    p=Math.max(0,Math.min(100,n))
    void clock.set(p/100,{duration:prefersReducedMotion.current?0:320,easing:EASE})
  }'''),
('an interruptible requestAnimationFrame loop with explicit cancellation on teardown',
'''let current=$state(.25)
  let raf=0
  onDestroy(()=>cancelAnimationFrame(raf))
  function move(n:number){
    cancelAnimationFrame(raf)
    p=Math.min(100,Math.max(n,0))
    const goal=p/100
    if(prefersReducedMotion.current){current=goal;return}
    const from=current,start=performance.now()
    function step(now:number){
      const t=Math.min(1,Math.max(0,(now-start)/320))
      current=t===1?goal:from+(goal-from)*EASE(t)
      if(t<1) raf=requestAnimationFrame(step)
    }
    raf=requestAnimationFrame(step)
  }'''),
('a reactive animation effect that cancels on target or preference changes',
'''let current=$state(.25)
  let target=$state(.25)
  function move(n:number){
    p=Math.min(100,Math.max(0,n))
    target=p/100
  }
  $effect(()=>{
    const end=target,begin=untrack(()=>current)
    if(prefersReducedMotion.current || end===begin){current=end;return}
    const start=performance.now()
    let raf=requestAnimationFrame(tick)
    function tick(now:number){
      const u=Math.max(0,Math.min(1,(now-start)/320))
      current=u===1?end:begin+(end-begin)*EASE(u)
      if(u<1) raf=requestAnimationFrame(tick)
    }
    return ()=>cancelAnimationFrame(raf)
  })''')]

def studies(rows):
    meta={'pattern_'+digest(k)[:20]:m for k,m in load(CERT)['recipes'].items() if m['kind']=='gallery'}
    return [(r,meta[r['id']]) for r in rows if r['id'] in meta]

def material(rows):
    queue=studies(rows)
    pool={g:list(itertools.islice(catalog(g=='mesh'),1+max(m['index'] for _,m in queue if m['genre']==g))) for g in ('mesh','graphic')}
    for r,m in queue:
        parts=pool[m['genre']][m['index']]
        require(digest(parts[1])==m['source'],r['id'])
        yield r,m,parts


def arrange(src,layout):
    # Keep focus order and reading order consistent with the responsive layout.
    start=src.index('  <header>')
    end=src.index('</section>',start)
    body=src[start:end]
    def element(name):
        return re.search(rf'<{name}[^>]*>.*?</{name}>',body,re.S)[0]
    header,figure,footer,caption,edition,output=map(element,['header','figure','footer','figcaption','span','output'])
    parts=[header,figure,footer]
    if layout==1:
        plate=figure.replace(caption,'').replace('<figure>','<figure>\n    '+caption)
        parts=[header,plate,footer]
    elif layout==2:
        parts=[header,footer,figure]
    elif layout==3:
        parts=[header.replace(edition,''),figure,footer.replace(output,edition+output)]
    elif layout==4:
        parts=[header.replace(edition,output),figure.replace(caption,caption.replace('<figcaption>','<figcaption>'+edition+' · ')),footer.replace(output,'')]
    elif layout==5:
        rail=header.replace(edition,'').replace('</header>',output+'</header>')
        parts=[rail,figure,footer.replace(output,edition)]
    elif layout==6:
        parts=[figure,header,footer]
    elif layout==7:
        plate=figure.replace(caption,caption.replace('<figcaption>','<figcaption>'+edition+'<br>'))
        parts=[header.replace(edition,''),plate,footer]
    return src[:start]+''.join('  '+p+'\n' for p in parts)+src[end:]


def tray(plan,control):
    """Keep a single action together even when metadata wraps independently."""
    name=plan['control']
    rules={
        'Plates':'display:grid;grid-template-columns:repeat(3,minmax(0,1fr));max-width:24rem',
        'Frame walk':'display:grid;grid-template-columns:1.2fr 1fr;max-width:21rem',
        'Flip':'display:grid;grid-template-columns:1fr 1.2fr;max-width:20rem',
        'Doubling':'display:grid;grid-auto-flow:column;grid-auto-columns:1fr;max-width:18rem',
        'Position':'display:grid;grid-template-columns:minmax(0,1fr) auto;max-width:17rem',
        'Fine tune':'display:flex;align-items:center;max-width:26rem',
        'Exposure':'display:grid;max-width:30rem',
        'Exposure pair':'display:inline-flex;justify-content:center;max-width:16rem',
        'Print run':'display:grid;grid-auto-flow:column;max-width:14rem',
        'Sequence':'display:flex;justify-content:center;max-width:15rem',
        'Compare':'display:grid;place-items:stretch;max-width:16rem'
    }
    if name=='Position':
        markup=control.replace('<form ','<form class="tray" ')
    else:
        group=' role="group" aria-label="'+name+'"' if name in ('Plates','Frame walk','Flip','Doubling','Fine tune') else ''
        markup='<div class="tray"'+group+'>'+control+'</div>'
    style='.tray{'+rules[name]+';gap:.75rem;flex:1 0 100%;min-width:0}'
    if name in ('Exposure','Fine tune'):
        style+=' .tray input{margin:0;min-width:44px;width:100%}'
    if name=='Print run':style+=' .tray select{height:max(44px,2.75rem)}'
    if name=='Exposure pair':style+=' .tray label{display:flex;align-items:center;gap:.7rem;padding-inline:.65rem}'
    if name=='Fine tune':style+=' .tray button{flex:none}'
    if name=='Position':style+=' .tray input{width:100%;min-width:0}'
    if '<button' in markup:
        style+=' .tray button{padding-inline:.35rem;min-width:44px;cursor:pointer}'
    return markup,style

def design(r,m,parts,i):
    brief,src,plan,shape,mapping,drawing,control=parts
    src=arrange(src,i[0])
    three=m['genre']=='mesh'
    layout,projection,clock=i[:3]
    label,css=LAYOUTS[layout]
    if plan['action']=='select':
        fixed=control.replace('value={p}', 'value={String(p)}')
        require(fixed!=control,'missing print selection')
        src=src.replace(control,fixed)
        control=fixed
    group,rail=tray(plan,control)
    src=src.replace(control,group)
    control=group
    css+='\n'+rail
    lamp,beam=LENSES[projection]
    desc,driver=CLOCKS[clock]
    ease=re.search(r"import \{(\w+)\} from 'svelte/easing'",src)[1]
    driver=driver.replace('EASE',ease)
    boundary=src.index('  function '+('surface' if three else 'draw'))
    src=src[:src.index('const clock')]+driver+'\n'+src[boundary:]
    if clock:
        dep=['','onDestroy','untrack'][clock]
        src=src.replace('clock.current','current').replace("import {Tween,prefersReducedMotion}",f"import {{{dep}}} from 'svelte'\n  import {{prefersReducedMotion}}")
    if three:
        src=src.replace('const scale=565/(5-depth)\n      return {x:280+scale*right,y:192-scale*up,depth}',beam)
        require(beam in src,'lens')
        brief=brief.replace('in a perspective SVG','in SVG through '+lamp)
    if layout==5:src=src.replace('<section style:',"<section style:--seek={p+'%'} style:")
    src=src.replace('</style>',"""  section,header,figure,footer,figcaption,h1{box-sizing:border-box;min-width:0}
  h1{overflow-wrap:anywhere}
  footer{row-gap:1rem}
  footer :global(:is(button,select)){line-height:1.25}
  """+css+'\n</style>')
    brief+=' Compose the screen as a '+label+'. Drive the motion using '+desc+'.'
    brief+=['',' Place the caption before the artwork.',' Keep source order consistent with the visual order.',
            ' Move the edition to the action bar.',' Put the readout in the masthead and the edition in the caption.',
            ' Keep progress with the title and the edition by the controls.',' Use the same reading order on mobile.',
            ' Stack the edition over the camera notes in the side caption.'][layout]
    extra={}
    if len(i)>3:
        import v4_projection as projection_code
        if three:
            src,extra=projection_code.mesh(src,i[3])
            brief+=' Cache the camera basis once per frame. '+[
                'Build the quads from a reusable grid of projected columns.',
                'Index a single packed array of projected vertices with a stride of 17.',
                'Advance across the mesh by retaining the two neighboring columns.',
                'Stream the faces from a generator before depth sorting.'][i[3][2]]
        else:
            src,extra=projection_code.flat(src,i[3],mapping,drawing,'current' if clock else 'clock.current')
            brief+=' Compute the 48 transforms in a reactive batch called marks.'
    faulty=src.replace('p/100','p/200')
    require(faulty!=src and src.count('p/100')==1,'missing fault')
    def full(s):return fence('svelte',s)
    if m['variant']=='component':
        task=brief+(' Repair the supplied file. It only travels halfway.\n'+full(faulty) if 'chosen' in r else ' Return the complete component.')
        good,bad=full(src),full(faulty)
    else:
        # Geometry, temporal controller, controls and layout are all supervised.
        sections=dict(geometry=shape,drawing=drawing.replace('clock.current','current') if clock else drawing,
                      control=control,motion=driver,layout=css)
        if three:sections.update(camera=mapping,lens=beam)
        else:sections['response']='const t='+mapping
        sections.update(extra)
        frame=src
        for name,s in sections.items():
            require(frame.count(s)==1,(name,plan['title']))
            frame=frame.replace(s,'⟦'+name+'⟧')
        def encode(target):
            d=dict(sections)
            if target!=src:d['motion']=driver.replace('p/100','p/200')
            recovered=frame
            for name,val in d.items():recovered=recovered.replace('⟦'+name+'⟧',val)
            require(recovered==target,'unrecoverable slide')
            return json.dumps(d,ensure_ascii=False)
        good,bad=encode(src),encode(faulty)
        code='\n'.join(l.strip() for l in frame.splitlines() if '⟦' in l or any(t in l for t in ('import {','const ink','=$state','function ','const points','let faces','viewBox','const depth=back','<section','<header>','<figure>','<figcaption>','<footer>')))
        hint=('The grid spans u in [0,2π] and v in [-1,1]. Define yaw and pitch in camera(t). Use right, up and depth in lens to return {x,y,depth}. Cache cosines and sines as cy, sy, cp and sp. Call project(i,j) on 33 by 17 points. Return sorted faces with corners, band, depth and light clamped from .5+depth/3.' if three else
              'draw takes a zero-based index i and the animated fraction p. Return [centerX,centerY,degrees,size].')
        variable='current' if clock else 'clock.current'
        task=brief+' '+hint+' Motion owns move(n) and exposes '+variable+'. Style the section, header, figure, figcaption and footer in the layout slot. Fill these excerpts as a JSON object keyed by slot.\n'+full(code)
        if 'Related implementation for comparison' in question(r):
            task=question(r).split('Current task and acceptance criteria\n')[0]+'Current task and acceptance criteria\n'+task
    new=pack(r,task,good,bad,r.get('pillar'))
    return new,(src,faulty,dict(plan,study=[plan['title'],plan['study'][1],label]))

def choices(idx,three):
    import random
    styles=list(itertools.product(range(len(LAYOUTS)),range(len(LENSES) if three else 1),range(len(CLOCKS))))
    random.Random(4021+idx).shuffle(styles)
    yield from styles

def prepare(rows):
    from v4_arch import gate_search
    queue=list(material(rows))
    look={r['id']:(idx,r,m,c) for idx,(r,m,c) in enumerate(queue)}
    def try_all(r):
        idx,r,m,c=look[r['id']]
        for style in choices(idx,m['genre']=='mesh'):
            yield list(style),design(r,m,c,style)[0]
    styles=gate_search([x[0] for x in queue],set(look),try_all)
    require(all(styles.values()),[k for k,v in styles.items() if not v])
    return styles

def generate(rows,styles):
    out={}
    items=[]
    for r,m,parts in material(rows):
        rid=r['id']
        out[rid],item=design(r,m,parts,styles[rid])
        items.append(item)
    return out,items

def exercise(items,folder):
    folder.mkdir(exist_ok=False)
    bundle(items,folder,isolate=True)
    subprocess.run(['node',WEB/'architecture.cjs',folder.resolve()],check=True)
    return load(folder/'field.json')


def spread(rows,previous):
    """Distribute cameras across treatments, and vary the reading order for repeated controls."""
    from v4_arch import gate_search
    from collections import Counter
    queue=list(material(rows))
    lookup={r['id']:(i,r,m,parts) for i,(r,m,parts) in enumerate(queue)}
    used=Counter()
    control=Counter()
    temporal=Counter()
    def alternatives(r):
        rid=r['id']
        i,r,m,parts=lookup[rid]
        mode=parts[2]['control']
        mesh=m['genre']=='mesh'
        def rank(opt):
            scene,lens,clock=opt
            return (used[(mesh,opt)],control[mode,scene],temporal[(mesh,lens,clock)],list(opt)!=previous[rid])
        options=sorted(choices(i,mesh),key=rank)
        if i==23:options.insert(0,tuple(previous[rid]))
        for opt in options:
            scene,lens,clock=opt
            used[(mesh,opt)]+=1
            control[mode,scene]+=1
            temporal[mesh,lens,clock]+=1
            yield list(opt),design(r,m,parts,opt)[0]
            used[(mesh,opt)]-=1
            control[mode,scene]-=1
            temporal[mesh,lens,clock]-=1
    book=gate_search([r for r,_,_ in queue],set(lookup),alternatives)
    require(all(book.values()),'missing compositions')
    return book
