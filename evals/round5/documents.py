"""Corrected offline HTML files for the old regression set. No connection to the corpus builder."""
from pathlib import Path
from string import Template

FOLDER=Path(__file__).parent/'repairs'
def save(k,html):
    (FOLDER/(k+'.html')).write_text(html.strip()+'\n')


def render(k,title,button,output,section,copy,theme,body,script,style=''):
    page=Template('''<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>$title</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.55 system-ui}
:root{$theme}
main{max-width:1450px;margin:auto;padding:clamp(16px,4vw,70px)}
header,footer{display:flex;align-items:center;justify-content:space-between;gap:10px}
header,small,output,figcaption{font:600 12px/1.5 ui-monospace,monospace;letter-spacing:.07em}
header{padding-bottom:16px;border-bottom:1px solid currentColor}
section{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);align-items:center;gap:4vw;padding:3vw 0}
h1{font-size:clamp(2.25rem,6.9vw,7rem);line-height:1.03;letter-spacing:-.045em;font-weight:500;margin:.23em 0;text-wrap:balance}
p{max-width:33ch;margin:1.4em 0}
figure{margin:0;min-width:0;position:relative}
canvas,svg{width:100%;display:block}
canvas{height:min(50vw,620px)}
figcaption{padding:.65em 0;display:flex;justify-content:space-between}
button{padding:.9rem 1.4rem;background:var(--ink);color:var(--paper);border:0;font:600 1rem system-ui;cursor:pointer;min-height:46px}
button:focus-visible{outline:3px solid currentColor;outline-offset:5px;outline-color:var(--ink)}
output{display:block;min-height:1.5em;margin-top:1em}
@media(max-width:760px){section{grid-template-columns:1fr;gap:16px}figure{grid-row:1}canvas{height:min(88vw,40svh)}svg{max-height:40svh}p{margin:.65em 0 1em}figcaption{font-size:10px}}
$style
</style>
</head><body>
<main>
<header><strong>$section</strong><span>$title</span></header>
<section>
<article>
<h1>$title</h1>
<p>$copy</p>
<button type="button" aria-pressed="false">$button</button>
<output></output>
</article>
$body
</section></main>
<script type="module">
const action=document.querySelector('button')
const message=document.querySelector('output')
const reduce=matchMedia('(prefers-reduced-motion: reduce)')
let on=false
function toggle(){
  on=!on
  action.setAttribute('aria-pressed',String(on))
  message.textContent=on?'$output':''
  return on?1:0
}
$script
</script></body></html>''')
    save(k,page.substitute(**locals()))


GEOMETRY='''
import * as T from 'three'
const canvas=document.querySelector('canvas')
const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true})
renderer.toneMapping=T.ACESFilmicToneMapping
renderer.toneMappingExposure=1.14
const world=new T.Scene()
const camera=new T.PerspectiveCamera(37,1,.1,85)
const sun=new T.DirectionalLight(0xffebd8,3.1)
sun.position.set(-3,6,4)
const edge=new T.DirectionalLight(0xd3e5ff,2.4)
edge.position.set(3,2,-4)
world.add(sun,edge,new T.HemisphereLight(0xfff2de,0x7186aa,1.5))
function solid(group,geo,color,x,y,z,metalness=.15){
  const m=new T.Mesh(geo,new T.MeshStandardMaterial({color,metalness,roughness:.43}))
  m.position.set(x,y,z)
  group.add(m)
  return m
}
function box(group,w,h,d,color,x,y,z,metalness){
  return solid(group,new T.BoxGeometry(w,h,d),color,x,y,z,metalness)
}
'''
PLAY='''
let p=0,frame
function paint(u){
  p=u
  const t=u*u*(3-2*u)
  pose(t)
  renderer.render(world,camera)
}
function resize(){
  const w=canvas.clientWidth,h=canvas.clientHeight
  if(!w||!h)return
  renderer.setPixelRatio(Math.min(devicePixelRatio||1,2))
  renderer.setSize(w,h,false)
  camera.aspect=w/h
  camera.position.copy(view).multiplyScalar(1/Math.min(camera.aspect,1))
  camera.lookAt(0,0,0)
  camera.updateProjectionMatrix()
  paint(p)
}
const observer=new ResizeObserver(resize)
observer.observe(canvas)
function stop(){
  if(frame!==undefined) cancelAnimationFrame(frame)
  frame=undefined
}
function seek(goal){
  stop()
  if(reduce.matches||p===goal){paint(goal);return}
  const initial=p, start=performance.now(), direction=Math.sign(goal-p)
  function advance(now){
    const u=initial+direction*Math.max(0,now-start)/600
    const finished=direction>0?u>=goal:u<=goal
    paint(finished?goal:u)
    frame=finished?undefined:requestAnimationFrame(advance)
  }
  frame=requestAnimationFrame(advance)
}
function settle(){stop();paint(Number(on))}
action.addEventListener('click',()=>seek(toggle()))
reduce.addEventListener('change',settle)
resize()
window.addEventListener('pagehide',event=>{
  if(event.persisted)return
  stop()
  observer.disconnect()
  reduce.removeEventListener('change',settle)
  world.traverse(node=>{node.geometry?.dispose();node.material?.dispose()})
  renderer.dispose()
})
'''
def scene(k,title,button,output,series,copy,palette,caption,drawing,style=''):
    render(k,title,button,output,series,copy,palette,
        f'<figure><canvas aria-label="{caption}" role="img"></canvas><figcaption>{caption}</figcaption></figure>',
        GEOMETRY+drawing+PLAY,style)


