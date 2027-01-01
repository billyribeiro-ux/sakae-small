"""Individually designed motion and mesh studies. Each has a single reproducible defect."""
from browser import *
import html
PAPER=['#fff7df','#ecf3ff','#f7eee6','#e5f2eb']
def page(track,n,key,title,action,end,brief,art,motion):
    mesh=track=='3d'
    bg=PAPER[n%4]
    dark=['#213642','#132747','#48252c','#154039'][n%4]
    variant=n%3
    font=['Georgia','system-ui','ui-monospace'][variant]
    view='canvas' if mesh else 'svg'
    body=f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
body{{margin:0;color:{dark};background:{bg};font:18px system-ui}}
main{{width:min(92vw,720px);margin:auto}}
h1{{font:clamp(2.2rem,7vw,4rem) {font};margin:.4em 0}}
{view}{{display:block;width:100%;aspect-ratio:16/9;border-radius:{[0,16,32][variant]}px}}
button{{font:inherit;background:{dark};color:white;padding:.7em 1.2em;margin:1rem .7em 0 0;border:0;border-radius:{[8,36,0][variant]}px}}
output{{display:inline-block}}
</style></head><body><main><h1>{title}</h1>
"""
    if mesh:
        body+=f'<canvas aria-label="{title} model"></canvas>\n'
        setup=three(variant,key,art)
    else:
        body+=f'<svg role="img" aria-label="{title}" viewBox="0 0 480 270">\n{art}\n</svg>\n'
        setup=f"const {key}=document.querySelector('#{key}')\n"
    body+=f'<button aria-pressed="false">{action}</button><output></output></main>\n<script type="module">\n'+setup
    if mesh: motion+='; draw()'
    if variant==0:
        ctrl=f"""const ctrl=document.querySelector('button'), note=document.querySelector('output')
const phase={{p:0}}, media=matchMedia('(prefers-reduced-motion: reduce)')
function paint(){{
  const p=phase.p
  {motion}
  note.value=p===1?'{end}':''
}}
const tween=window.gsap.to(phase,{{p:1,duration:.68,ease:'sine.inOut',paused:true,onUpdate:paint}})
let open=false
function sync(){{
  if(media.matches)tween.pause().progress(+open)
  else if(open)tween.play()
  else tween.reverse()
}}
ctrl.onclick=()=>{{
  open=!open
  ctrl.setAttribute('aria-pressed',String(open))
  sync()
}}
media.onchange=sync
paint()
"""
        bad=[('tween.reverse()','tween.play()','reverse tween'),('media.matches','false','reduced endpoint'),('p===1','p>0','early announcement')]
    elif variant==1:
        ctrl=f"""const control=document.querySelector('button')
const status=document.querySelector('output')
const clock={{t:0}}
function pose(p){{
  {motion}
  status.textContent=p>=1?'{end}':''
}}
pose(0)
const line=window.gsap.timeline({{paused:true}}).to(clock,{{t:1,ease:'power1.inOut',duration:.7,onUpdate:()=>pose(clock.t)}})
const reduce=matchMedia('(prefers-reduced-motion: reduce)')
function apply(){{
  const goal=control.getAttribute('aria-pressed')==='true'
  if(reduce.matches)line.progress(Number(goal)).pause()
  else line.reversed(!goal).resume()
}}
control.addEventListener('click',()=>{{
  control.setAttribute('aria-pressed',control.getAttribute('aria-pressed')==='false'?'true':'false')
  apply()
}})
reduce.addEventListener('change',apply)
"""
        bad=[('reversed(!goal)','reversed(false)','reverse tween'),('reduce.matches','false','reduced endpoint'),('p>=1','p>.001','early announcement')]
    else:
        ctrl=f"""const launch=document.querySelector('button'), label=document.querySelector('output')
