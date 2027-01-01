"""A reusable, bounded scene format. No evaluation of model-supplied JavaScript."""
from browser import *
from math import isfinite
from html import escape
MOTION="""Return just one JSON object for the project's SVG motion player. No markdown. The artboard is 480 by 270, x right, y DOWN. Fixed shapes have absolute coordinates. Moving shapes are one group with LOCAL coordinates around (0,0). Its pivot travels from "start":[x,y] to "end":[x,y] while rotating by "degrees":number (clockwise positive). Every shape is an array and the final value is a #RRGGBB color. Use ONLY ["rect",left,top,width,height,color], ["ellipse",cx,cy,rx,ry,color], ["circle",cx,cy,r,color], ["triangle",x1,y1,x2,y2,x3,y3,color], ["line",x1,y1,x2,y2,width,color]. Draw back to front. Keep the whole moving subject on screen. The background is pale cream. Be specific and economical, 3 to 10 moving shapes, 1 to 8 fixed shapes. Example for an apple falling past a branch:
{"start":[188,65],"end":[188,224],"degrees":0,"fixed":[["rect",0,22,239,12,"#754239"],["ellipse",213,27,25,12,"#387657"]],"moving":[["line",0,-30,4,-10,5,"#443029"],["circle",-8,0,17,"#b5242b"],["circle",9,0,17,"#de3f32"],["ellipse",12,-24,12,5,"#209766"]]}"""
MESH="""Return just one JSON object for a Three.js product illustration player. No markdown. Perspective camera at (4,3.3,10) looks at zero. X right, Y up, Z towards the viewer. Keep world coordinates around x -4..4, y -2.6..2.6, z -2..2. Fixed shapes use absolute coordinates. Moving shapes share LOCAL coordinates around their pivot (0,0,0). The group pivot travels from "start":[x,y,z] to "end":[x,y,z] while turning by "degrees":[rx,ry,rz] in degrees. Use ONLY these arrays: ["box",x,y,z,width,height,depth,color], ["sphere",x,y,z,radius,color], ["cylinder",x,y,z,radius,height,color], ["cone",x,y,z,radius,height,color]. Optional final [rx,ry,rz] in degrees after the color rotates an individual part. Positions are centers. Cylinder and cone axes are vertical. Colors must be #RRGGBB strings. Use 1 to 9 fixed and 3 to 12 moving shapes. Example for a pawn rising from a plinth:
{"start":[0,-1,0],"end":[0,1,0],"degrees":[0,0,0],"fixed":[["box",0,-1.68,0,5,0.55,3,"#3F527A"]],"moving":[["cylinder",0,-0.3,0,0.68,0.2,"#CF431A"],["cone",0,0.1,0,0.44,0.9,"#E98042"],["sphere",0,0.55,0,0.36,"#EE6132"]]}"""
def panel2():
    out=[]
    for key,track,title,button,end,design,axis in read(HERE/'transfer8.json'):
        out.append(dict(id=key,track=track,design=design,axis=axis,oracle=dict(title=title,button=button,output=end,exact=True,atEnd=True)))
    need(len(out)==len({x['id'] for x in out})==8,'fresh set')
    return out
def instructions(t):
    return [dict(role='system',content=MESH if t['track']=='3d' else MOTION),dict(role='user',content=t['design'])]
def number(x):return type(x) in (int,float) and isfinite(x)
def vec(x,n,limit):
    need(type(x)==list and len(x)==n and all(number(v) and abs(v)<=limit for v in x),'coordinate')
def unique(kv):
    obj=dict(kv)
    need(len(obj)==len(kv),'duplicate key')
    return obj
def parse(text,track):
    need(len(text)<25000,'oversized')
    spec=json.loads(text,object_pairs_hook=unique)
    need(type(spec)==dict and set(spec)=={'start','end','degrees','fixed','moving'},'schema')
    mesh=track=='3d'
    dim=3 if mesh else 2
    for field in ('start','end'):vec(spec[field],dim,12 if mesh else 640)
    if mesh:vec(spec['degrees'],3,720)
    else:need(number(spec['degrees']) and abs(spec['degrees'])<=720,'degrees')
    sizes={'box':6,'cone':5,'cylinder':5,'sphere':4} if mesh else {'circle':3,'ellipse':4,'rect':4,'line':5,'triangle':6}
    for key in ('fixed','moving'):
        shapes=spec[key]
        need(type(shapes)==list and (1 if key=='fixed' else 3)<=len(shapes)<=24,'part count')
        for a in shapes:
            need(type(a)==list and a and type(a[0])==str and a[0] in sizes,'primitive')
            n=sizes[a[0]]
            need(len(a)==n+2 or (mesh and len(a)==n+3),'shape arity')
            vec(a[1:n+1],n,16 if mesh else 960)
            need(type(a[n+1])==str and re.fullmatch(r'#[a-fA-F0-9]{6}',a[n+1]),'color')
            if len(a)==n+3:vec(a[-1],3,720)
            i=4 if a[0]=='line' else n if a[0]=='triangle' else dim
            need(all(x>0 for x in a[i+1:n+1]),'dimension')
    return spec
