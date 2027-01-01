<script lang="ts">
  import { onMount } from 'svelte'

  const plates = ['Ebb', 'Slack', 'Flood']
  let strip: HTMLElement
  let phase = $state(0)
  let reduce = $state(true)
  const index = $derived(Math.round(phase * 2))
  const height = $derived(Math.round(40 + 380 * phase))
  const travel = () => Math.max(1, strip.offsetHeight - window.innerHeight)
  function seek(to: number) {
    if (innerHeight <= 540) { phase = to/2; return }
    const top = scrollY + strip.getBoundingClientRect().top + to * travel() / 2
    window.scrollTo({top, behavior: reduce ? 'instant' : 'smooth'})
  }
  onMount(() => {
    const pref = matchMedia('(prefers-reduced-motion: reduce)')
    let pending = 0
    function read() {
      pending = 0
      if (innerHeight <= 540) return
      const t = Math.max(0, Math.min(1, -strip.getBoundingClientRect().top / travel()))
      phase = reduce ? Math.round(2*t)/2 : t
    }
    function queue() { pending ||= requestAnimationFrame(read) }
    function sync() { reduce = pref.matches; queue() }
    sync()
    pref.addEventListener('change', sync)
    window.addEventListener('scroll', queue, {passive:true})
    window.addEventListener('resize', queue)
    return () => {
      cancelAnimationFrame(pending)
      pref.removeEventListener('change', sync)
      window.removeEventListener('scroll', queue)
      window.removeEventListener('resize', queue)
    }
  })
</script>

<section bind:this={strip} aria-label="Tide print series">
  <article data-phase={phase}>
    <header><b>Studio Rivage</b><span>SCREEN PRINTS &nbsp; / &nbsp; 03</span></header>
    <div class="plate">
      <div class="type">
        <small>№ 0{index+1} &nbsp; {plates[index]} tide</small>
        <h1>Estuary</h1>
        <p>An almanac of water<br/>on the Breton coast.</p>
      </div>
      <svg preserveAspectRatio="xMidYMid slice" viewBox="0 0 600 580" role="img" aria-label="Vermilion sun rising through shifting indigo tide lines">
        <rect width="600" height="580" fill="#ff592e"/>
        <circle cx={355-128*phase} cy={232-65*phase} r="139" fill="#ffeabf"/>
        {#each Array(43) as _, i}
          {const y = $derived(166 + 12*i - phase*61)}
          {const curl = $derived(Math.sin(i*.138+phase*4)*98)}
          <path d={`M -15 `+y+` C180 `+(y+curl-165)+` 280 `+(y+194-curl)+` 620 `+(y-29)+` v`+(2+i*.24)+` C280 `+(y+199-curl+i*.21)+` 180 `+(y+curl-160+i*.2)+` -15 `+(y+4+i*.18)+`Z`} fill="#19277b"/>
        {/each}
      </svg>
      <div class="stamp"><strong>{(height/100).toFixed(2)}</strong> M</div>
    </div>
    <footer>
      <span>47° 51′ N &nbsp; / &nbsp; 04° 21′ W</span>
      <div role="group" aria-label="Choose a tide">
        {#each plates as name,i}
          <button aria-pressed={i===index} onclick={()=>seek(i)}>{name}</button>
        {/each}
      </div>
    </footer>
  </article>
</section>

<style>
  section {height:260vh;background:#fff0cf;color:#19277b}
  article {position:sticky;top:0;min-height:100svh;display:grid;grid-template-rows:auto 1fr auto;padding:0 5vw;font:600 clamp(11px,1vw,16px)/1.2 'Courier New',monospace}
  header,footer {display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:16px 0}
  header {border-bottom:2px solid}
  header b {font:900 clamp(20px,2.3vw,46px)/1 Arial;letter-spacing:-.07em}
  footer {border-top:2px solid}
  .plate {display:grid;grid-template-columns:42% 1fr;align-items:center;position:relative;padding:4vh 0}
  .type {position:relative;z-index:1;isolation:isolate}
  h1 {font:italic 400 16vw/.94 Georgia,serif;letter-spacing:-.072em;paint-order:stroke fill;-webkit-text-stroke:.035em #fff0cf;margin:.08em 0 .22em -.05em}
  small {text-transform:uppercase;font-size:1em;letter-spacing:.09em}
  p {font:400 clamp(21px,2.6vw,52px)/1.04 Georgia,serif;letter-spacing:-.04em;margin:0}
  svg {display:block;width:100%;height:min(63vh,54vw);background:#ff592e;overflow:hidden}
  .stamp {position:absolute;right:1vw;top:calc(50% - min(31.5vh,27vw) + 1vw);color:#181837}
  strong {font-size:1.45em}
  button {background:none;color:inherit;border:0;cursor:pointer;font:inherit;padding:0 1.2em;min-height:44px}
  button[aria-pressed=true] {background:#19277b;color:#fff0cf}
  button:focus-visible {outline:3px solid #a62b08;outline-offset:3px}
  @media(max-aspect-ratio:1/1) {
    .plate {grid-template-columns:1fr;padding:3vh 0;align-content:center}
    h1 {font-size:25vw;margin:0 0 -.13em}
    svg {height:auto;max-height:47vh}
    p {display:none}
    .stamp {inset:auto 0 .45em auto}
    footer {justify-content:center}
  }
  @media(max-height:540px){article {position:relative}section {height:auto}.plate{padding:12px 0}svg{height:48vh}}
</style>
