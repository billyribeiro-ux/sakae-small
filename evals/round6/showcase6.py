"""Post-submission examples for debugging. Never a training input or part of model scoring."""
from base6 import *
import pages6 as layout
from pages6 import mesh,publish,dialog,TWEEN

def build():
    dest=HERE/'followup'
    layout.DEST=dest
    layout.SPECS=read(HERE/'private.json')
    mesh('cargo','Port services','Berth 6','Lift the container clear of the pier, cross the channel and set it on deck.',
        '--base:#f5ebcb;--ink:#112e43;', 'canvas{background:#c2e0db}',
        '''camera.position.set(2.4,4.1,8.1);camera.lookAt(0,.76,0);
box(5.8,.14,3.5,0x12738b,0,-.17,0);
box(2.13,.6,3.56,0xe9bba2,-1.86,.15,0);
box(2.15,.57,3.13,0x353346,1.44,.17,.02);
box(2.2,.14,3.23,0xe96730,1.44,.51,0);
for(const z of [-1.5,-.9,.9,1.5])box(.24,.19,.14,0x342a29,-.87,.53,z);
for(let i=0;i<8;i++)box(.5,.025,.042,0xa8eef0,-.32+.16*(i%3),-.094,-1.46+i*.4);
const group=new T.Group();scene.add(group);
group.add(box(1.42,.94,1.68,0x184ba9,0,.47,0));
for(let i=0;i<10;i++)group.add(box(.05,.96,1.73,0x406ddc,-.63+.14*i,.48,0));
group.add(box(.9,.18,.025,0xfff6da,0,.58,.875));
function draw(t){
 const u=T.MathUtils.smootherstep(t,.18,.82);
 group.position.set(-1.76+3.19*u,.45+.13*u+1.37*Math.sin(Math.PI*t),0);
 renderer.render(scene,camera);
}''')
    mesh('scope','Observatory','Field kit / 02','Slide the silver drawtube out of its brass housing. The objective stays fixed.',
        '--base:#121625;--ink:#f7da86;--font:Georgia;--weight:400;--radius:32px',
        'canvas{background:radial-gradient(#514653,#141727 76%)}',
        '''camera.position.set(3.6,2.4,6.5);camera.lookAt(0,.1,0);
tube(1.19,.15,0xd4a257,.16,-1.5,0,.24,.71);
tube(.15,1.89,0xf2c055,.16,-.51,0,.27,.66);
const axis=new T.Group();scene.add(axis);axis.rotation.z=.24;axis.position.y=.41;
function sectionAt(radius,len,c,x,metal){
 const obj=tube(radius,len,c,x,0,0,.26,metal);
 obj.rotation.z=-Math.PI/2;axis.add(obj);return obj;
}
sectionAt(.61,2.13,0xe1a344,.46,.51);
for(const x of [-.51,1.04,1.55])sectionAt(.68,.13,0xf4ca66,x,.75);
sectionAt(.56,.09,0x143168,1.6,.14);
sectionAt(.39,.075,0x23519b,1.62,.3);
const sliding=sectionAt(.41,1.77,0xd9e4ef,-.26,.48);
const lens=sectionAt(.46,.26,0x322727,-1.2,.24);
function draw(t){sliding.position.x=-.26-1.14*t;lens.position.x=-1.2-1.14*t;renderer.render(scene,camera)}''')
    mesh('pages','Monograph','Specimen 12','Lift the linen cover on its spine to reveal the first page.',
        '--base:#e1e6d8;--ink:#4a1918;--weight:400;--font:Georgia', 'canvas{background:#d3d9c6}',
        '''camera.position.set(1.26,6.94,4.04);camera.lookAt(0,.53,0);
box(2.1,.1,3.21,0x9d2e22,1.03,.01,0);
box(2.03,.36,3.09,0xffefc6,1.018,.24,0);
box(.15,.53,3.26,0x322022,-.08,.21,0);
for(let j=0;j<6;j++)box(j===5?.85:1.46,.012,.023,0x6d6354,j===5?.747:1.05,.42,-.21+.15*j);
const hinge=new T.Group();hinge.position.set(0,.5,0);scene.add(hinge);
hinge.add(box(2.14,.10,3.23,0xba3325,1.06,0,0));
hinge.add(box(.09,.12,3.23,0x401a16,.17,0,0));
for(let j=0;j<3;j++)hinge.add(box(1.23,.017,.063,0xf3d288,1.12,.056,-.93+.12*j));
function draw(t){hinge.rotation.z=t*3.04;renderer.render(scene,camera)}''')
    motion=TWEEN.replace('DURATION','.65').replace('power1.inOut','power2.inOut')
    publish('plunger','Factory 17','Press test','Lower the steel plate to pull an impression. Reverse at any point.',
        '--base:#ffdf55;--ink:#25212b;',
        '''<svg role="img" aria-label="Steel platen on two guide rods" viewBox="0 0 450 404">
<defs><pattern id="stripe" width="34" height="30" patternUnits="userSpaceOnUse" patternTransform="rotate(30)"><rect width="17" height="30" fill="#211e29"/></pattern></defs>
<rect width="450" height="404" fill="#25212b"/><path stroke="#8a8388" stroke-width="17" d="M66 32V357M384 32V357"/>
<rect x="39" y="337" width="372" height="33" fill="#bdada4"/><rect x="79" y="319" width="292" height="17" fill="#fff6e4"/>
<g id="platen"><path d="M225 -145V98" stroke="#d1c8b8" stroke-width="60"/><rect x="43" y="98" width="364" height="66" rx="5" fill="#ff552e"/><rect x="43" y="128" width="364" height="24" fill="url(#stripe)"/><rect x="58" y="164" width="334" height="21" fill="#eadacb"/></g>
<rect x="32" y="19" width="386" height="40" fill="#ffdf55"/></svg>''',
        '''const steel=document.querySelector('#platen');
function draw(t){steel.setAttribute('transform','translate(0 '+134*t+')')}'''+motion)
    publish('radar','Marine traffic','Sector 4','Sweep the northern approach and track the two craft beyond the breakwater.',
        '--base:#07292f;--ink:#b3f6c4;--radius:30px;',
        '''<svg viewBox="0 0 440 440" role="img" aria-label="Circular coastal radar">
<defs><pattern id="dots" width="16" height="16" patternUnits="userSpaceOnUse"><circle fill="#439680" r="1.4" cx="4" cy="4"/></pattern></defs>
<circle cx="220" cy="220" r="216" fill="url(#dots)" stroke="#a7ee9e" stroke-width="4"/>
<g stroke="#58918a" fill="none"><circle cx="220" cy="220" r="160"/><circle cx="220" cy="220" r="100"/><circle cx="220" cy="220" r="40"/><path d="M220 0V440M0 220H440M68 68L372 372M68 372L372 68"/></g>
<g id="sweep"><path d="M220 220L83 57A213 213 0 0 1 220 7Z" fill="#a9ff74" opacity=".45"/><path d="M220 220V7" stroke="#e3ff68" stroke-width="5"/></g>
<g fill="#ffc37c"><circle cx="296" cy="105" r="9"/><circle cx="332" cy="278" r="11"/></g><circle cx="220" cy="220" r="9" fill="#eefff4"/></svg>''',
        """const sector=document.querySelector('#sweep');
function draw(t){sector.setAttribute('transform','rotate('+140*t+' 220 220)')}"""+motion)
    publish('shaft','Geology archive','Survey 04','Scroll through the rock layers. Switch on the survey markers to read depths.',
        '--base:#251f20;--ink:#ffcc8d;--weight:500;--font:Georgia',
        '''<svg viewBox="0 0 420 440" role="img" aria-label="Mine lift and depth marks in layered rock">
<rect width="420" height="440" fill="#663937"/><path d="M0 54L420 120V216L0 140Z" fill="#ad5440"/>
<path d="M0 284L420 180V254L0 350Z" fill="#ec844b"/><path d="M0 360L420 288V440H0Z" fill="#392e31"/>
<path d="M210 0V440" stroke="#180f10" stroke-width="122"/><path id="rope" d="M210 0V26" stroke="#f5d99d" stroke-width="4"/>
<g id="lift"><rect x="163" y="24" width="94" height="68" fill="#ffce46"/><path d="M173 34H246V59H173Z" fill="#643734"/><rect x="174" y="72" width="72" height="5" fill="#201920"/></g>
<g id="levels" visibility="hidden" font-family="monospace" font-size="24" fill="white"><text x="24" y="54">0 m</text><text x="24" y="223">40 m</text><text x="24" y="398">80 m</text></g></svg>''',
        '''const lift=document.querySelector('#lift'),rope=document.querySelector('#rope');
let frame=0;
function draw(){
 frame=0;
 const p=Math.min(1,Math.max(0,scrollY/Math.max(1,document.documentElement.scrollHeight-innerHeight)));
 const y=324*p;
 rope.setAttribute('d','M210 0V'+(25+y));
 lift.setAttribute('transform','translate(0 '+y+')');
}
function requestDraw(){if(!frame)frame=requestAnimationFrame(draw)}
addEventListener('scroll',requestDraw,{passive:true});addEventListener('resize',requestDraw);
draw();
control.onclick=()=>{
 const show=control.getAttribute('aria-pressed')==='false';
 control.setAttribute('aria-pressed',String(show));
 document.querySelector('#levels').setAttribute('visibility',show?'visible':'hidden');
 status.value=show?'END_STATE':'';
};''','body{min-height:360vh}main{position:sticky;top:0}svg{max-height:52vh}@media(max-width:740px){svg{max-height:33vh}}')

    dialog('clayroom','Field ceramics','Stoneware studio','Follow the final glaze firing in our brick kiln.',
           '--base:#f5e6d7;--ink:#813920;--font:Georgia;--weight:400',
           '''<svg role="img" aria-label="Three hand-thrown bowls" viewBox="0 0 430 390"><rect width="430" height="390" fill="#a54528"/><circle cx="219" cy="198" r="162" fill="#ffad51"/>
<g fill="#e8dec3" stroke="#79382b" stroke-width="4">''' + ''.join(
               f'<path d="M{x} {y}h{w}q-15 88 -{w//2} 88T{x} {y}"/><ellipse cx="{x+w/2}" cy="{y}" rx="{w/2}" ry="19" fill="#9f4730"/>'
               for x,y,w in [(108,235,214),(98,183,220),(118,126,216)])+'</g></svg>',
           'Stoneware · 1260 °C')
    dialog('hangar','Northline','Flight 87','Your parcel has cleared customs. Check the gate for the final connection.',
           '--base:#edf1fb;--ink:#173683;--weight:800',
           '''<svg viewBox="0 0 420 390" role="img" aria-label="Parcel plane passing through low cloud">
<rect width="420" height="390" fill="#c7dcfb"/><path d="M-20 260Q0 124 92 185Q160 138 239 212Q363 98 437 183V400H-20Z" fill="#faf7ec"/>
<g transform="rotate(-19 210 172)"><path d="M33 165L12 94H43L104 154H345Q382 154 404 179Q394 204 343 206H91Q52 195 33 165Z" fill="#1b3d83"/><path d="M168 170L89 42H134L279 170M179 193L81 327H129L288 193" fill="#f75825"/>
<path d="M108 174H354" stroke="white" stroke-width="9" stroke-dasharray="10 9"/></g></svg>''',
           'Gate 12 · Reykjavik')
    dialog('plum','Brook farm','Field guide','Plan a visit when the plums are ready to pick.',
           '--base:#e7edc5;--ink:#38283b;--font:Georgia;--weight:400;--radius:28px',
           '''<svg viewBox="0 0 420 428" role="img" aria-label="Deep purple damsons still on the branch">
<rect width="420" height="428" fill="#b8c782"/><path d="M162 220Q124 88 344 8M208 78Q301 113 302 232" fill="none" stroke="#463327" stroke-width="10"/>
<path d="M223 77Q115 -11 9 105Q105 147 223 77M259 104Q435 37 403 192Q331 196 259 104" fill="#2f5a39"/>
<ellipse cx="139" cy="258" rx="106" ry="135" fill="#4b294b"/><ellipse cx="294" cy="276" rx="98" ry="125" fill="#37243d"/>
<ellipse cx="104" cy="193" rx="28" ry="41" fill="#815282"/><ellipse cx="278" cy="211" rx="31" ry="40" fill="#593861"/></svg>''',
           'Damson · September')


if __name__=='__main__':build()
