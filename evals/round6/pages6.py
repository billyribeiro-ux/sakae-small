"""Reference repairs for published failures. These are never sent to inference or used for training."""
from base6 import *
from string import Template

DEST=HERE/'repairs'
SPECS=read(PREV/'private.json')
FRAME=Template('''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>$title</title>
<style>
*{box-sizing:border-box}
body{background:var(--base);color:var(--ink);font:16px/1.55 system-ui;margin:0}
main{max-width:1220px;margin:auto;padding:clamp(16px,4vw,56px)}
header,footer{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
header,output{font:700 .8rem/1.35 ui-monospace,monospace;letter-spacing:.06em}
header{text-transform:uppercase;border-bottom:1px solid;padding-bottom:1em}
h1{font:var(--weight,600) clamp(2.6rem,7.2vw,6.7rem)/1 var(--font,system-ui);letter-spacing:-.058em;margin:.26em 0}
section{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,5fr);gap:4vw;align-items:center;padding:22px 0}
p{max-width:35ch;margin:1.1rem 0 1.7rem}
button{background:var(--ink);color:var(--base);font:700 1rem system-ui;cursor:pointer;border:0;border-radius:var(--radius,0);padding:14px 22px}
button:focus-visible{outline:3px solid var(--ink);outline-offset:5px}
svg,canvas{display:block;width:100%}
canvas{height:clamp(290px,49vw,570px)}
figure{margin:0}
dialog{border:1px solid var(--ink);background:var(--base);color:var(--ink);padding:clamp(21px,4vw,42px);width:min(90vw,29rem)}
dialog::backdrop{background:#111b22ba}
h2{font:500 2.3rem/1.1 var(--font,system-ui);margin:10px 0}
@media(prefers-reduced-motion:no-preference){dialog[open]{animation:arrive .18s ease-out}@keyframes arrive{from{opacity:0;transform:translateY(10px)}}}
@media(max-width:740px){
 section{grid-template-columns:minmax(0,1fr);gap:14px;padding-top:18px}
 figure{grid-row:1}
 canvas{height:min(85vw,43svh)}
 svg{max-height:42svh}
 p{margin:.55em 0 1em}
 footer{gap:9px}
}
:root{$theme}
$css
</style></head>
<body>
<main>
<header><strong>$brand</strong><span>$code</span></header>
<section>
<article><h1>$title</h1><p>$copy</p>
<footer><button type="button" $attrs>$button</button><output></output></footer></article>
<figure>$art</figure>
</section>
</main>
$extra
<script type="module">
const control=document.querySelector('main button');
const status=document.querySelector('output');
$script
</script>
</body></html>
''')


def publish(k,brand,code,copy,theme,art,script,css='',extra=''):
    o=SPECS[k]
    page=FRAME.substitute(title=o['title'],button=o['button'],brand=brand,code=code,copy=copy,art=art,theme=theme,
        script=script.replace('END_STATE',o['output']),css=css,extra=extra,attrs='aria-haspopup="dialog"' if extra else 'aria-pressed="false"')
    (DEST/(k+'.html')).write_text(page)


MESH='''import * as T from 'three';
const canvas=document.querySelector('canvas');
const renderer=new T.WebGLRenderer({canvas,antialias:true,alpha:true});
const scene=new T.Scene(),camera=new T.PerspectiveCamera(35,1,.1,70);
const key=new T.DirectionalLight(0xffedd4,2.45);
key.position.set(-4,6,5);
const rim=new T.DirectionalLight(0xc9f0fd,1.75);
rim.position.set(4,4,-5);
scene.add(key,rim,new T.HemisphereLight(0xffffff,0x8386ad,1.65));
function part(shape,color,x,y,z,roughness=.57,metalness=.08){
 const surface=new T.MeshStandardMaterial({color,roughness,metalness});
 const m=new T.Mesh(shape,surface);
 m.position.set(x,y,z);
 scene.add(m);
 return m;
}
function box(w,h,d,...args){return part(new T.BoxGeometry(w,h,d),...args)}
function tube(r,h,...args){return part(new T.CylinderGeometry(r,r,h,48),...args)}
'''
RESIZE='''
const resize=new ResizeObserver(()=>{
 const w=canvas.clientWidth,h=canvas.clientHeight;
 if(!w||!h)return;
 camera.aspect=w/h;
 camera.zoom=Math.min(1,camera.aspect);
 camera.updateProjectionMatrix();
 renderer.setPixelRatio(Math.min(devicePixelRatio,2));
 renderer.setSize(w,h,false);
 draw(state.f);
});
resize.observe(canvas);
addEventListener('pagehide',ev=>{
 if(ev.persisted)return;
 resize.disconnect();
 motion.kill();
 scene.traverse(obj=>{if(obj.isMesh){obj.material.dispose();obj.geometry.dispose()}});
 renderer.dispose();
});'''
TWEEN='''
const reduce=matchMedia('(prefers-reduced-motion: reduce)');
const state={f:0};
let expanded=false;
const motion=window.gsap.to(state,{f:1,duration:DURATION,ease:"power1.inOut",paused:true,onUpdate:()=>draw(state.f)});
draw(0);
function setPosition(){
 if(reduce.matches){motion.pause().progress(+expanded);draw(+expanded)}
 else if(expanded)motion.play();
 else motion.reverse();
}
reduce.addEventListener('change',setPosition);
control.addEventListener('click',()=>{
 expanded=!expanded;
 control.setAttribute('aria-pressed',String(expanded));
 status.value=expanded?'END_STATE':'At rest';
 setPosition();
});'''


