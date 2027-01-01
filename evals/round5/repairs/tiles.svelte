<script lang="ts">
  import { onMount } from 'svelte'
  import * as T from 'three'
  let canvas: HTMLCanvasElement
  let active = $state(false)
  let disabled = $state(false)
  let play = () => {}
  onMount(() => {
    const context = canvas.getContext('webgl2',{antialias:true,alpha:true})
    if (!context) { disabled = true; return }
    const renderer = new T.WebGLRenderer({canvas,context,alpha:true,antialias:true})
    const camera = new T.PerspectiveCamera(35,1,.1,50)
    const scene = new T.Scene()
    const sun = new T.DirectionalLight(0xffecd8,2.4)
    sun.position.set(4,6,3)
    scene.add(sun,new T.HemisphereLight(0xf8ffff,0x8692c3,1.8))
    const plate = new T.BoxGeometry(1.14,2.62,.16)
    const rail = new T.Mesh(new T.BoxGeometry(5.4,.1,.13),new T.MeshStandardMaterial({color:0x6b4731}))
    rail.position.y = -1.39
    scene.add(rail)
    const tiles = [0x196e79,0xfcaa28,0xda6453,0x6362b7].map(color=>{
      const tile = new T.Mesh(plate,new T.MeshPhysicalMaterial({color,roughness:.25,clearcoat:1}))
      scene.add(tile)
      return tile
    })
    const motion = matchMedia('(prefers-reduced-motion: reduce)')
    let position=0, frame: number | undefined
    function paint(t:number) {
      position=t
      const u=t*t*(3-2*t)
      tiles.forEach((tile,i)=>{
        tile.position.x=(i-1.5)*(.43+.9*u)
        tile.position.z=i*.23*(1-u)
        tile.rotation.y=(.22-.22*u)
      })
      renderer.render(scene,camera)
    }
    function resize() {
      const {clientWidth:w,clientHeight:h}=canvas
      if(!w||!h)return
      renderer.setPixelRatio(Math.min(devicePixelRatio,2))
      renderer.setSize(w,h,false)
      camera.aspect=w/h
      camera.position.set(.6,1.55,7.5).multiplyScalar(Math.max(1,1.3/camera.aspect))
      camera.lookAt(0,0,0)
      camera.updateProjectionMatrix()
      paint(position)
    }
    function stop() {
      if(frame!==undefined)cancelAnimationFrame(frame)
      frame=undefined
    }
    function settle(){stop();paint(Number(active))}
    play=()=>{
      stop()
      active=!active
      if(motion.matches){settle();return}
      const from=position, goal=Number(active), start=performance.now()
      function update(now:number){
        const u=Math.max(0,Math.min(1,(now-start)/600))
        paint(from+(goal-from)*u)
        frame=u<1?requestAnimationFrame(update):undefined
      }
      frame=requestAnimationFrame(update)
    }
    const observer=new ResizeObserver(resize)
    observer.observe(canvas)
    motion.addEventListener('change',settle)
    resize()
    return ()=>{
      stop()
      observer.disconnect()
      motion.removeEventListener('change',settle)
      plate.dispose()
      for(const tile of tiles)tile.material.dispose()
      rail.geometry.dispose()
      rail.material.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
      play=()=>{}
    }
  })
</script>

<main>
  <header>GLAZE ARCHIVE &nbsp; / &nbsp; SET 04</header>
  <h1>Tessera</h1>
  <canvas bind:this={canvas} aria-label="Four glossy ceramic tiles on a wood rail"></canvas>
  <footer>
    <button disabled={disabled} aria-pressed={active} onclick={()=>play()}>Fan out</button>
    <output>{disabled?'WebGL unavailable':active?'Tiles separated':'Stacked'}</output>
  </footer>
</main>

<style>
  :global(body){margin:0;background:#f6efe0;color:#292017}
  main{max-width:980px;padding:clamp(16px,3vw,44px);margin:auto}
  header,output{font:600 13px/1.5 monospace;letter-spacing:.08em}
  h1{margin:.22em 0;font:400 clamp(3rem,9vw,6rem)/1 Georgia,serif}
  canvas{display:block;width:100%;height:min(76vw,48svh);background:linear-gradient(#e1d7c2,#efe8d8)}
  footer{display:flex;align-items:center;gap:1rem;margin-top:1rem}
  button{font:600 16px system-ui;border:0;background:#1d554e;color:white;padding:.9em 1.4em;border-radius:30px;cursor:pointer}
  button:focus-visible{outline:3px solid #69342e;outline-offset:4px}
</style>
