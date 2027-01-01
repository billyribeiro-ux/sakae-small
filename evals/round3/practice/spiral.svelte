<script lang="ts">
  import * as T from 'three'
  import { onMount } from 'svelte'

  let canvas: HTMLCanvasElement
  let twisted = $state(false)
  let caption = $state('At rest')
  let turn = () => {}

  onMount(() => {
    const renderer = new T.WebGLRenderer({canvas,antialias:true,alpha:true})
    renderer.setPixelRatio(Math.min(2,devicePixelRatio))
    const scene = new T.Scene()
    const camera = new T.PerspectiveCamera(34,1,.1,50)
    const stand = new T.Group()
    stand.rotation.set(.3,-.56,.04)
    const amber = new T.DirectionalLight(0xffdeb6,3.2)
    const blue = new T.DirectionalLight(0x82b5ff,2)
    amber.position.set(-2,4,5)
    blue.position.set(3,-1,2)
    scene.add(stand,amber,blue,new T.HemisphereLight(0xfffbf1,0xa6c3cc,1.4))
    const finGeo = new T.BoxGeometry(3.3,.112,.54)
    const metal = new T.MeshStandardMaterial({color:0xf3bd72,metalness:.56,roughness:.24})
    const fins = new T.InstancedMesh(finGeo,metal,18)
    const shaft = new T.Mesh(new T.CylinderGeometry(.09,.09,4.44,32),metal)
    shaft.position.y=.10
    const plinth = new T.Mesh(new T.CylinderGeometry(1.25,1.42,.27,48),
      new T.MeshStandardMaterial({color:0x193648,roughness:.45}))
    plinth.position.y=-2.23
    stand.add(fins,shaft,plinth)
    const anchor = new T.Object3D()
    const reduce = matchMedia('(prefers-reduced-motion: reduce)')
    let frame = 0
    let phase = 0
    function draw(p:number) {
      phase=p
      stand.rotation.y=-.56+.62*p
      for(let i=0;i<fins.count;i++) {
        anchor.position.y=(i-8.5)*.222
        anchor.rotation.y=(i-8.5)*.24*p
        anchor.updateMatrix()
        fins.setMatrixAt(i,anchor.matrix)
      }
      fins.instanceMatrix.needsUpdate=true
      renderer.render(scene,camera)
    }
    function resize(){
      const w=canvas.clientWidth,h=canvas.clientHeight
      if(!w||!h)return
      renderer.setSize(w,h,false)
      camera.aspect=w/h
      camera.position.z=Math.max(10,8.7/camera.aspect)
      camera.updateProjectionMatrix()
      draw(phase)
    }
    function done(){
      cancelAnimationFrame(frame)
      draw(Number(twisted))
      caption=twisted?'Helix':'At rest'
    }
    turn=()=>{
      twisted=!twisted
      cancelAnimationFrame(frame)
      const start=performance.now(),target=Number(twisted),initial=phase
      const time=600*Math.abs(target-initial)
      if(!time||reduce.matches)return done()
      caption='Turning'
      const advance=(now:number)=>{
        const p=Math.max(0,(now-start)/time)
        if(p>=1)return done()
        draw(initial+(target-initial)*p*(2-p))
        frame=requestAnimationFrame(advance)
      }
      frame=requestAnimationFrame(advance)
    }
    resize()
    const box=new ResizeObserver(resize)
    box.observe(canvas)
    reduce.addEventListener('change',done)
    canvas.addEventListener('webglcontextrestored',resize)
    return ()=>{
      box.disconnect()
      cancelAnimationFrame(frame)
      reduce.removeEventListener('change',done)
      canvas.removeEventListener('webglcontextrestored',resize)
      fins.dispose()
      for(const mesh of [fins,shaft,plinth])mesh.geometry.dispose()
      metal.dispose()
      plinth.material.dispose()
      renderer.dispose()
    }
  })
</script>

<main>
  <header>MOVING SCULPTURE &nbsp; / &nbsp; 18</header>
  <h1>Counterturn</h1>
  <figure aria-label="A brass column of eighteen rotating fins">
    <canvas bind:this={canvas}>Eighteen slats on a single vertical spindle</canvas>
  </figure>
  <footer><button aria-pressed={twisted} onclick={() => turn()}>Twist</button><output>{caption}</output></footer>
</main>

<style>
  :global(body){margin:0;background:#0c202b}
  main{color:#ffe2ac;padding:4vmin;margin:auto;max-width:1220px;box-sizing:border-box;display:grid;height:100svh;min-height:450px;gap:12px;grid-template-rows:auto auto minmax(0,1fr) auto}
  header,footer{font:13px monospace;letter-spacing:.1em;border-top:1px solid #b3a783;padding-top:1rem}
  h1{margin:0;font:italic clamp(46px,9vw,13vh)/1 Georgia,serif;letter-spacing:-.055em}
  figure{margin:0;position:relative;background:radial-gradient(ellipse at 50% 60%,#21495a,transparent 64%)}
  canvas{position:absolute;inset:0;width:100%;height:100%}
  footer{display:flex;align-items:center;gap:2rem}
  button{font:600 18px system-ui;color:#102631;background:#ffe2ac;border:none;border-radius:32px;padding:.8rem 2rem;cursor:pointer}
  button:focus-visible{outline:2px solid #ffe2ac;outline-offset:4px}
</style>