def mesh(k,brand,code,copy,theme,css,model):
    publish(k,brand,code,copy,theme,'<canvas aria-label="'+copy+'"></canvas>',MESH+model+TWEEN.replace('DURATION','.6')+RESIZE,css)


if __name__=='__main__':
    mesh('beacon','Signal systems','VHF · 04','Extend the red telescoping mast and its brass cap. A second press retracts both sections.',
     '--base:#f5edda;--ink:#2f2722;',
     'canvas{background:repeating-linear-gradient(0deg,#a8c0bf 0 1px,transparent 1px 10%),#c5deda}', '''
camera.position.set(4,2,7.8);
camera.lookAt(0,.25,0);
const dark=0x2b3136,red=0xb61a0c,brass=0xf3b646;
tube(1.47,.28,dark,0,-1.76,0);
tube(1.26,.06,0x69747b,0,-1.59,0);
tube(.74,.36,dark,0,-1.42,0);
for(let i=0;i<12;i++){
 const theta=i*Math.PI/6;
 tube(.064,.072,brass,Math.cos(theta)*1.05,-1.525,Math.sin(theta)*1.05,.31,.65);
}
tube(.40,1.4,red,0,-.68,0);
tube(.445,.135,dark,0,-.01,0);
for(let i=0;i<3;i++)tube(.409,.065,0xf1ddaa,0,-.95+.18*i,0);
const mid=tube(.295,1.27,0xe33315,0,-.28,0);
const band=tube(.33,.11,brass,0,.36,0,.26,.52);
const top=tube(.202,1.16,red,0,.06,0);
const cap=tube(.255,.18,brass,0,.68,0,.3,.4);
const tip=part(new T.SphereGeometry(.22,28,20),brass,0,.78,0,.26,.4);
function draw(p){
 mid.position.y=-.28+p*.77;
 band.position.y=.36+p*.77;
 top.position.y=.06+p*1.49;
 cap.position.y=.68+p*1.49;
 tip.position.y=.78+p*1.49;
 renderer.render(scene,camera);
}''')

if __name__=='__main__':
    mesh('rail','Switch house','Yard 07','Slide the yellow transfer bridge between the two parallel freight tracks.',
     '--base:#152529;--ink:#ffdb86;--radius:40px;',
     'canvas{background:radial-gradient(#466068,#22383e);border-radius:50%}', '''
camera.position.set(1.8,8,3.2);
camera.lookAt(0,0,0);
box(3.9,.17,4.3,0x34484c,0,-.22,0);
for(const x of [-.98,.98]){
 for(const direction of [-1,1]){
  for(let j=0;j<6;j++)box(1.18,.085,.136,0x77543d,x,-.09,direction*(.78+.24*j));
  for(const side of [-.32,.32])box(.086,.13,1.46,0xbcceca,x+side,.02,direction*1.39,.34,.46);
 }
}
for(const z of [-.42,.42])box(3.7,.08,.12,0x0d171e,0,-.075,z);
const bridge=new T.Group();
scene.add(bridge);
bridge.add(box(1.3,.19,1.28,0xffb52a,0,.01,0));
for(const x of [-.32,.32])bridge.add(box(.085,.06,1.28,0x272324,x,.132,0));
for(const x of [-.58,.58]){
 for(const z of [-.55,0,.55])bridge.add(box(.05,.3,.05,0xff9e21,x,.24,z));
 bridge.add(box(.06,.075,1.22,0xffc13d,x,.41,0));
}
function draw(p){
 bridge.position.x=.98*(2*p-1);
 renderer.render(scene,camera);
}''')