const prefs=matchMedia('(prefers-reduced-motion: reduce)')
let forward=false
const dial={{amount:0}}
function update(){{
  const p=dial.amount
  {motion}
  label.value=p<1?'':'{end}'
}}
const animation=window.gsap.fromTo(dial,{{amount:0}},{{amount:1,paused:true,duration:.66,ease:'sine.inOut',onUpdate:update}})
function seek(){{
  if(prefs.matches) animation.pause().progress(forward?1:0)
  else forward?animation.play():animation.reverse()
}}
launch.onclick=()=>{{
  forward=!forward
  launch.setAttribute('aria-pressed',String(forward))
  seek()
}}
prefs.onchange=seek
update()
"""
        bad=[('animation.reverse()','animation.play()','reverse tween'),('prefs.matches','false','reduced endpoint'),("p<1?",'p===0?','early announcement')]
    source=body+ctrl+'</script></body></html>'
    defect=bad[(n//3)%3]
    if n in (6,11,14):
        defect=(motion,'void p','static artwork')
    if mesh and n in (4,10):
        defect=('new T.PerspectiveCamera(35,16/9,.1,60)','new T.OrthographicCamera(-5,5,3,-3,.1,60)','perspective draw')
    if mesh and n in (5,13):
        defect=('updateProjectionMatrix()','updateProjectionMatrix(); renderer.setAnimationLoop(draw)','idle draw')
    if n in (3,12):defect=('<script type="module">','<script type="module">\nimport gsap from "gsap"','module specifier')
    old,replacement,reason=defect
    need(source.count(old)==1,(key,old))
    negative=source.replace(old,replacement)
    tool='Use Three.js via a bare three import with perspective and draw on demand.' if mesh else 'Draw the illustration in a single responsive inline SVG.'
    tail=[
        f'Heading {title}. Let {action} move the subject in 680 ms. Display {end} only at the destination. Reverse on any second press, including midway.',
        f'Title the page {title} in an h1. Button {action} animates for 700 ms and reports {end} on arrival. Support repeated reversals mid-flight.',
        f'Use h1 {title}, a native {action} toggle and the live message {end} only at completion. The 660 ms transition must reverse smoothly from any point.'
    ][variant]
    prompt=f'{brief} {tail} {tool} Use preloaded window.gsap, snap under reduced motion, fit phones, no network. Return one html fence.'
    return dict(id='studio8_'+key,track=track,split='sft' if n<8 else 'dpo',prompt=prompt,
      oracle=dict(title=title,button=action,output=end,atEnd=True,exact=True),good=wrap(source),bad=wrap(negative),reason=reason)

def three(v,key,art):
    return """import * as T from 'three'
const canvas=document.querySelector('canvas')
const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true})
const scene=new T.Scene(), camera=new T.PerspectiveCamera(35,16/9,.1,60)
camera.position.set(4,3.3,10)
camera.lookAt(0,0,0)
const sun=new T.DirectionalLight(0xffebce,3)
sun.position.set(-3,7,5)
scene.add(sun,new T.HemisphereLight(0xfffcf3,0x898998,2))
const draw=()=>renderer.render(scene,camera)
new ResizeObserver(()=>{
  renderer.setPixelRatio(Math.min(devicePixelRatio,2))
  renderer.setSize(canvas.clientWidth,canvas.clientHeight,false)
  camera.aspect=canvas.clientWidth/canvas.clientHeight
  camera.updateProjectionMatrix()
  draw()
}).observe(canvas)
""" + [
"""function part(shape,color,x,y,z,parent=scene){
  const m=new T.Mesh(shape,new T.MeshStandardMaterial({color,roughness:.45}))
  m.position.set(x,y,z)
  parent.add(m)
  return m
}
const box=(w,h,d,...args)=>part(new T.BoxGeometry(w,h,d),...args)
""",
"""function add(g,c,at,root=scene){
  const obj=new T.Mesh(g,new T.MeshStandardMaterial({color:c}))
  obj.position.set(...at)
  root.add(obj)
  return obj
}
const block=(size,...args)=>add(new T.BoxGeometry(...size),...args)
""",
"""function mesh(geometry,hex,x,y,z,owner=scene){
  const piece=new T.Mesh(geometry,new T.MeshStandardMaterial({color:hex,roughness:.6}))
  piece.position.set(x,y,z)
  owner.add(piece)
  return piece
}
const disk=(r,h,...args)=>mesh(new T.CylinderGeometry(r,r,h,48),...args)
"""][v]+art+'\n'

def catalog():
    from scenes import vectors,solids
    cases=[page(t,n,*row) for t,items in [('motion',vectors),('3d',solids)] for n,row in enumerate(items)]
    need(len(cases)==len({r['id'] for r in cases})==31,'lesson count')
    return cases

def delta():
    sft=[];dpo=[]
    for r in catalog():
        msg=dict(role='user',content=r['prompt'])
        if r['split']=='sft':
            sft.append(dict(id=r['id'],mode='instruct',pillar=r['track'],topic=r['id'][8:],
                messages=[msg,dict(role='assistant',content=r['good'])]))
        else:
            prefix='<think>\n'+r['oracle']['title']+'\n</think>\n\n'
            dpo.append(dict(id=r['id'],category='visual_interaction',prompt_messages=[msg],chosen=prefix+r['good'],rejected=prefix+r['bad']))
    return sft,dpo

