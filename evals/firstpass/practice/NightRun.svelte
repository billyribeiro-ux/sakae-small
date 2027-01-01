<script lang="ts">
  import { onMount } from 'svelte'
  const line = 'M56 360L94 280L78 214L160 188Q193 177 203 207L207 219L250 205L293 191L297 203Q307 233 340 222L422 196L406 130L444 50'
  const legs = [
    { place:'Jetty', km:0, time:'20.30', text:'Collect a reflective band at the end of the pier. The pack leaves together.' },
    { place:'Foundry', km:3, time:'20.50', text:'Follow the towpath between the old mills. Water and a shorter return route are available here.' },
    { place:'Beacon', km:6, time:'21.10', text:'Climb the last flight of steps. Regroup below the signal tower for the walk back.' }
  ]
  let article: HTMLElement
  let route: SVGPathElement
  let progress = $state(0)
  let marker = $state({ x:56, y:360 })
  let reduced = $state(false)

  onMount(() => {
    const motion = matchMedia('(prefers-reduced-motion: reduce)')
    const length = route.getTotalLength()
    let request = 0
    function sync() {
      request=0
      const box=article.getBoundingClientRect()
      const range=Math.max(1,box.height-innerHeight)
      progress=Math.max(0,Math.min(1,-box.top/range))
      reduced=motion.matches
      const pt=route.getPointAtLength(progress*length)
      marker={x:pt.x,y:pt.y}
    }
    function queue() {
      if (!request) request=requestAnimationFrame(sync)
    }
    const observer=new ResizeObserver(queue)
    observer.observe(article)
    window.addEventListener('scroll',queue,{passive:true})
    window.addEventListener('resize',queue)
    motion.addEventListener('change',queue)
    sync()
    return () => {
      observer.disconnect()
      window.removeEventListener('scroll',queue)
      window.removeEventListener('resize',queue)
      motion.removeEventListener('change',queue)
      cancelAnimationFrame(request)
    }
  })
</script>

<article bind:this={article}>
  <div class="poster">
    <header><span>DOCK CLUB</span><span>06 KM / WED</span></header>
    <h1>Night run</h1>
    <svg viewBox="0 0 500 411" role="img" aria-label="A route from the jetty through the foundry to the beacon">
      <defs>
        <pattern id="streets" width="66" height="54" patternUnits="userSpaceOnUse" patternTransform="rotate(-18)">
          <path fill="#263247" d="M0 0h42v26H0zM46 0h18v39H46zM0 29h42v21H0zM46 42h18v8H46z"/>
        </pattern>
      </defs>
      <rect width="500" height="411" fill="url(#streets)"/>
      <path d="M-30 175C126 326 255 65 323 114S347 392 546 299" stroke="#0e1420" stroke-width="50" fill="none"/>
      {#each [0,1,2,3] as n}
        <path d="M-30 164C126 315 255 54 323 103S347 381 546 288" transform={'translate(0 '+(n*7)+')'} stroke="#384965" fill="none"/>
      {/each}
      <path bind:this={route} pathLength="1" id="course" d={line}
        stroke="#e4eae3" fill="none" stroke-width="4" stroke-linejoin="round"/>
      <path pathLength="1" d={line} class="trace" stroke-dashoffset={reduced ? 0 : 1-progress}/>
      {#each [[56,360,'01'],[250,205,'02'],[444,50,'03']] as point}
        <circle cx={point[0]} cy={point[1]} r="10" fill="#0e1420" stroke="#d8ff51" stroke-width="4"/>
        <text x={point[0]} y={Number(point[1])+33} fill="white" font-size="18" text-anchor="middle">{point[2]}</text>
      {/each}
      {#if !reduced}
        <circle r="17" stroke="#d8ff51" stroke-width="2" fill="#d8ff513d" cx={marker.x} cy={marker.y}/>
        <circle r="6" fill="#d8ff51" cx={marker.x} cy={marker.y}/>
      {/if}
    </svg>
    <nav aria-label="Meet points">
      {#each legs as stop,i}
        <a href={'#stop-'+i}>0{i+1} {stop.place}</a>
      {/each}
    </nav>
  </div>
  <div class="notes">
    {#each legs as stop,i}
      <section id={'stop-'+i} tabindex="-1">
        <div>
          <div class="tag"><span>{stop.time}</span><span>{stop.km} km</span></div>
          <h2>{stop.place}</h2>
          <p>{stop.text}</p>
        </div>
      </section>
    {/each}
  </div>
</article>

<style>
  article {color:#f2f3e9;background:#0e1420;display:grid;grid-template-columns:55% 45%;font:16px/1.45 system-ui}
  .poster {position:sticky;top:0;height:100svh;box-sizing:border-box;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;padding:4svh 4vw 2svh;border-right:1px solid #3f5066;background:#0e1420}
  header,nav,.tag {display:flex;justify-content:space-between;gap:8px;font:600 .8rem/1.35 ui-monospace,monospace;text-transform:uppercase;letter-spacing:.045em}
  h1,h2 {letter-spacing:-.052em;line-height:.95;margin:.26em 0}
  h1 {font-size:clamp(3rem,8.5vw,14svh);color:#d8ff51;text-transform:uppercase;font-weight:900;white-space:nowrap}
  svg {width:100%;height:100%;min-height:0}
  .trace {stroke:#d8ff51;stroke-width:8;fill:none;stroke-dasharray:1 1}
  nav {flex-wrap:wrap;margin-top:8px}
  a {color:#f2f3e9;display:grid;align-items:center;min-height:44px;text-underline-offset:5px}
  a:hover {color:#d8ff51}
  :focus-visible {outline:3px solid #d8ff51;outline-offset:2px}
  section {display:grid;align-content:center;padding:6vw;min-height:100svh;box-sizing:border-box}
  section:focus-visible {outline-offset:-5px}
  .tag {color:#d8ff51;padding:12px 0;border-top:1px solid}
  h2 {font-size:clamp(2.8rem,6.3vw,7rem)}
  p {font-size:clamp(1rem,1.6vw,1.45rem);max-width:28ch}
  @media(max-width:760px) {
    article {display:block}
    .poster {height:54svh;padding:14px 5vw 0;border:0;border-bottom:1px solid #3f5066;z-index:1}
    h1 {font-size:clamp(2.6rem,13vw,8svh)}
    nav,header {font-size:.68rem}
    section {min-height:68svh;scroll-margin-top:54svh;align-content:start;padding:6svh 6vw}
    section:last-child {min-height:46svh}
  }
  @media(max-height:460px) {
    .poster {position:relative;height:auto}
    svg {height:250px}
    section {scroll-margin-top:0}
  }
  @media(prefers-reduced-motion:reduce) {
    .trace {stroke-dasharray:none}
  }
</style>