if __name__=='__main__':
    mesh('vault','Atelier vert','Objet 11','Open the two polished green stone halves to uncover a golden sphere.',
     '--base:#e8e4d3;--ink:#133f32;--font:Georgia,serif;--weight:400;--radius:28px;',
     'canvas{background:radial-gradient(ellipse at 50% 68%,#a3a997,transparent 54%),#d7d9c6}', '''
camera.position.set(2.32,2.1,8.9);
camera.lookAt(0,0,0);
const halves=[];
for(const sign of [-1,1]){
 const surface=new T.SphereGeometry(1.52,64,44,sign===1?Math.PI/2:-Math.PI/2,Math.PI);
 const stone=part(surface,0x107456,0,0,0,.2,.18);
 stone.material.side=T.DoubleSide;
 const lip=part(new T.RingGeometry(1.39,1.52,64),0x92a568,0,0,0,.4,.28);
 lip.material.side=T.DoubleSide;
 lip.rotation.y=Math.PI/2;
 stone.add(lip);
 halves.push(stone);
}
part(new T.SphereGeometry(.83,64,40),0xffc411,0,0,0,.23,.17);
tube(2.68,.14,0x9eac8e,0,-1.61,0);
function draw(p){
 halves[0].position.x=-1.07*p;
 halves[1].position.x=1.07*p;
 renderer.render(scene,camera);
}''')

if __name__=='__main__':
    publish('gauge','Hydraulics laboratory','A · 02','Run the pressure test and watch the needle travel from the idle stop to the high-pressure band.',
        '--base:#193233;--ink:#ffefbb;--radius:4px;',
        '''<svg role="img" aria-label="Brass pressure dial" viewBox="0 0 440 380">
        <defs><linearGradient id="rim" x2="1" y2="1"><stop stop-color="#b47631"/><stop offset=".5" stop-color="#ffe5a1"/><stop offset="1" stop-color="#93571b"/></linearGradient></defs>
        <circle cx="220" cy="190" r="184" fill="url(#rim)"/><circle cx="220" cy="190" r="168" fill="#fff1c9" stroke="#432c1c" stroke-width="8"/>
        <path d="M310 100 A127 127 0 0 1 342 225" stroke="#ca411b" stroke-width="18" fill="none"/>
        <g id="marks" stroke="#2c3631"/>
        <g fill="#263935" text-anchor="middle" font-family="monospace" font-weight="700" font-size="18"><text x="132" y="237">0</text><text x="220" y="101">5</text><text x="310" y="237">10</text><text x="220" y="290">BAR</text></g>
        <path id="dial" d="M220 46L230 220L210 220Z" fill="#ae3218"/>
        <circle cx="220" cy="190" r="18" fill="url(#rim)" stroke="#5c361b" stroke-width="4"/>
        </svg>''','''
const marks=document.querySelector('#marks');
for(let i=0;i<=50;i++){
 const tick=document.createElementNS(marks.namespaceURI,'path');
 tick.setAttribute('d','M220 45v'+(i%5?11:27));
 tick.setAttribute('transform','rotate('+(-120+4.8*i)+' 220 190)');
 tick.setAttribute('stroke-width',i%5?'2':'4');
 marks.append(tick);
}
const hand=document.querySelector('#dial');
function draw(p){hand.setAttribute('transform','rotate('+(-120+240*p)+' 220 190)')}
'''+TWEEN.replace('DURATION','.65'))

