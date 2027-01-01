<script lang="ts">
  import { onMount } from 'svelte'
  import * as T from 'three'

  let canvas: HTMLCanvasElement
  let high = $state(false)
  let status = $state('Level')
  let toggle = () => {}
  onMount(() => {
    const renderer = new T.WebGLRenderer({canvas,antialias:true,alpha:true})
    renderer.setPixelRatio(Math.min(2,devicePixelRatio))
    const scene=new T.Scene()
    const camera=new T.PerspectiveCamera(34,1,.1,60)
    const blocks=new T.Group()
    blocks.rotation.set(.34,-.52,0)
    const light=new T.DirectionalLight(0xffefdb,3.8)
    light.position.set(2,6,3)
    scene.add(light,blocks,new T.HemisphereLight(0xfff1e3,0xb6a997,1.45))
    const geo=new T.BoxGeometry(1,3,2.6)
    const stone=new T.MeshStandardMaterial({color:0xccbcaa,roughness:.91})
    const steps=Array.from({length:5},(_,i)=>{
      const box=new T.Mesh(geo,stone)
      box.position.x=1.06*(i-2)
      blocks.add(box)
      return box
    })
    const reduce=matchMedia('(prefers-reduced-motion: reduce)')
    let position=0,frame=0
    function draw(p:number){
      position=p
      steps.forEach((step,i)=>step.position.y=p*(i-2)*.54)
      renderer.render(scene,camera)
    }
    function fit(){
      const {clientWidth:w,clientHeight:h}=canvas
      if(!w||!h)return
      renderer.setSize(w,h,false)
      camera.aspect=w/h
      camera.position.z=Math.max(12.8,12.5/camera.aspect)
      camera.updateProjectionMatrix()
      draw(position)
    }
    function finish(){
      cancelAnimationFrame(frame)
      draw(Number(high))
      status=high?'Staircase':'Level'
    }
    toggle=()=>{
      high=!high
      cancelAnimationFrame(frame)
      const start=performance.now(),origin=position,change=Number(high)-origin
      if(!change||reduce.matches)return finish()
      status='Moving'
      function animate(now:number){
        const t=Math.max(0,(now-start)/(600*Math.abs(change)))
        if(t>=1)return finish()
        draw(origin+change*t*t*(3-2*t))
        frame=requestAnimationFrame(animate)
      }
      frame=requestAnimationFrame(animate)
    }
    fit()
    const observer=new ResizeObserver(fit)
    observer.observe(canvas)
    reduce.addEventListener('change',finish)
    return ()=>{
      cancelAnimationFrame(frame)
      reduce.removeEventListener('change',finish)
      observer.disconnect()
      stone.dispose()
      geo.dispose()
      renderer.dispose()
    }
  })
</script>

<main>
  <header>CAST CONCRETE / 05</header>
  <h1>Shift Work</h1>
  <section><canvas bind:this={canvas} aria-label="Five concrete plinths seen from above"></canvas></section>
  <footer><button aria-pressed={high} onclick={()=>toggle()}>Stagger</button><output>{status}</output></footer>
</main>

<style>
  :global(body){margin:0;background:#eee8df;color:#343030}
  main{margin:auto;height:100svh;min-height:490px;padding:4vmin;box-sizing:border-box;max-width:1240px;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:16px}
  header,footer{border-top:1px solid;padding-top:16px;display:flex;align-items:center;justify-content:space-between;gap:10px;font:14px monospace;flex-wrap:wrap}
  h1{font:clamp(48px,9vw,13vh)/1 Georgia,serif;letter-spacing:-.05em;margin:0}
  section{display:grid;place-items:center;min-height:0;position:relative}
  button{padding:14px 22px;cursor:pointer;border:0;border-radius:3px;font:600 17px system-ui;background:#343030;color:#eee8df}
  button:focus-visible{outline:3px dashed #343030;outline-offset:4px}
  canvas{position:absolute;width:100%;height:100%}h1{font-family:system-ui;font-weight:750}
</style>

