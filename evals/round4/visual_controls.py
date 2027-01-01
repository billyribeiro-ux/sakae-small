"""Positive and negative controls for browser instrumentation, excluded from all prompts."""
from cases import block

COUNTERS={
    'tickets':'''<script>let n=$state(1)</script>
      <button onclick={()=>n=Math.min(7,n+2)}>Add two</button>
      <button onclick={()=>n=Math.max(1,n-2)}>Remove two</button><output>Tickets {n}</output>''',
    'swatches':'''<script>let ink=$state("Ash");const hues={Ash:5,Clay:12,Pine:9}</script>
      {#each Object.keys(hues) as name}<button aria-pressed={ink===name} onclick={()=>ink=name}>{name}</button>{/each}
      <output>{ink} {hues[ink]}</output>'''
}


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


def mesh(k):
    setup={
        'shutters':'''for(let i=0;i<6;i++)cube(.7,2.8,.15,0xc18952,(i-2.5)*.78,0,0)
          cube(5.4,3.4,.1,0xb8c9dd,0,0,-.5)
          function move(p){items.slice(0,6).forEach(m=>m.rotation.y=p*1.45)}''',
        'saturn':'''const globe=new T.Mesh(new T.SphereGeometry(1,48,24),new T.MeshStandardMaterial({color:0xe4b277}))
          scene.add(globe)
          for(let i=0;i<3;i++){
            const ring=new T.Mesh(new T.TorusGeometry(1.38+i*.3,.09,12,64),new T.MeshStandardMaterial({color:[0xd34d78,0x81c2f7,0xe3dc74][i]}))
            ring.rotation.x=1.17;items.push(ring);scene.add(ring)
          }
          function move(p){items.forEach((m,i)=>m.position.y=(i-1)*1.38*p)}''',
        'toolbox':'''cube(4.5,.24,3,0x765953,0,-1.45,0)
          cube(3.5,2.4,1.7,0x254fc2,0,0,0)
          cube(3.28,.7,.87,0x409fda,0,.65,.49)
          cube(.9,.15,.15,0xffffff,0,.65,.97)
          function move(p){items[2].position.z=.49+p;items[3].position.z=.97+p}''',
        'tiles':'''for(let i=0;i<4;i++)cube(.95,2,.15,[0xffce86,0xaae4ed,0xdf5671,0x9983cf][i],0,0,i*.18)
          function move(p){items.forEach((m,i)=>m.position.x=(i-1.5)*(.27+1.04*p))}'''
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
    if k=='pennant':
        return ('<path stroke="#312d25" stroke-width="5" d="M70 10V278"/><path id="flag" fill="#c03527" d="M72 10L260 52L72 85Z"/>',
                "function draw(p){art.querySelector('#flag').setAttribute('transform','translate(0 '+(192-192*p)+')')}")
    if k=='survey':
        return ('<path id="river" d="M29 2 Q357 23 97 134T303 294" fill="none" stroke="#1e56ac" stroke-width="14" pathLength="1" stroke-dasharray="1"/>',
                "function draw(p){art.querySelector('path').setAttribute('stroke-dashoffset',String(1-p))}")
    if k=='pointer':
        return ('<path d="M10 199H310" stroke="black" stroke-width="4"/><g><rect x="9" y="151" width="83" height="45" fill="#8b201a"/><path d="M9 151L50 178 92 151" stroke="white" fill="none"/></g>',
                "function draw(p){art.querySelector('g').setAttribute('transform','translate('+210*p+' 0)')}")
    return ('<rect width="320" height="300" fill="#acf"/><path d="M95 5H210M95 295H210" stroke="#555" stroke-width="10"/><path id="boat" d="M160 25L201 65V114H119V65Z" fill="#164179"/>',
            "function draw(p){art.querySelector('#boat').setAttribute('transform','translate(0 '+(165-165*p)+')')}")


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
          button.onclick=()=>{label.textContent="Markers on";art.querySelector("path").setAttribute("stroke-linecap","round")}'''
    return ('<!doctype html><html><head><style>'+css+'</style></head><body><section>'+intro+art+body+
            '</section><script type="module">'+pointer+'const art=document.querySelector("'+variable+
            '"),button=document.querySelector("button"),label=document.querySelector("output");'+code+'</script></body></html>')


def pair(k,track,o):
    if track=='svelte':src=states(k,o)
    elif track=='layout':src=dialog(o)
    else:src=animation(k,track,o)
    return tuple(block('svelte' if o['component'] else 'html',s) for s in (src,src.replace('onclick','oncontextmenu')))

