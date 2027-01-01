<script lang="ts">
  import * as THREE from 'three'
  import {onMount} from 'svelte'
  let canvas: HTMLCanvasElement
  let running = $state(true)
  const plan=Array.from({length:432},(_,i)=>({r:Math.sqrt(i/432),a:i*2.39996323}))
  let ready = $state(false)
  let azimuth = $state(0)
  let redraw = () => {}

  onMount(() => {
    const motion = matchMedia('(prefers-reduced-motion: reduce)')
    let owned: WebGL2RenderingContext | undefined
    let free = () => {}
    function rebuild() {
      free()
      ready = false
      if (motion.matches) return
      const gl = canvas.getContext('webgl2', {alpha:true, antialias:true})
      if (!gl || gl.isContextLost()) return
      owned = gl
      const renderer = new THREE.WebGLRenderer({canvas,context:gl,alpha:true})
      const scene = new THREE.Scene()
      const camera = new THREE.PerspectiveCamera(38,1,.1,100)
      camera.position.set(0,1.4,7)
      camera.lookAt(0,0,0)
      const shape = new THREE.IcosahedronGeometry(.112,1)
      const surface = new THREE.MeshStandardMaterial({roughness:.39,metalness:.21})
      const reef = new THREE.InstancedMesh(shape,surface,432)
      const dummy = new THREE.Object3D()
      for (let i=0;i<reef.count;i++) {
        const a = i * 2.39996323
        const r = Math.sqrt(i/reef.count)
        dummy.position.set(2*r*Math.cos(a),.45*Math.sin(11*r+2*a),2*r*Math.sin(a))
        dummy.scale.set(.54+r,.92+1.4*r,.54+r)
        dummy.updateMatrix()
        reef.setMatrixAt(i,dummy.matrix)
        reef.setColorAt(i,new THREE.Color().setHSL(.51-.46*r,.85,.62))
      }
      reef.instanceMatrix.needsUpdate = true
      if (reef.instanceColor) reef.instanceColor.needsUpdate = true
      const key = new THREE.DirectionalLight(0xffecd7,4)
      key.position.set(2,5,3)
      scene.add(reef,key,new THREE.HemisphereLight(0xd8f6ff,0x411c34,1.1))
      let angle = 0, frame = 0, last = 0
      function render(now:number) {
        frame = 0
        if (running && last) angle += Math.min(48,now-last)*.00024
        last = now
        reef.rotation.set(.55,angle+azimuth,.17)
        renderer.render(scene,camera)
        if (running && !document.hidden) frame=requestAnimationFrame(render)
      }
      redraw = () => {
        cancelAnimationFrame(frame)
        last=0
        render(performance.now())
      }
      const resize = () => {
        const w=canvas.clientWidth,h=canvas.clientHeight
        if (!w || !h) return
        renderer.setPixelRatio(Math.min(devicePixelRatio,1.75))
        renderer.setSize(w,h,false)
        camera.aspect=w/h
        camera.position.z=7/Math.min(1,w/h)
        camera.updateProjectionMatrix()
        redraw()
      }
      const observer = new ResizeObserver(resize)
      observer.observe(canvas)
      document.addEventListener('visibilitychange',redraw)
      ready = true
      resize()
      free = () => {
        observer.disconnect()
        document.removeEventListener('visibilitychange',redraw)
        cancelAnimationFrame(frame)
        reef.dispose()
        shape.dispose()
        surface.dispose()
        renderer.dispose()
        redraw=()=>{}
        free=()=>{}
      }
    }
    const lost = (e:Event) => { e.preventDefault(); free(); ready=false }
    canvas.addEventListener('webglcontextlost',lost)
    canvas.addEventListener('webglcontextrestored',rebuild)
    motion.addEventListener('change',rebuild)
    rebuild()
    return () => {
      motion.removeEventListener('change',rebuild)
      canvas.removeEventListener('webglcontextlost',lost)
      canvas.removeEventListener('webglcontextrestored',rebuild)
      free()
      // Only this component owns the canvas. Release the renderer's internal GL allocations on final unmount.
      if (owned && !owned.isContextLost()) owned.getExtension('WEBGL_lose_context')?.loseContext()
      owned = undefined
    }
  })
</script>

<article>
  <header><span>02 / INTERTIDAL</span><span>432 POLYPS</span></header>
  <h1>Coral hour</h1>
  <div class="pool">
    <canvas bind:this={canvas} aria-label="A spiral colony in warm evening light"></canvas>
    {#if !ready}
      <svg viewBox="-230 -195 460 390" role="img" aria-label="Still illustration of the colony">
        {#each plan as {r,a}}
          <circle cx={187*r*Math.cos(a)} cy={138*r*Math.sin(a)+20*Math.sin(11*r+2*a)}
            r={5+5*r} fill={'hsl('+(184-165*r)+' 78% 65%)'} />
        {/each}
      </svg>
    {/if}
  </div>
  <footer>
    {#if ready}
      <button onclick={()=>{running=!running;redraw()}}>{running?'Pause':'Play'}</button>
      <button onclick={()=>{azimuth+=Math.PI/4;redraw()}}>Turn 45°</button>
    {:else}<span>Static view</span>{/if}
  </footer>
</article>

<style>
  article{background:radial-gradient(ellipse at 48% 55%,#53323b,#1b121c 70%);color:#ffdfce;padding:clamp(1rem,4vw,3rem);min-height:100svh;display:flex;flex-direction:column}
  header,footer{display:flex;justify-content:space-between;align-items:center;font: .78rem monospace;letter-spacing:.09em}
  h1{font:italic 400 clamp(3.4rem,10vw,8rem)/.9 Georgia,serif;margin:2rem 0 0;letter-spacing:-.055em}
  .pool{flex-grow:1;height:clamp(19rem,57svh,38rem);position:relative}
  svg,canvas{position:absolute;inset:0;width:100%;height:100%}
  button{color:inherit;border:1px solid currentColor;background:none;border-radius:4rem;min-height:46px;padding:0 1.45rem;font:1rem system-ui;cursor:pointer}
  button:focus-visible{outline:3px solid #67eccf;outline-offset:4px}
</style>
