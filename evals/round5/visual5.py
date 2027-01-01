def states(k,o):
    if k in COUNTERS:
        body=COUNTERS[k]
    else:
        body='''<script>let on=$state(false)</script><p role="status">{on?"%s":"%s"}</p>
           <button onclick={()=>on=!on}>{on?"%s":"%s"}</button>'''%(o['output'],o['initial'],o['undo'],o['button'])
    return '<h1>'+o['title']+'</h1>'+body


def dialog(o):
    content='<h1>'+o['title']+'</h1>'
    intro='<h2 id="heading">'+o['output']+'</h2><p>'+' · '.join(o['details'])+'</p>'
    if o['component']:
        return ('<script>let sheet;let opener</script>'+content+'<button bind:this={opener} onclick={()=>sheet.showModal()}>'
                +o['button']+'</button><dialog aria-labelledby="heading" bind:this={sheet} onclose={()=>opener.focus()}>'
                +intro+'<form method="dialog"><button>Close</button></form></dialog>')
    return ('<!doctype html><html lang="en"><head><title>Preview</title></head><body>'+content+'<button id="show">'
            +o['button']+'</button><dialog aria-labelledby="heading">'+intro+'<form method="dialog"><button>Close</button></form></dialog>'
            +'<script>const modal=document.querySelector("dialog");show.onclick=()=>modal.showModal();modal.onclose=()=>show.focus()</script></body></html>')



from cases import block
COUNTERS={
'magnify':'''<script>let s=$state(100)</script><button onclick={()=>s=Math.min(s+25,175)}>Zoom in</button><button onclick={()=>s=Math.max(s-25,50)}>Zoom out</button><output>Scale {s}%</output>''',
'sorter':'''<script>let selected=$state("Coarse");const stock={Coarse:16,Grain:38,Fine:27}</script>
{#each Object.keys(stock) as label}<button onclick={()=>selected=label} aria-pressed={selected===label}>{label}</button>{/each}
<output>{selected} {stock[selected]}</output>'''}


def mesh(k):
    setup={
'beacon':'''cube(2,.35,2,0x345065,0,-1.7,0)
cube(.45,2,.45,0x8d2222,0,-.6,0);cube(.31,1.4,.31,0xd34433,0,-.1,0)
cube(.54,.29,.54,0xefbb55,0,.7,0)
function move(p){items[2].position.y=-.1+p*1.15;items[3].position.y=.7+p*1.15}''',
'rail':'''for(const x of [-1,1]){for(const z of [-1.3,1.3])cube(.26,.3,1.6,0x788da5,x,0,z)}
cube(.74,.3,1.06,0xeb7432,-1,0,0)
function move(p){items[4].position.x=2*p-1}''',
'vault':'''for(const x of [-.73,.73])cube(1.46,2,2,0x20a881,x,0,0)
scene.add(new T.Mesh(new T.SphereGeometry(.73,32,32),new T.MeshStandardMaterial({color:0xffcc00})))
function move(p){items[0].position.x=-.73-p;items[1].position.x=.73+p}''',
'steps3':'''cube(4.6,.35,1.7,0x254660,0,-1,0)
for(let i=0;i<3;i++)cube(1.35,.35,1.5,0xd66622,(i-1)*1.45,-.65,0)
function move(p){for(let i=1;i<4;i++)items[i].position.y=-.65+p*.54*i}'''
    }[k]

    return '''const renderer=new T.WebGLRenderer({canvas:art,antialias:true})
      renderer.setSize(320,300,false)
      const scene=new T.Scene(), camera=new T.PerspectiveCamera(40,320/300,.1,60)
      camera.position.set(2.6,1.8,7);camera.lookAt(0,0,0)
      const sun=new T.DirectionalLight(0xfff6db,3)
      sun.position.set(-2,4,6)
      scene.add(sun,new T.AmbientLight(0xffffff,1))
      const items=[]
      function cube(w,h,d,c,x,y,z){
        const m=new T.Mesh(new T.BoxGeometry(w,h,d),new T.MeshStandardMaterial({color:c}))
        m.position.set(x,y,z);items.push(m);scene.add(m)
      }
      '''+setup+'''
      function draw(p){move(p);renderer.render(scene,camera)}'''