if __name__=='__main__':
    publish('turbine','Renewables','North · 09','Inspect the blade angle in the coastal breeze. Tap again to return the rotor to its original heading.',
        '--base:#ccebee;--ink:#133e55;--radius:36px;--font:Georgia,serif;--weight:400;',
        '''<svg role="img" aria-label="Three turbine blades on a coastal bluff" viewBox="0 0 440 410">
        <rect width="440" height="410" fill="#97cdd4"/><circle cx="335" cy="110" r="68" fill="#ffce78"/>
        <path fill="#528999" d="M0 300H440V410H0Z"/><path fill="#28526a" d="M0 326Q165 327 245 374L440 346V410H0Z"/>
        <path d="M0 395Q280 280 440 378V410H0Z" fill="#305f53"/>
        <path d="M204 176H218L232 365H192Z" fill="#fff3d5"/><path d="M210 176H218L232 365H213Z" fill="#c3b999"/>
        <g id="rotor"><path id="blade" fill="#fff5dc" stroke="#304d55" stroke-width="2" d="M206 176L186 101L211 14Q224 85 217 176Z"/>
        <use href="#blade" transform="rotate(120 211 176)"/><use href="#blade" transform="rotate(240 211 176)"/>
        <path fill="#c73d1e" d="M204 42L211 17L215 42Z"/><circle cx="211" cy="176" r="16" fill="#df5b20" stroke="#274756" stroke-width="3"/></g></svg>''',
        '''const rotor=document.querySelector('#rotor');
function draw(p){rotor.setAttribute('transform','rotate('+100*p+' 211 176)')}
'''+TWEEN.replace('DURATION','.65'))

if __name__=='__main__':
    publish('terrain','Polar Survey','Transect 06','Scroll to trace the lower shelf beneath the waterline. Add depth labels to the transect.',
        '--base:#172d4b;--ink:#f2f4ec;--font:Georgia,serif;--weight:400;',
        '''<svg role="img" viewBox="0 0 480 400" aria-label="Cutaway of the shelf above and below the sea">
        <defs><linearGradient id="sea" x2="0" y2="1"><stop stop-color="#147495"/><stop offset="1" stop-color="#061c37"/></linearGradient>
        <clipPath id="scan"><rect width="480" height="130"/></clipPath></defs>
        <rect width="480" height="400" fill="#d0ebec"/><circle cx="370" cy="68" r="32" fill="#f6b355"/>
        <path fill="#f9faf3" d="M0 111L72 67L164 80L258 30L353 103L469 130H0Z"/>
        <path fill="#99cfff" d="M160 110L258 30L235 102L312 130H50Z"/>
        <path fill="url(#sea)" d="M0 130H480V400H0Z"/>
        <g clip-path="url(#scan)">
        <path fill="#75d7e1" d="M0 130H469L376 192L345 242L286 255L253 330L199 364L128 287L65 261Z"/>
        <path fill="#3197b7" d="M0 130L115 212L199 364L128 287L65 261Z M199 364L236 252L366 194L345 242L286 255L253 330Z"/>
        <path fill="#c1e8e5" d="M0 130H469L234 155L124 161Z"/>
        </g>
        <g id="notes" visibility="hidden" font-family="monospace" font-size="19" fill="white">
        <path stroke="#fff" d="M355 138H460M355 230H460M355 332H460"/>
        <text x="382" y="164">0 m</text><text x="382" y="256">50 m</text><text x="382" y="358">100 m</text></g>
        </svg>''',
        '''const reveal=document.querySelector('#scan rect');
const notes=document.querySelector('#notes');
let scheduled=false;
function paint(){
 scheduled=false;
 const distance=document.documentElement.scrollHeight-innerHeight;
 const t=Math.min(1,Math.max(0,scrollY/Math.max(1,distance)));
 reveal.setAttribute('height',String(130+t*270));
}
function requestPaint(){if(!scheduled){scheduled=true;requestAnimationFrame(paint)}}
addEventListener('scroll',requestPaint,{passive:true});
addEventListener('resize',requestPaint);
addEventListener('pageshow',requestPaint);
paint();
control.onclick=()=>{
 const visible=control.getAttribute('aria-pressed')==='false';
 control.setAttribute('aria-pressed',String(visible));
 notes.setAttribute('visibility',visible?'visible':'hidden');
 status.value=visible?'END_STATE':'';
};''','body{min-height:360vh}main{position:sticky;top:0}svg{max-height:53vh}@media(max-width:740px){svg{max-height:38vh}}')


def dialog(k,brand,code,copy,theme,art,details):
    o=SPECS[k]
    publish(k,brand,code,copy,theme,art,
       """const modal=document.querySelector('dialog');
control.onclick=()=>modal.showModal();
modal.addEventListener('close',()=>control.focus({preventScroll:true}));""",
       'section{grid-template-columns:1fr 1fr}figure{grid-column:1;grid-row:1}@media(max-width:740px){section{grid-template-columns:1fr}}',
       '<dialog aria-labelledby="record"><h2 id="record">'+o['output']+'</h2><p>'+details+'</p><form method="dialog"><button>Return</button></form></dialog>')


