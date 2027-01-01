<script lang="ts">
  import { onMount } from 'svelte'

  let reading = $state(false)
  let progress = $state(0)
  let guide: HTMLElement
  const marks = Array.from({ length: 22 }, (_, i) => ({
    x: 55 + (i * 229) % 650, y: 395 + (i * 83) % 114, width: 12 + (i * 61) % 78
  }))

  onMount(() => {
    const motion = window.matchMedia('(prefers-reduced-motion: reduce)')
    function track() {
      const rect = guide.getBoundingClientRect()
      const span = Math.max(1, rect.height - window.innerHeight)
      const p = Math.min(1, Math.max(0, -rect.top / span))
      progress = motion.matches ? Math.round(p * 2) / 2 : p
    }
    track()
    const controller = new AbortController()
    const options = { signal: controller.signal, passive: true }
    window.addEventListener('resize', track, options)
    window.addEventListener('scroll', track, options)
    motion.addEventListener('change', track, options)
    return () => controller.abort()
  })
</script>

<main bind:this={guide}>
  <section>
    <header><strong>THE WATERSHED</strong><span>FIELD STUDY &nbsp; 03</span></header>
    <div class="plate">
      <article>
        <small>01 — 03 &nbsp; / &nbsp; HYDROLOGY</small>
        <h1>Low water</h1>
        <p>Follow the falling river. As the channel narrows, the old floodplain emerges.</p>
        <button aria-expanded={reading} onclick={() => reading = !reading}>Read the key <span aria-hidden="true">{reading ? '−' : '+'}</span></button>
        <div class="key">{#if reading}Ochre marks the floodplain{/if}</div>
      </article>
      <figure>
        <svg viewBox="0 0 800 540" role="img" aria-label="Red sun over layered hills and a receding blue river">
          <rect width="800" height="540" fill="#f6dfae"/>
          <circle cx={572-60*progress} cy={118+113*progress} r="83" fill="#e94929"/>
          <g transform={'translate('+(-44*progress)+' 0)'}>
            <path fill="#df996b" d="M0 168 152 96 258 186 372 148 590 255 713 144 861 222 V411 H0Z"/>
            <path fill="#526d68" d="M0 278 Q160 217 249 243 T465 230 L650 305 852 214 V405 H0Z"/>
          </g>
          <path fill="#153b3a" d="M0 149 200 257 391 307 530 290 660 241 800 225 V375 H0Z"/>
          <path fill="#d18736" d="M0 325 H800 V540 H0Z"/>
          <g fill="none" stroke="#482c24" opacity=".55">
            {#each Array(12) as _, i}
              <path d={'M-16 '+(342+i*16)+' q270 -22 457 1 t394 1'} />
            {/each}
          </g>
          <g transform={'translate(400 0) scale('+(1.52-progress)+' 1) translate(-400 0)'}>
            <path fill="#125e78" d="M316 325 C621 370 246 413 96 544 H578 C402 424 702 351 465 325Z"/>
            <path fill="#559997" d="M386 325 C620 376 270 426 215 540 H360 C318 443 679 359 409 325Z"/>
            <path fill="#f8d493" d="M454 333 Q571 368 394 453 Q594 365 454 333"/>
          </g>
          <g stroke="#fff0b2" stroke-width="3">
            {#each marks as m}
              <path d={'M'+m.x+' '+m.y+' h'+m.width}/>
            {/each}
          </g>
          <path fill="#112f33" d="M0 444 184 541 H0Z M800 378 701 449 644 541 H800Z"/>
        </svg>
        <figcaption><span>{['High flow','Falling water','Dry season'][Math.round(progress*2)]}</span><span>River cross section</span></figcaption>
      </figure>
    </div>
    <footer><span>Scroll to explore ↓</span><progress value={progress} max="1" aria-label="River study progress"></progress></footer>
  </section>
</main>

<style>
  :global(body){margin:0;background:#f9f3e3;color:#153b3a}
  main{height:320vh;font:16px/1.4 system-ui}
  section{position:sticky;top:0;box-sizing:border-box;height:100svh;display:grid;grid-template-rows:auto 1fr auto;padding:clamp(14px,3vw,46px)}
  header,footer,figcaption{display:flex;justify-content:space-between;align-items:center;gap:.4em}
  header,small,figcaption{font:12px/1.4 ui-monospace,monospace;letter-spacing:.05em}
  header{padding-bottom:16px;border-bottom:1px solid}
  .plate{display:grid;grid-template-columns:2fr 3fr;gap:4vw;align-items:center}
  figure{margin:0;min-width:0}
  svg{display:block;width:100%;max-height:62svh}
  figcaption{margin-top:10px;text-transform:uppercase}
  h1{margin:.15em 0 .25em;font:normal clamp(3.3rem,8vw,9rem)/.94 Georgia,serif;letter-spacing:-.025em;word-spacing:.045em}
  p{max-width:33ch}
  button{background:#153b3a;color:#fff5e5;display:inline-flex;align-items:center;gap:2rem;border:none;padding:.8rem 1.2rem;font:inherit;cursor:pointer}
  button:focus-visible{outline:3px solid #ad3414;outline-offset:4px}
  .key{min-height:1.5em;margin-top:.7em;font-size:.9rem}
  progress{accent-color:#153b3a;width:44%;height:9px}
  @media(max-width:700px){.plate{grid-template-columns:1fr;align-content:center}figure{grid-row:1}svg{max-height:36svh}p{margin:.65em 0 1em}}
  @media(max-height:620px){section{padding:10px}.plate{grid-template-columns:1fr 1fr;gap:10px}small,figcaption,p{display:none}figure{grid-column:2;grid-row:1}article{grid-column:1;grid-row:1}h1{font-size:2.1rem}button{gap:.3em;padding:.6rem}}
</style>