def meshes():
    scene('shutters','Lightwell','Open slats','Slats open','MATERIALS / 06',
          'Six pivoting ash panels screen a wall of pale plaster. Open them to trace the rhythm of the reveals.',
          '--paper:#f5eee0;--ink:#352817','Oiled ash and plaster',"""
const view=new T.Vector3(2.25,1.7,9)
box(world,5.18,3.9,.26,0xf5d392,0,0,-.71)
box(world,5.54,.18,1.76,0x80543c,0,-1.94,0)
box(world,5.54,.18,1.76,0x80543c,0,1.94,0)
for(const x of [-2.67,2.67])box(world,.16,3.81,1.76,0x643823,x,0,0)
const slats=Array.from({length:6},(_,i)=>{
  const axis=new T.Group()
  world.add(axis)
  axis.position.x=(i-2.5)*.85
  box(axis,.81,3.61,.13,[0xba6336,0xb25729,0xc37237][i%3],0,0,0)
  for(const y of [-1.61,1.61])box(axis,.67,.038,.15,0x63391d,0,y,0)
  for(let j=0;j<5;j++)box(axis,.014,3.14,.014,0x7c3f20,j*.13-.26,0,.065)
  return axis
})
function pose(t){for(const slat of slats)slat.rotation.y=t*1.48}
""","h1{font-family:Georgia,serif}button{border-radius:30px}figure{background:linear-gradient(115deg,#edd9b6,#c7ad85)}figcaption{padding-left:1em}")
    scene('saturn','Observatory No. 9','Separate','Rings apart','CELESTIAL CERAMICS',
          'A fired-clay planet floats inside three enamel bands. Separate the rings along the tilted polar axis.',
          '--paper:#111426;--ink:#f6debb','Orbit study in porcelain',"""
const view=new T.Vector3(0,2.5,8.4)
const system=new T.Group()
system.rotation.z=.43
world.add(system)
solid(system,new T.SphereGeometry(1.1,72,48),0xe78967,0,0,0)
for(let i=-4;i<5;i++){
  const y=i*.17
  const rim=solid(system,new T.TorusGeometry(Math.sqrt(1.21-y*y),.018,8,96),0xffbb90,0,y,0)
  rim.rotation.x=Math.PI/2
}
const orbits=[0xeabb4e,0x498de3,0x98cfc9].map((color,i)=>{
  const m=solid(system,new T.TorusGeometry(1.55+i*.32,.084,20,128),color,0,0,0,.53)
  m.rotation.x=Math.PI/2
  return m
})
const stars=new T.BufferGeometry()
stars.setAttribute('position',new T.Float32BufferAttribute(Array.from({length:176},(_,i)=>
    [Math.sin(i*12.39)*4,Math.cos(i*41.1)*3,-1.8-(i%12)*.24]).flat(),3))
world.add(new T.Points(stars,new T.PointsMaterial({color:0xe2d4f0,size:.025})))
function pose(t){orbits.forEach((ring,i)=>ring.position.y=(i-1)*1.47*t)}
""","h1{font-family:Georgia,serif;font-style:italic}button{border-radius:40px}figure{background:radial-gradient(#33234f,transparent 70%)}")
    scene('toolbox','Casework','Draw','Drawer out','WORKSHOP / 03',
          'A cobalt enamel chest on a maple bench. Pull the top drawer forward to inspect the fittings.',
          '--paper:#edf1f4;--ink:#102654','Model 03 • powder-coated steel',"""
const view=new T.Vector3(4.8,3.85,8.2)
box(world,5.2,.3,3.8,0x985e38,0,-1.52,.24)
for(let i=0;i<9;i++)box(world,5.16,.045,.402,0xcd9363,0,-1.36,i*.42-1.44)
box(world,3.65,2.52,1.89,0x0b2984,0,-.06,0)
box(world,3.73,.16,1.98,0x1458c5,0,1.23,0)
box(world,3.34,2.26,.06,0x071737,0,-.09,.972)
const drawers=[- .84,-.09,.66].map((y,i)=>{
  const part=new T.Group()
  part.position.y=y
  world.add(part)
  box(part,3.27,.67,.13,0x1552c4,0,0,1.07,.34)
  box(part,1.33,.078,.24,0xe4eeff,0,.09,1.15,.68)
  box(part,3.06,.12,1.48,0x15366b,0,-.24,.3)
  for(const x of [-1.55,1.55])box(part,.12,.58,1.48,0x35539b,x,0,.3)
  return part
})
function pose(t){drawers[2].position.z=t*1.35}
""","h1{font-weight:800}figure{background:#dbe4ee}figcaption{padding-left:1em}")


