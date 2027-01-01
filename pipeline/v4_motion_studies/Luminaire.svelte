<script lang="ts">
  import { onMount } from 'svelte'
  import * as T from 'three'

  let surface: HTMLCanvasElement
  let live = $state(false)
  let open = $state(26)
  let aim = (_angle: number) => {}
  function move(value: number) {
    open = value
    aim(value)
  }

  onMount(() => {
    const context = surface.getContext('webgl2', {antialias:true,alpha:true})
    if (!context) return
    const renderer = new T.WebGLRenderer({canvas:surface,context,antialias:true,alpha:true})
    const scene = new T.Scene()
    const camera = new T.PerspectiveCamera(34,1,.1,50)
    camera.position.set(0,1.32,6.4)
    camera.lookAt(0,0,0)
    const paper = new T.MeshStandardMaterial({color:0xffb973,roughness:.77,side:T.DoubleSide})
    const enamel = new T.MeshStandardMaterial({color:0x6f5143,metalness:.56,roughness:.34})
    const bulb = new T.MeshBasicMaterial({color:0xfff3be})
    const shell = new T.SphereGeometry(1,32,22)
    const ring = new T.CylinderGeometry(.53,.61,.13,64)
    const rod = new T.CylinderGeometry(.043,.043,1.68,24)
    const shade = new T.Group()
    scene.add(shade)
    const rim = new T.Mesh(ring,enamel)
    rim.position.y = -1.34
    const stem = new T.Mesh(rod,enamel)
    stem.position.y = -.46
    const core = new T.Mesh(shell,bulb)
    core.scale.set(.53,.74,.53)
    core.position.y = .35
    scene.add(rim,stem,core)
    const ribs = Array.from({length:38}, (_,i) => {
      const hinge = new T.Group()
      hinge.rotation.y = i * 2*Math.PI/38
      const fin = new T.Mesh(shell,paper)
      fin.scale.set(.46,1.04,.026)
      hinge.add(fin)
      shade.add(hinge)
      return fin
    })
    const lamp = new T.PointLight(0xffcc7a,6,4)
    lamp.position.y=.4
    const key = new T.DirectionalLight(0xfff3df,3.2)
    key.position.set(-3,4,1)
    const edge = new T.DirectionalLight(0xffbf86,4)
    edge.position.set(3,1,-3)
    scene.add(lamp,key,edge,new T.HemisphereLight(0xfffaff,0xd3773e,.83))
    const mq = matchMedia('(prefers-reduced-motion: reduce)')
    let frame = 0, angle = open, last = 0, suspended = false
    function render() {
      const t = angle/90
      shade.rotation.y = t*.72
      for (const [i,fin] of ribs.entries()) {
        fin.position.set(.63+.26*t,.36+.066*Math.sin(i*6*Math.PI/38),0)
        fin.rotation.z = -.05 - .58*t
        fin.rotation.y = .18 + .77*t
      }
      renderer.render(scene,camera)
      surface.dataset.angle=angle.toFixed(2)
    }
    function tick(now:number) {
      frame = 0
      const dt = Math.max(0,Math.min(64,now-last))
      last=now
      angle += (open-angle) * (1-Math.exp(-dt/108))
      if (Math.abs(angle-open) < .04) angle=open
      else frame=requestAnimationFrame(tick)
      render()
    }
    aim = target => {
      cancelAnimationFrame(frame)
      if (suspended) return
      if (mq.matches) { angle=target; render(); return }
      last=performance.now()
      frame=requestAnimationFrame(tick)
    }
    function preference() { aim(open) }
    function resize() {
      const w=surface.clientWidth,h=surface.clientHeight
      if (suspended || !w || !h) return
      camera.aspect=w/h
      camera.zoom=Math.min(1.07, camera.aspect*1.16)
      camera.updateProjectionMatrix()
      camera.updateMatrixWorld()
      const foot = new T.Vector3(0,-1.395,0).project(camera)
      surface.parentElement?.style.setProperty('--pool', (50-50*foot.y)+'%')
      renderer.setPixelRatio(Math.min(2,devicePixelRatio))
      renderer.setSize(w,h,false)
      render()
    }
    function lost(event:Event) {
      event.preventDefault()
      suspended=true
      live=false
      cancelAnimationFrame(frame)
    }
    function restored() { suspended=false; angle=open; resize(); live=true }
    const observer=new ResizeObserver(resize)
    observer.observe(surface)
    surface.addEventListener('webglcontextlost',lost)
    surface.addEventListener('webglcontextrestored',restored)
    mq.addEventListener('change',preference)
    resize()
    live=true
    return () => {
      cancelAnimationFrame(frame)
      observer.disconnect()
      mq.removeEventListener('change',preference)
      surface.removeEventListener('webglcontextlost',lost)
      surface.removeEventListener('webglcontextrestored',restored)
      aim=()=>{}
      for (const resource of [paper,enamel,bulb,shell,ring,rod]) resource.dispose()
      renderer.dispose()
      renderer.forceContextLoss()
    }
  })
