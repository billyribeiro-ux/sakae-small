<script lang="ts">
  import { onMount } from 'svelte'
  import * as T from 'three'

  let screen: HTMLCanvasElement
  let expanded = $state(false)
  let unavailable = $state(false)
  let change: (next: boolean) => void = () => {}

  onMount(() => {
    const context = screen.getContext('webgl2', { alpha: true, antialias: true })
    if (!context) { unavailable = true; return }
    const renderer = new T.WebGLRenderer({ canvas: screen, context, alpha: true, antialias: true })
    const camera = new T.PerspectiveCamera(29, 1, .1, 50)
    const scene = new T.Scene()
    const group = new T.Group()
    const sun = new T.DirectionalLight(0xffedcf, 3)
    sun.position.set(4, 5, 3)
    const rim = new T.DirectionalLight(0x96d6ff, 4)
    rim.position.set(-2, -3, -2)
    scene.add(group, sun, rim, new T.HemisphereLight(0xfff9e0, 0x6982a4, 1.85))
    group.rotation.set(-.36, .23, -.69)
    const rings = [
      [1.19,.16,0x738294],[1.02,.07,0xff7936],[1.07,.21,0xe5e2d8],
      [1.09,.06,0x6b7789],[1.16,.16,0xe6e6d9],[1.04,.07,0xff7936],[1.01,.09,0x8892a6]
    ].map(([radius, tube, color]) => {
      const band = new T.Mesh(new T.TorusGeometry(radius, tube, 24, 96),
        new T.MeshStandardMaterial({color, roughness: .33, metalness: .38}))
      band.rotation.x = Math.PI / 2
      group.add(band)
      return band
    })
    const lens = new T.Mesh(new T.SphereGeometry(.95,64,32),
      new T.MeshPhongMaterial({color:0x245390, emissive:0x073844, shininess:90, specular:0xdcfaff}))
    lens.scale.y = .19
    group.add(lens)

    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    let state = 0, request: number | undefined, target = 0
    function render(p: number) {
      state = p
      rings.forEach((band, i) => { band.position.y = (i - 3) * (.365 + .37 * p) })
      lens.position.y = .25 + .33 * p
      group.rotation.z = -.69 - .24 * p
      renderer.render(scene, camera)
    }
    function resize() {
      const w = screen.clientWidth, h = screen.clientHeight
      if (!w || !h) return
      renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1))
      renderer.setSize(w,h,false)
      camera.aspect = w / h
      camera.position.z = 11.8 / Math.min(1, camera.aspect)
      camera.updateProjectionMatrix()
      render(state)
    }
    function interrupt() {
      if (request !== undefined) cancelAnimationFrame(request)
      request = undefined
    }
    change = (next) => {
      interrupt()
      expanded = next
      target = Number(next)
      if (motion.matches) { render(target); return }
      const from = state, start = performance.now()
      function step(now: number) {
        const t = Math.max(0, Math.min(1, (now - start) / 520))
        render(t === 1 ? target : from + (target - from) * (t*t*(3-2*t)))
        request = t < 1 ? requestAnimationFrame(step) : undefined
      }
      request = requestAnimationFrame(step)
    }
    function settle() { interrupt(); render(target) }
    const observer = new ResizeObserver(resize)
    observer.observe(screen)
    motion.addEventListener('change',settle)
    resize()
    return () => {
      interrupt()
      observer.disconnect()
      motion.removeEventListener('change',settle)
      for (const mesh of [...rings,lens]) { mesh.geometry.dispose(); mesh.material.dispose() }
      renderer.dispose()
      renderer.forceContextLoss()
      change = () => {}
    }
  })
</script>

<main>
  <header><strong>FIELD / OPTICS</strong><span>ASSEMBLY 07</span></header>
  <div class="spread">
    <article>
      <small>01 &nbsp; / &nbsp; OPTICAL SYSTEMS</small>
      <h1>Prism 42</h1>
      <p>A glass core suspended between seven turned rings. Separate the housing to inspect the seals.</p>
      <button disabled={unavailable} aria-pressed={expanded} onclick={() => change(!expanded)}>Separate rings</button>
      <output>{unavailable ? 'WebGL unavailable' : expanded ? 'Seven rings separated' : 'Housing assembled'}</output>
    </article>
    <figure>
      <canvas bind:this={screen} aria-label="Oblique view of seven metallic rings around a blue glass core"></canvas>
      <figcaption>42 MM &nbsp; · &nbsp; CUTAWAY</figcaption>
    </figure>
  </div>
</main>

<style>
  :global(body){margin:0;background:#111820}
  main{color:#f8f5ed;padding:clamp(18px,5vw,72px);font:16px/1.45 system-ui}
  header{display:flex;justify-content:space-between;border-bottom:1px solid #47505c;padding-bottom:18px}
  header,small,figcaption,output{font:12px/1.4 ui-monospace,monospace;letter-spacing:.08em}
  small{color:#ffa169}
  .spread{display:grid;grid-template-columns:2fr 3fr;align-items:center;gap:1rem;max-width:1300px;margin:auto}
  h1{font-size:clamp(2.6rem,7.6vw,7.5rem);letter-spacing:-.025em;word-spacing:.045em;font-weight:500;margin:.16em 0;line-height:1}
  p{color:#c0c9d1;max-width:30ch}
  button{background:#ff9353;padding:.85em 1.35em;border:0;border-radius:3px;font:600 1rem system-ui;color:#19140e;cursor:pointer}
  button:hover{background:#ffb17e}
  button:focus-visible{outline:3px solid white;outline-offset:4px}
  output{display:block;margin-top:1rem;color:#c7d3dd}
  figure{margin:0;position:relative;min-width:0;background:radial-gradient(#304054,transparent 69%)}
  canvas{width:100%;height:clamp(260px,47vw,625px);display:block}
  figcaption{position:absolute;bottom:0;right:0}
  @media(max-width:720px){.spread{grid-template-columns:1fr}figure{grid-row:1}canvas{height:min(98vw,clamp(260px,41svh,400px))}p{margin:.6rem 0 1rem}}
</style>