if __name__=='__main__':meshes()


MOTION="""
const track={position:0}
draw(0)
const timeline=gsap.to(track,{position:1,duration:.65,ease:'power2.inOut',paused:true,onUpdate(){draw(track.position)}})
function finish(){timeline.pause();timeline.progress(Number(on));draw(Number(on))}
reduce.addEventListener('change',finish)
action.addEventListener('click',()=>{
  toggle()
  if(reduce.matches)finish()
  else if(on)timeline.play()
  else timeline.reverse()
})
addEventListener('pagehide',event=>{
  if(!event.persisted){timeline.kill();reduce.removeEventListener('change',finish)}
})
"""

def motions():
    render('pennant','Signal Post','Hoist','At masthead','RACE DAY / 01',
        'Raise the vermilion pennant to signal the start of the regatta. Press again to lower it.',
        '--paper:#f6f1df;--ink:#152d4c',
        """<figure><svg viewBox="0 0 600 500" role="img" aria-label="A red swallowtail pennant on a brass mast">
        <rect width="600" height="500" fill="#95c6c5"/>
        <circle cx="441" cy="117" r="64" fill="#fef1b4"/>
        <path fill="#25617c" d="M0 370Q63 337 162 377T320 364T600 351V500H0Z"/>
        <path fill="#193452" d="M0 398Q78 436 182 400T381 399T600 408V500H0Z"/>
        <path fill="#e9c683" d="M76 472H338V500H76Z"/>
        <path stroke="#182d40" stroke-width="11" d="M189 43V481"/>
        <path stroke="#d19b33" stroke-width="4" d="M186 43V481"/>
        <circle cx="189" cy="40" r="14" fill="#985116"/>
        <g id="flag"><path fill="#cb3927" d="M196 48H475L390 105 475 162H196Z"/>
        <path fill="#fff6d9" d="M228 48H274V162H228Z"/>
        <circle cx="328" cy="105" r="22" fill="#fff6d9"/></g></svg>
        <figcaption>Coastal signals • No. 01</figcaption></figure>""",
        """const pennant=document.querySelector('#flag')
function draw(t){pennant.setAttribute('transform','translate(0 '+(248*(1-t))+')')}
"""+MOTION,"h1{font-weight:800;letter-spacing:-.03em}button{border-radius:3px}")
    render('ferryboat','Harbor Line','Depart','At north dock','ISLAND TRANSIT',
        'Cross from South Pier to North Dock. A second activation reverses the crossing from the current position.',
        '--paper:#0a2d39;--ink:#d3f6ee',
        """<figure><svg viewBox="0 0 520 500" role="img" aria-label="Plan view of a passenger ferry crossing a channel">
        <defs><pattern id="waves" width="60" height="33" patternUnits="userSpaceOnUse"><path d="M0 15Q15 9 30 15T60 15" fill="none" stroke="#5ba7af" opacity=".5"/></pattern></defs>
        <rect width="520" height="500" fill="#15617a"/><rect width="520" height="500" fill="url(#waves)"/>
        <path fill="#acd6a7" d="M0 0H520L454 68 322 41 156 58 0 120ZM0 500V432L163 385 228 467 520 401V500Z"/>
        <path stroke="#e8be7d" stroke-width="19" fill="none" d="M211 12V54H306M211 478V441H306"/>
        <path stroke="#99d9ea" stroke-dasharray="5 10" d="M260 65V428"/>
        <g id="ship" transform="translate(0 290)"><path d="M260 67Q309 91 292 145H228Q211 91 260 67Z" fill="#f9f6ee"/>
        <rect x="239" y="97" width="42" height="37" rx="9" fill="#e65b37"/>
        <path d="M243 106H277" stroke="#212c3e" stroke-width="8"/></g></svg>
        <figcaption>South Pier → North Dock</figcaption></figure>""",
        """const ship=document.querySelector('#ship')
function draw(t){ship.setAttribute('transform','translate(0 '+(290*(1-t))+')')}
"""+MOTION,"h1{font-family:Georgia,serif}button{border-radius:3em}")
    render('survey','River Miles','Milestones','Markers on','WATERWAYS / 04',
        'Scroll to trace the channel from its headwaters to the sea. Reveal three survey markers along the course.',
        '--paper:#f6eed9;--ink:#233f36',
        """<figure><svg viewBox="0 0 600 490" role="img" aria-label="Survey map of a winding channel through hills">
        <defs><pattern id="contour" width="160" height="120" patternUnits="userSpaceOnUse" patternTransform="rotate(-18)">
        <g stroke="#659172" fill="none" opacity=".45"><ellipse cx="80" cy="60" rx="70" ry="50"/><ellipse cx="80" cy="60" rx="56" ry="36"/>
        <ellipse cx="80" cy="60" rx="42" ry="22"/><ellipse cx="80" cy="60" rx="26" ry="10"/></g></pattern></defs>
        <rect width="600" height="490" fill="#d8dab7"/><rect width="600" height="490" fill="url(#contour)"/>
        <path d="M68 -4C65 253 550 -30 494 162S30 187 109 342S500 259 550 500" fill="none" stroke="#fdf3d9" stroke-width="32"/>
        <path id="river" d="M68 -4C65 253 550 -30 494 162S30 187 109 342S500 259 550 500" fill="none" stroke="#175482" stroke-width="19" pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"/>
        <g id="points" visibility="hidden" stroke="#fff6d8" stroke-width="5" fill="#ad3221"></g>
        </svg><figcaption>Headwaters &nbsp; / &nbsp; Coast</figcaption></figure>""",
        """const river=document.querySelector('#river'), points=document.querySelector('#points')
for(const frac of [.19,.54,.88]){
  const pos=river.getPointAtLength(frac*river.getTotalLength())
  const mark=document.createElementNS('http://www.w3.org/2000/svg','circle')
  for(const [k,v] of Object.entries({cx:pos.x,cy:pos.y,r:13}))mark.setAttribute(k,String(v))
  points.append(mark)
}
action.onclick=()=>points.setAttribute('visibility',toggle()?'visible':'hidden')
function readPosition(){
 const span=document.documentElement.scrollHeight-innerHeight
 const t=Math.min(1,Math.max(0,scrollY/Math.max(1,span)))
 const p=reduce.matches ? Math.round(t*2)/2 : t
 river.setAttribute('stroke-dashoffset',String(1-p))
}
addEventListener('scroll',readPosition,{passive:true})
addEventListener('resize',readPosition)
reduce.addEventListener('change',readPosition)
readPosition()""",
        """body{min-height:360vh}main{position:sticky;top:0}h1{font-family:Georgia,serif}section{padding-block:2vh}svg{max-height:64svh}
        @media(max-width:760px){svg{max-height:38svh}}@media(max-height:620px){p,header,figcaption{display:none}svg{max-height:36svh}}""")


if __name__=='__main__':motions()

