<script lang="ts">
  import { onMount } from 'svelte'
  import * as THREE from 'three'

  const glazes = [
    { name: 'Lapis', hex: '#234aa1' },
    { name: 'Iron', hex: '#ae4028' },
    { name: 'Moss', hex: '#48613f' }
  ]
  let canvas: HTMLCanvasElement
  let selected = $state(0)
  let angle = $state(20)
  let available = $state(false)
  let update = $state<((hex: string, view: number) => void) | undefined>()
  $effect(() => update?.(glazes[selected].hex, angle))

  // A continuous profile runs up the exterior and down the hollow inside.
  function vessel() {
    const points: THREE.Vector2[] = []
    const curve = new THREE.SplineCurve([
      [0.02,-1.25],[0.65,-1.25],[0.74,-1.17],[0.96,-0.28],
      [1.01,0.29],[0.88,0.61],[0.42,1.05],[0.39,1.29],
      [0.35,1.31],[0.32,1.27],[0.35,1.04],[0.80,0.56],
      [0.88,0.26],[0.84,-0.28],[0.60,-1.12],[0.02,-1.12]
    ].map(([x,y]) => new THREE.Vector2(x,y)))
    for (let i=0; i<=150; i++) points.push(curve.getPoint(i / 150))
    const geometry = new THREE.LatheGeometry(points, 448)
    const positions = geometry.getAttribute('position')
    for (let i=0; i<positions.count; i++) {
      const x=positions.getX(i), y=positions.getY(i), z=positions.getZ(i)
      const fade = THREE.MathUtils.smoothstep(y,-1.24,-0.5)
        * (1-THREE.MathUtils.smoothstep(y,0.63,1.28))
      const radius = 1 + fade * 0.063 * Math.cos(28 * (Math.atan2(x,z) - 0.34*y))
      positions.setXYZ(i,x*radius,y,z*radius)
    }
    geometry.computeVertexNormals()
    // Join the duplicated UV seam so a moving highlight cannot expose it.
    const normals = geometry.getAttribute('normal')
    const last = normals.count - points.length
    for (let i=0; i<points.length; i++) {
      const a = new THREE.Vector3().fromBufferAttribute(normals,i)
      const b = new THREE.Vector3().fromBufferAttribute(normals,last+i)
      a.add(b).normalize()
      normals.setXYZ(i,a.x,a.y,a.z)
      normals.setXYZ(last+i,a.x,a.y,a.z)
    }
    return geometry
  }

  onMount(() => {
    const context = canvas.getContext('webgl2', { antialias:true, alpha:true })
    if (!context) return
    const renderer = new THREE.WebGLRenderer({ canvas, context, alpha:true, antialias:true })
    const scene = new THREE.Scene()
    const camera = new THREE.PerspectiveCamera(32,1,0.1,30)
    const clay = new THREE.MeshPhysicalMaterial({
      color:glazes[selected].hex, roughness:0.37, clearcoat:0.27,
      clearcoatRoughness:0.32, side:THREE.DoubleSide
    })
    const body = new THREE.Mesh(vessel(), clay)
    scene.add(body,new THREE.HemisphereLight(0xfffdf6,0xbbad9d,1.55))
    const key = new THREE.DirectionalLight(0xfff6ef,3.1)
    key.position.set(-4,6,3)
    const rim = new THREE.DirectionalLight(0xd4e7ff,3)
    rim.position.set(3,1,-2)
    scene.add(key,rim)
    const motion = matchMedia('(prefers-reduced-motion: reduce)')
    const goal = clay.color.clone()
    const start = goal.clone()
    let handle=0, began=0
    function draw() { renderer.render(scene,camera) }
    function finish() {
      cancelAnimationFrame(handle)
      clay.color.copy(goal)
      draw()
    }
    function tick(now: number) {
      const progress = THREE.MathUtils.clamp((now-began)/420,0,1)
      clay.color.lerpColors(start,goal,1-(1-progress)**3)
      draw()
      if (progress<1) handle=requestAnimationFrame(tick)
    }
    update = (hex,view) => {
      body.rotation.y = THREE.MathUtils.degToRad(view)
      if (goal.getHexString()===hex.slice(1)) { draw(); return }
      cancelAnimationFrame(handle)
      goal.set(hex)
      if (motion.matches) return finish()
      start.copy(clay.color)
      began=performance.now()
      handle=requestAnimationFrame(tick)
    }
    function resize() {
      const w=canvas.clientWidth, h=canvas.clientHeight
      if (!w || !h) return
      renderer.setPixelRatio(Math.min(devicePixelRatio,2))
      renderer.setSize(w,h,false)
      camera.aspect=w/h
      camera.position.set(0,1.7,Math.max(5.45,4.35/camera.aspect))
      camera.lookAt(0,0,0)
      camera.updateProjectionMatrix()
      draw()
    }
    const observer=new ResizeObserver(resize)
    observer.observe(canvas)
    motion.addEventListener('change',finish)
    resize()
    available=true
    return () => {
      cancelAnimationFrame(handle)
      motion.removeEventListener('change',finish)
      observer.disconnect()
      body.geometry.dispose()
      clay.dispose()
      renderer.dispose()
      update=undefined
    }
  })
