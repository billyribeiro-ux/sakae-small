"""Small grader sentinels for browser functionality. Excluded from all prompts and data."""
def fixtures(t,o):
    track=t['track']
    name=t['id']
    title,button,output=o['title'],o['button'],o['output']
    if track=='svelte':
        markup={
        'seats':'''<script>let active=$state(false)</script><button onclick={()=>active=!active}>{active?'Cancel':'Join'}</button><p role="status">{active?'Reserved':'Open'}</p>''',
        'copies':'''<script>let n=$state(0)</script><button onclick={()=>n=Math.min(n+1,3)}>Add</button><button onclick={()=>n=Math.max(n-1,0)}>Remove</button><output>Copies {n}</output>''',
        'flora':'''<script>let s=$state('Leaf');const counts={Leaf:7,Bark:4,Seed:2}</script>{#each Object.entries(counts) as [k,n]}<button aria-pressed={s===k} onclick={()=>s=k}>{k}</button>{/each}<output>{s} {counts[s]}</output>'''}[name]
        code=f'<h1>{title}</h1>'+markup
        return code,code.replace('onclick=', 'oncontextmenu=')
    base=f'<!doctype html><html><head><meta charset="UTF-8"><style>body{{margin:10px;color:black;background:white}} button{{color:black;background:white}} canvas,svg{{display:block}} h1{{font-size:24px}}</style></head><body><h1>{title}</h1><button id="go">{button}</button><p style="height:28px" id="out"></p>'
    js='const go=document.querySelector("#go"), out=document.querySelector("#out"); let active=false; const still=matchMedia("(prefers-reduced-motion: reduce)").matches;\n'
    click='go.onclick=()=>{active=!active;out.textContent=active?'+repr(output)+':"";'
    if track=='layout':
        base+=f'<dialog aria-label="Panel"><button autofocus>Done</button>{output}</dialog>'
        js+='go.onclick=()=>document.querySelector("dialog").showModal()'
    if track=='3d':
        js+='''import * as THREE from 'three';
const r=new THREE.WebGLRenderer({antialias:true});r.setSize(330,330);document.body.appendChild(r.domElement)
const scene=new THREE.Scene(),cam=new THREE.PerspectiveCamera(45,1,.1,80);cam.position.z=7
const light=new THREE.DirectionalLight(0xffffff,3);light.position.set(0,3,3);scene.add(light)
const parts=[]
for(let i=-2;i<=2;i++){const box=new THREE.Mesh(new THREE.BoxGeometry(.36,2,.45),new THREE.MeshStandardMaterial({color:0xb48444}));scene.add(box);parts.push(box)}
let amount=0,handle;
function draw(){parts.forEach((m,i)=>{m.position.x=(i-2)*(.5+amount*.47);m.rotation.y=.7*amount});r.render(scene,cam)}
draw()
'''+click+'''cancelAnimationFrame(handle);let start=performance.now(),from=amount,to=Number(active);
function tick(now){let t=still?1:Math.min(1,Math.max(0,(now-start)/600));amount=from+t*(to-from);draw();if(t<1)handle=requestAnimationFrame(tick)}
tick(start)}'''
    if track=='motion':
        base+='<svg width="330" height="240"><rect width="100" height="180" y="20" id="part" fill="navy"/></svg>'
        js+='const part=document.querySelector("#part");\n'
        if name=='strata':
            js+='document.body.style.height="330vh";part.ownerSVGElement.style="position:sticky;top:140px";onscroll=()=>part.setAttribute("x",scrollY/11);'+click+'}'
        elif name=='reel':
            js+=click+'gsap.to(part,{duration:still?0:.65,x:active?210:0,ease:"linear",overwrite:true})}'
        else:
            js+='part.style.transition=still?"none":"transform 650ms linear";'+click+'part.style.transform=active?"translateX(210px)":"none"}'
    code=base+'<script type="module">'+js+'</script></body></html>'
    return code,code.replace('go.onclick=','go.oncontextmenu=')

