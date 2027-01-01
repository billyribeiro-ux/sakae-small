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
'onion':'''<script>let count=$state(3)</script>
<button onclick={()=>count=Math.min(5,count+1)}>More frames</button>
<button onclick={()=>count=Math.max(1,count-1)}>Fewer frames</button><output>Frames {count}</output>''',
'spacing':'''<script>let active=$state("Book");const sizes={Tight:2,Book:9,Wide:18}</script>
{#each Object.keys(sizes) as s}<button aria-pressed={s===active} onclick={()=>active=s}>{s}</button>{/each}
<output>{active} {sizes[active]}</output>'''}


def mesh(k):
    setup={
'cargo':'''cube(2,.4,2,0x347967,-1,0,0);cube(1.8,.5,2.2,0x354473,1.25,0,0)
cube(1,.9,.75,0x4477ec,-1,.7,0)
function move(p){items[2].position.set(-1+2.25*p,.7+Math.sin(Math.PI*p),0)}''',
'scope':'''cube(.4,1.7,.4,0x383539,0,-.7,0)
cube(1.9,.8,.8,0xac8346,-.7,.5,0);cube(1.5,.5,.5,0xacaca1,0,.5,0)
cube(.3,.9,.9,0x213258,.82,.5,0)
function move(p){items[2].position.x=.75*p;items[3].position.x=.82+.75*p}''',
'pages':'''cube(2,.48,2.3,0xffefe1,.8,-.4,0)
cube(.2,.75,2.3,0x382133,-.3,-.4,0);cube(2,.18,2.3,0xdc3624,.8,-.04,0)
function move(p){items[2].position.x=Math.cos(p*2.6)-.2;items[2].position.y=Math.sin(p*2.6)-.04;items[2].rotation.z=p*2.6}''',
'glasshouse':'''for(const x of [-1,1])cube(.24,2,1.5,0x43aa55,x,0,0)
cube(2.4,.18,1.6,0xf8efd0,0,1.1,0);cube(1.8,2,.22,0xf4b230,0,0,.92)
function move(p){items[3].position.x=-1.8*p}'''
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
    if k=='plunger':
        return ('<path fill="#dedede" d="M20 230H300V255H20Z"/><rect x="45" y="12" width="230" height="51" fill="#b32411"/>',
                "function draw(p){art.querySelector('rect').setAttribute('y',12+p*167)}")
    if k=='radar':
        return ('<circle cx="160" cy="150" r="132" fill="#113d2b"/><path fill="#81db5b" d="M160 150L160 20L202 28Z"/>',
                "function draw(p){art.querySelector('path').setAttribute('transform','rotate('+140*p+' 160 150)')}")
    if k=='shaft':
        return ('<path fill="#aaaaad" d="M95 0H225V300H95Z"/><rect x="112" width="96" height="54" fill="#883129"/>',
                "function draw(p){art.querySelector('rect').setAttribute('y',240*p)}")
    return ('<path d="M10 80H310" stroke="#213944" stroke-width="88" stroke-dasharray="3 5"/><rect x="10" y="10" width="45" height="185" fill="#891126" fill-opacity=".7"/>',
            "function draw(p){art.querySelector('rect').setAttribute('x',10+255*p)}")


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
          button.onclick=()=>{label.textContent="Markers visible";label.setAttribute("aria-label","Depth 40 m")}'''
    return ('<!doctype html><html><head><style>'+css+'</style></head><body><section>'+intro+art+body+
            '</section><script type="module">'+pointer+'const art=document.querySelector("'+variable+
            '"),button=document.querySelector("button"),label=document.querySelector("output");'+code+'</script></body></html>')


def pair(k,track,o):
    if track=='svelte':src=states(k,o)
    elif track=='layout':src=dialog(o)
    else:src=animation(k,track,o)
    return tuple(block('svelte' if o['component'] else 'html',s) for s in (src,src.replace('onclick','oncontextmenu')))