</script>

<article style:--ink={glazes[selected].hex}>
  <header><b>FORMA</b><span>Studio archive &nbsp; / &nbsp; 04</span></header>
  <div class="spread">
    <div class="art">
      <div class="shadow"></div>
      <canvas bind:this={canvas} aria-label="Hollow vessel with spiralling flutes"></canvas>
      {#if !available}
        <svg aria-label="Vessel silhouette" role="img" viewBox="-140 -150 280 300">
          <path fill="currentColor" d="M-38-125H38Q31-91 68-70C129-31 91 47 72 125H-72C-91 47-129-31-68-70Q-31-91-38-125"/>
          <ellipse rx="38" ry="8" cy="-125" fill="#171921"/>
        </svg>
      {/if}
    </div>
    <section>
      <p class="no">04. &nbsp; Thrown stoneware</p>
      <h1>Volute</h1>
      <p>Twenty-eight flutes turn across the shoulder of a wheel-thrown form. Each ridge catches the light at a different angle.</p>
      <fieldset>
        <legend>Glaze</legend>
        {#each glazes as glaze,i}
          <label class="swatch" style:--glaze={glaze.hex}>
            <input type="radio" name="glaze" bind:group={selected} value={i}/>{glaze.name}
          </label>
        {/each}
      </fieldset>
      {#if available}
        <label class="turn">Turntable <output>{angle}°</output>
          <input aria-label="Turntable angle" type="range" min="0" max="360" bind:value={angle}/>
        </label>
      {/if}
    </section>
  </div>
  <footer><span>H 28 cm &nbsp; / &nbsp; Ø 21 cm</span><span>Hand finished</span></footer>
</article>

<style>
  article {background:#f1eee6;color:#22221f;min-height:100svh;box-sizing:border-box;display:grid;grid-template-rows:auto 1fr auto;padding:0 5vw;font:16px/1.5 system-ui}
  header,footer,.no,legend,.turn {font:600 .75rem/1.4 ui-monospace,monospace;letter-spacing:.07em;text-transform:uppercase}
  header,footer {display:flex;align-items:center;justify-content:space-between;gap:10px;padding:20px 0}
  header {border-bottom:1px solid #aca99d}
  header b {font:900 1.6rem/.9 system-ui;letter-spacing:-.07em}
  footer {border-top:1px solid #aca99d}
  .spread {display:grid;grid-template-columns:55% 1fr;gap:4vw;align-items:center}
  .art {height:clamp(420px,72svh,760px);position:relative;color:var(--ink)}
  canvas,svg {position:absolute;inset:0;width:100%;height:100%}
  .shadow {position:absolute;bottom:0;left:30%;width:51%;height:14%;background:radial-gradient(ellipse,#30261957,transparent 70%);transform:rotate(-6deg)}
  section {max-width:25rem;padding:36px 0}
  h1 {font:normal clamp(4rem,9.3vw,10rem)/1 Georgia,serif;margin:18px 0 24px -.05em;letter-spacing:-.08em;color:var(--ink)}
  fieldset {margin:28px 0 18px;padding:8px 0 0;border:0;display:flex;flex-wrap:wrap;gap:4px 16px}
  legend {padding:0}
  .swatch {font-size:.9rem;display:inline-flex;align-items:center;gap:8px;cursor:pointer;min-height:44px}
  input[type=radio] {appearance:none;background:var(--glaze);width:23px;height:23px;border-radius:50%;margin:4px;cursor:pointer}
  input:checked {outline:1.5px solid;outline-offset:3px}
  input:focus-visible {outline:3px dashed #171921;outline-offset:4px}
  .turn {display:grid;grid-template-columns:1fr auto;gap:4px;border-top:1px solid #aca99d;padding-top:20px}
  input[type=range] {grid-column:1/-1;width:100%;height:36px;margin:0;accent-color:var(--ink)}
  @media(max-width:740px){
    .spread {display:block}
    .art {height:clamp(260px,39svh,380px)}
    section {padding:8px 0 24px;margin:auto}
    h1 {margin:4px 0 8px}
    header,footer {font-size:.64rem}
    p {margin:10px 0}
    fieldset {margin:16px 0}
  }
</style>