def direction(obj,axis):
    if axis.startswith('r'):
        v=obj['degrees'] if len(axis)==2 else obj['degrees']['xyz'.index(axis[1])]
        return 60<=v<=120
    i='xyz'.index(axis[0])
    return (obj['end'][i]-obj['start'][i])*(1 if axis[-1]=='+' else -1)>=(38 if len(obj['start'])==2 else .55)

def compile_page(spec,track,title,button,output):
    mesh=track=='3d'
    # Revalidate even for direct API callers. Only JSON primitives from the allowlist cross into the script.
    obj=parse(json.dumps(spec,allow_nan=False),track)
    title,button=map(escape,[title,button])
    art=f'<canvas aria-label="{title}"></canvas>' if mesh else f'<svg viewBox="0 0 480 270" role="img" aria-label="{title}"></svg>'
    if mesh:
        js="""import * as T from 'three'
const canvas=document.querySelector('canvas'), renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true})
const scene=new T.Scene(), group=new T.Group(), eye=new T.PerspectiveCamera(35,16/9,.1,80)
eye.position.set(4,3.3,10)
eye.lookAt(0,0,0)
const key=new T.DirectionalLight(0xffecd1,3)
key.position.set(-3,6,5)
scene.add(group,key,new T.HemisphereLight(0xfffffa,0x8397ae,2))
const rad=n=>n*Math.PI/180
function fill(parent,shapes){
  for(const [type,x,y,z,...d] of shapes){
    const rot=Array.isArray(d.at(-1))?d.pop():[0,0,0], color=d.pop()
    const g=type==='box'?new T.BoxGeometry(...d):type==='sphere'?new T.SphereGeometry(d[0],40,26):
      type==='cone'?new T.ConeGeometry(...d,48):new T.CylinderGeometry(d[0],d[0],d[1],48)
    const part=new T.Mesh(g,new T.MeshStandardMaterial({color,roughness:.46}))
    part.position.set(x,y,z)
    part.rotation.set(...rot.map(rad))
    parent.add(part)
  }
}
fill(scene,study.fixed)
fill(group,study.moving)
const draw=()=>renderer.render(scene,eye)
new ResizeObserver(()=>{
  renderer.setPixelRatio(Math.min(devicePixelRatio,2))
  renderer.setSize(canvas.clientWidth,canvas.clientHeight,false)
  eye.aspect=canvas.clientWidth/canvas.clientHeight
  eye.updateProjectionMatrix()
  draw()
}).observe(canvas)
function pose(p){
  group.position.set(...study.start.map((x,i)=>x+p*(study.end[i]-x)))
  group.rotation.set(...study.degrees.map(d=>p*rad(d)))
  draw()
}
"""
    else:
        js="""const svg=document.querySelector('svg')
const create=name=>document.createElementNS(svg.namespaceURI,name)
const group=create('g')
function fill(parent,shapes){
  const keys={rect:'x y width height',ellipse:'cx cy rx ry',circle:'cx cy r',line:'x1 y1 x2 y2 stroke-width'}
  for(const [type,...d] of shapes){
    const part=create(type==='triangle'?'polygon':type)
    const color=d.pop()
    part.setAttribute(type==='line'?'stroke':'fill',color)
    if(type==='triangle')part.setAttribute('points',d.join(' '))
    else keys[type].split(' ').forEach((k,i)=>part.setAttribute(k,d[i]))
    parent.append(part)
  }
}
fill(svg,study.fixed)
fill(group,study.moving)
svg.append(group)
function pose(p){
  const pos=study.start.map((x,i)=>x+p*(study.end[i]-x))
  group.setAttribute('transform','translate('+pos.join(' ')+') rotate('+study.degrees*p+')')
}
"""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
body{{margin:0;background:#f4f1e9;color:#18302e;font:18px system-ui}}
main{{width:min(91vw,750px);margin:auto}}
h1{{font:clamp(2rem,6vw,4.1rem) Georgia;margin:.55em 0}}
canvas,svg{{display:block;width:100%;aspect-ratio:16/9;background:#fff6df;border-radius:8px}}
button{{border:0;color:white;background:#17473d;padding:.8em 1.5em;margin:1em 1em 0 0;border-radius:50px;font:inherit}}
output{{display:inline-block}}
</style></head><body><main><h1>{title}</h1>{art}
<button aria-pressed="false">{button}</button><output></output></main>
<script type="module">
const study={json.dumps(obj)}, message={json.dumps(output).replace('<',chr(92)+'u003c')}
{js}
const ctrl=document.querySelector('button'), note=document.querySelector('output')
const clock={{t:0}}, media=matchMedia('(prefers-reduced-motion: reduce)')
function render(){{pose(clock.t);note.value=clock.t===1?message:''}}
render()
const tween=window.gsap.to(clock,{{t:1,duration:.68,ease:'sine.inOut',paused:true,onUpdate:render}})
let on=false
function align(){{
  if(media.matches)tween.pause().progress(+on)
  else if(on)tween.play()
  else tween.reverse()
}}
ctrl.onclick=()=>{{on=!on;ctrl.setAttribute('aria-pressed',String(on));align()}}
media.onchange=align
</script></body></html>"""