if __name__=='__main__':
    dialog('stacks','Library collection','Form · 05','A study of letterforms found in the field. Locate the bound edition in the reference collection.',
       '--base:#ede3ce;--ink:#27261c;--font:Georgia,serif;--weight:400;',
       '''<svg viewBox="0 0 420 410" role="img" aria-label="Citrus cover of the Wild Type field guide">
       <rect width="420" height="410" fill="#c6bc9d"/>
       <g transform="rotate(-9 210 205)">
       <rect x="109" y="50" width="230" height="332" fill="#554732"/>
       <rect x="103" y="47" width="229" height="329" fill="#f4eedb"/>
       <rect x="97" y="37" width="230" height="330" fill="#ea702e"/>
       <path fill="#ae4711" d="M97 37H115V367H97Z"/>
       <g fill="#231f18" font-family="Georgia,serif"><text x="124" y="121" font-size="76">Wild</text><text x="125" y="182" font-size="76">Type</text>
       <text x="134" y="325" font-size="168" font-style="italic">Æ</text></g></g></svg>''',
       'Wild Type · linen binding<br>Reference floor, aisle four. Request this copy at the reading desk.')

if __name__=='__main__':
    dialog('textile','Selvedge','Fabric studies','An open weave, yarn dyed in small batches. Inspect the material and weight for this sample.',
       '--base:#f9f4e6;--ink:#212950;--radius:32px;',
       '''<svg viewBox="0 0 420 410" role="img" aria-label="Woven indigo and cream windowpane fabric">
       <defs>
       <pattern id="check" width="96" height="96" patternUnits="userSpaceOnUse">
       <rect width="96" height="96" fill="#223561"/>
       <path stroke="#e7deba" stroke-width="19" opacity=".8" d="M21 0V96M0 21H96"/>
       <path stroke="#c46c4f" stroke-width="4" d="M44 0V96M0 44H96"/>
       </pattern>
       <pattern id="warp" width="6" height="6" patternUnits="userSpaceOnUse">
       <path stroke="#f5f1c1" d="M1 0V6M0 1H6" opacity=".31"/><path stroke="#15172d" d="M4 0V6M0 4H6" opacity=".5"/>
       </pattern></defs>
       <rect width="420" height="410" fill="#d8d0bc"/>
       <g transform="rotate(8 210 205)">
       <rect x="60" y="46" width="304" height="332" fill="#857559"/>
       <rect x="51" y="35" width="304" height="332" fill="url(#check)"/>
       <rect x="51" y="35" width="304" height="332" fill="url(#warp)"/>
       <path d="M51 339H355" stroke="#fff8d6" stroke-width="4" stroke-dasharray="6 3"/>
       </g></svg>''','Indigo · 310 gsm<br>Wash cold and line dry. The fabric softens with use.')

if __name__=='__main__':
    dialog('isles','Passage','Friday · 14','A morning crossing to Sora Bay. Check the departure time and boarding pier before you travel.',
       '--base:#113a4d;--ink:#ffecbb;--font:Georgia,serif;--weight:400;',
       '''<svg viewBox="0 0 420 410" role="img" aria-label="Ferry crossing a sunlit channel between the islands">
       <rect width="420" height="410" fill="#87c2ca"/>
       <circle cx="280" cy="135" r="88" fill="#ffd592"/>
       <path d="M0 123L97 87L164 129L238 197H0Z" fill="#416c66"/>
       <path d="M420 117L336 155L275 197H420Z" fill="#22574c"/>
       <path d="M0 195H420V410H0Z" fill="#166583"/>
       <path d="M0 255H65M32 277H132M307 267H400M286 344H391M10 357H144M60 222H169M194 331H241" stroke="#70b5be" stroke-width="5"/>
       <g transform="translate(198 250) rotate(-17)">
       <path d="M-36 65L-70 143M36 65L70 143" fill="none" stroke="#ebe9ce" stroke-width="12"/>
       <path fill="#ffeed3" d="M-46 55V-37L0-100L46-37V55Z"/>
       <rect x="-35" y="-30" width="70" height="72" fill="#d95426"/>
       <path stroke="#0e3446" stroke-width="14" d="M-28-15H28"/>
       </g></svg>''',
       '09:35 · Sora Bay<br>Foot passengers board from 09:15. Bring your boarding pass to the gate.')