def motion(k):
    if k=='terrain':
        return ('<path fill="#206698" d="M0 120H320V300H0Z"/><path id="ice" d="M30 120L120 34 224 70 300 120 170 290Z" fill="#aadfee"/><path stroke="#173854" d="M0 120H320"/>',
                "function draw(p){art.querySelector('#ice').setAttribute('transform','translate(0 '+(46-135*p)+')')}")
    if k=='gauge':
        return ('<circle cx="160" cy="150" r="105" fill="#badddc"/><path d="M158 158L164 144 67 150Z" fill="#ab3636"/>',
                "function draw(p){art.querySelector('path').setAttribute('transform','rotate('+162*p+' 160 150)')}")
    if k=='zipper':
        return ('<path stroke="#2b185c" stroke-dasharray="8 4" stroke-width="22" d="M160 20V270"/><rect x="138" y="10" width="44" height="52" rx="9" fill="#e46428"/>',
                "function draw(p){art.querySelector('rect').setAttribute('y',10+208*p)}")
    return ('<path stroke="#212645" stroke-width="10" d="M160 146V290"/><path id="rotor" fill="#386899" d="M160 146L175 22 147 43Z M160 146L272 203 251 225Z M160 146L38 186 63 205Z"/>',
            "function draw(p){art.querySelector('#rotor').setAttribute('transform','rotate('+100*p+' 160 146)')}")

def animation(k,track,o):
    is_mesh=track=='3d'
    if is_mesh:art,setup='<canvas></canvas>',mesh(k)
    else:
        graphic,setup=motion(k)
        art='<svg viewBox="0 0 320 300">'+graphic+'</svg>'
    variable='canvas' if is_mesh else 'svg'
    pointer='import * as T from "three";' if is_mesh else ''
    intro='<h1>'+o['title']+'</h1>'
    body='<button>'+o['button']+'</button><output>Closed</output>'
    css='canvas,svg{display:block;width:320px;height:300px}'
    code=setup+'''
      let end=0
      const reduce=matchMedia('(prefers-reduced-motion: reduce)')
      const state={p:0}
      draw(0)
      const anim=gsap.to(state,{p:1,paused:true,duration:DURATION,onUpdate:()=>draw(state.p)})
      function click(){
        end=1-end
        label.textContent=end?'OUTPUT':'Closed'
        if(reduce.matches)anim.pause().progress(end)
        else if(end)anim.play()
        else anim.reverse()
      }
      button.onclick=click'''.replace('DURATION','.6' if is_mesh else '.65').replace('OUTPUT',o['output'])
    if o['component']:
        return ('<script>import {onMount} from "svelte";import {gsap} from "gsap";'+pointer+
                'let art,button,label;onMount(()=>{'+code+';return ()=>{anim.kill()'+
                (';renderer.dispose()' if is_mesh else '')+'}})</script>'+intro+
                art.replace('<'+variable,'<'+variable+' bind:this={art}')+
                body.replace('<button>','<button bind:this={button}>').replace('<output>','<output bind:this={label}>')+
                '<style>'+variable+'{display:block;width:320px;height:300px}</style>')
    if o['kind']=='scroll':
        css+='body{min-height:350vh}section{position:sticky;top:0}'
        code=setup+'''function update(){draw(scrollY/(document.documentElement.scrollHeight-innerHeight))}
          update();addEventListener("scroll",update)
          button.onclick=()=>{label.textContent="Depth visible";label.setAttribute("aria-label","Depth 30 m")}'''
    return ('<!doctype html><html><head><style>'+css+'</style></head><body><section>'+intro+art+body+
            '</section><script type="module">'+pointer+'const art=document.querySelector("'+variable+
            '"),button=document.querySelector("button"),label=document.querySelector("output");'+code+'</script></body></html>')


def pair(k,track,o):
    if track=='svelte':src=states(k,o)
    elif track=='layout':src=dialog(o)
    else:src=animation(k,track,o)
    return tuple(block('svelte' if o['component'] else 'html',s) for s in (src,src.replace('onclick','oncontextmenu')))