</script>

<section>
  <header><b>H A L O</b><span>LIGHTING &nbsp; / &nbsp; 01</span></header>
  <div class="copy"><small>TABLE LAMP</small><h1>Petal</h1><p>Thirty-eight leaves.<br/>One pool of light.</p></div>
  <figure aria-label="Sculptural lamp with adjustable amber fins">
    <canvas class={{hidden:!live}} bind:this={surface} aria-hidden="true"></canvas>
    {#if !live}
      <svg viewBox="0 0 400 400" aria-label="Lamp elevation">
        <path d="M200 130V330M145 330h110" fill="none" stroke="#98795d" stroke-width="10"/>
        {#each Array(38) as _,i}
          {const x = $derived(Math.cos(i*2*Math.PI/38))}
          <ellipse cx={200+x*(65+open*.35)} cy="153" rx="29" ry="102" transform={`rotate(`+(-open*x*.42)+` `+(200+x*(65+open*.35))+` 153)`} fill="#ffb762" stroke="#824329"/>
        {/each}
      </svg>
    {/if}
  </figure>
  <footer>
    <div>Folded paper<br/>Burnished brass</div>
    <label>Aperture <output>{open}°</output>
      <input type="range" min="0" max="90" value={open} oninput={e=>move(e.currentTarget.valueAsNumber)}/>
    </label>
  </footer>
</section>

<style>
  section {position:relative;isolation:isolate;background:radial-gradient(ellipse at 62% 47%,#683c27,#2b1c19 40%,#151313 77%);min-height:100svh;display:grid;align-content:space-between;padding:4vh 5vw;font:500 15px/1.32 Arial;color:#ffeedd}
  header,footer {display:flex;justify-content:space-between;align-items:center;gap:14px}
  header {font-size:12px;letter-spacing:.12em}
  b {font-size:22px;letter-spacing:.23em}
  small {font:12px monospace;letter-spacing:.19em}
  h1 {font:400 13vw/.92 'Times New Roman',serif;letter-spacing:-.055em;margin:.08em 0 .18em -.035em}
  p {font-size:clamp(16px,1.65vw,32px);margin:0;color:#ebc8a6}
  figure {margin:0;position:absolute;inset:4% 2% 7% 26%;z-index:-1;background:radial-gradient(ellipse 33% 5% at 50% var(--pool,86%),#c26c3980,transparent)}
  canvas,svg {width:100%;height:100%;display:block}
  .hidden {display:none}
  label {width:clamp(155px,26vw,480px);border-top:1px solid #ad8467;padding-top:12px}
  output {float:right;font-variant-numeric:tabular-nums}
  input {display:block;width:100%;margin:0;height:44px;cursor:ew-resize;accent-color:#ffba7c}
  input:focus-visible {outline:2px solid #ffd79c}
  @media(max-aspect-ratio:1/1) {
    section {background:radial-gradient(ellipse at 50% 53%,#683c27,#151313 73%);font-size:13px;grid-template-rows:auto auto 1fr auto;row-gap:2vh}
    figure {position:relative;inset:auto;min-height:46svh;grid-row:3}
    canvas,svg {position:absolute;inset:0}
    h1 {font-size:21vw;margin:0}
    .copy {display:flex;align-items:center;justify-content:space-between}
    small {display:none}p {font-size:13px}
  }
</style>
