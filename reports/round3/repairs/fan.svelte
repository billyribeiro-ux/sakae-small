<script lang="ts">
  import { onMount } from 'svelte'
  import * as T from 'three'

  let canvas: HTMLCanvasElement
  let turned = $state(false)
  let phase = $state('At rest')
  let operate = () => {}

  onMount(() => {
    const view = new T.WebGLRenderer({ canvas, alpha: true, antialias: true })
    view.setPixelRatio(Math.min(2, devicePixelRatio))
    const space = new T.Scene()
    const camera = new T.PerspectiveCamera(35, 1, .1, 50)
    const windmill = new T.Group()
    const wheel = new T.Group()
    const light = new T.DirectionalLight(0xfff1da, 3.4)
    light.position.set(-4, 7, 5)
    space.add(windmill,light,new T.HemisphereLight(0xfffbea,0x89b2b7,1.8))
    const geometry = new Set<T.BufferGeometry>()
    const materials = new Set<T.Material>()
    function part(group: T.Group, shape: T.BufferGeometry, tint: number, x: number, y: number, z: number) {
      const surface = new T.MeshStandardMaterial({color:tint,roughness:.52})
      const mesh = new T.Mesh(shape,surface)
      geometry.add(shape)
      materials.add(surface)
      mesh.position.set(x,y,z)
      group.add(mesh)
      return mesh
    }
    windmill.rotation.set(.23,-.42,.03)
    part(windmill,new T.CylinderGeometry(.43,.89,3,48),0xf4ecd0,0,-.82,0)
    part(windmill,new T.ConeGeometry(.76,.83,24),0x245954,0,1.04,0)
    part(windmill,new T.CylinderGeometry(1.38,1.51,.23,48),0xac6a47,0,-2.4,0)
    part(windmill,new T.BoxGeometry(.44,.74,.19),0x225153,0,-1.94,.858)
    part(windmill,new T.BoxGeometry(.26,.34,.13),0x344342,0,-.77,.65)
    wheel.position.set(0,.56,.88)
    windmill.add(wheel)
    const hub = part(wheel,new T.CylinderGeometry(.26,.26,.78,32),0x1f5054,0,0,-.14)
    hub.rotation.x = Math.PI/2
    part(wheel,new T.SphereGeometry(.14,24,12),0xebad56,0,0,.23)
    for(let i=0;i<3;i++){
      const spoke = new T.Group()
      spoke.rotation.z = i*2*Math.PI/3
      wheel.add(spoke)
      part(spoke,new T.BoxGeometry(.095,2.08,.11),0x5e3926,0,1.04,0)
      const sail = part(spoke,new T.BoxGeometry(.48,1.62,.062),i===0?0xdf4623:0xf0a134,.19,1.23,0)
      sail.rotation.y=.25
      for(let rib=0;rib<5;rib++)part(spoke,new T.BoxGeometry(.47,.023,.08),0x733d2a,.19,.49+rib*.365,.026)
    }
    let frame=0, position=0
    const reduced = matchMedia('(prefers-reduced-motion: reduce)')
    function draw(n:number) {
      position=n
      wheel.rotation.z=-Math.PI*n/2
      view.render(space,camera)
    }
    function resize(){
      const w=canvas.clientWidth, h=canvas.clientHeight
      if(!w || !h)return
      view.setSize(w,h,false)
      camera.aspect=w/h
      camera.position.z=Math.max(10.5,9.3/camera.aspect)
      camera.updateProjectionMatrix()
      draw(position)
    }
    const observer=new ResizeObserver(resize)
    observer.observe(canvas)
    resize()
    function finish(){
      cancelAnimationFrame(frame)
      draw(Number(turned))
      phase=turned?'Turned':'At rest'
    }
    operate=()=>{
      turned=!turned
      const from=position,to=Number(turned),duration=600*Math.abs(to-from)
      cancelAnimationFrame(frame)
      if(reduced.matches||!duration)return finish()
      const start=performance.now()
      phase='Turning'
      function tick(now:number){
        const t=Math.max(0,(now-start)/duration)
        if(t>=1)return finish()
        draw(from+(to-from)*(1-(1-t)**3))
        frame=requestAnimationFrame(tick)
      }
      frame=requestAnimationFrame(tick)
    }
    reduced.addEventListener('change',finish)
    canvas.addEventListener('webglcontextrestored',resize)
    return ()=>{
      observer.disconnect()
      cancelAnimationFrame(frame)
      canvas.removeEventListener('webglcontextrestored',resize)
      reduced.removeEventListener('change',finish)
      geometry.forEach(g=>g.dispose())
      materials.forEach(m=>m.dispose())
      view.dispose()
    }
  })
</script>

<main>
  <header>ENGINEERING STUDIES &nbsp; / &nbsp; 09</header>
  <h1>Field Mill</h1>
  <figure aria-label="Three wooden sails on a limewashed windmill"><canvas bind:this={canvas}>Three sails on a windmill</canvas></figure>
  <footer><output>{phase}</output><button aria-pressed={turned} onclick={() => operate()}>Rotate</button></footer>
</main>

<style>
  :global(body){margin:0;background:#e7eddf}
  main{box-sizing:border-box;color:#153e3a;padding:5vmin;max-width:1140px;margin:auto;min-height:480px;height:100svh;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:1rem}
  header,footer{font:14px monospace;letter-spacing:.08em;border-top:1px solid;padding-top:1rem}
  h1{font:normal clamp(52px,10vw,12vh)/1 Georgia;letter-spacing:-.06em;margin:0}
  figure{position:relative;margin:0;background:radial-gradient(ellipse 20% 6% at 50% 79%,#47563430,transparent)}
  canvas{position:absolute;width:100%;height:100%}
  footer{display:flex;align-items:center;justify-content:space-between}
  button{cursor:pointer;font:600 17px system-ui;padding:14px 28px;background:#18473e;color:#fff;border:none;border-radius:42px}
  button:focus-visible{outline:2px solid #153e3a;outline-offset:4px}
</style>
