<script lang="ts">
  const response = [81,97,84,102,123,105,91,89,101,88,89,110,128,116,108,92,95,107,93,102,131,108,107,117,144,219,207,452,388,679,702,889,715,542,496,385,453,276,303,217,191,146,128,119,96,108,134,115];
  const peak = Math.max(...response);
  let cursor = $state(response.indexOf(peak));
  let point = $derived(response[cursor]);
  function at(i:number) { return '09:' + String(i).padStart(2,'0'); }
</script>
<svelte:head><title>Beacon — Production</title></svelte:head>
<main>
  <header><b><i aria-hidden="true">◢</i> Beacon</b><span>Production / eu-west</span></header>
  <div class="heading"><h1>Service health</h1><span>Last 48 minutes</span></div>
  <section aria-label="Latency history">
    <div class="metric"><div><span>API &nbsp; / &nbsp; p95 response</span><strong>{point} <small>ms</small></strong></div>
      <div class={{warning:point>400}}>{point>400?'Above target':'Within target'}<br/>{at(cursor)} UTC</div></div>
    <div class="plot">
      <svg viewBox="0 0 960 280" preserveAspectRatio="none" role="img" aria-label="Latency climbed to 889 ms at 09:31 before returning below 400 ms">
        <defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="#ff935c"/><stop offset="1" stop-color="#ff935c" stop-opacity="0"/></linearGradient></defs>
        {#each [40,100,160,220] as y}
          <path d={'M0 '+y+'h960'} stroke={y===160?'#e88858':'#333b42'} stroke-dasharray={y===160?'4 5':'none'}/>
        {/each}
        {#each response as value,i}
          <rect x={i*20+3} y={280-.3*value} width="14" height={.3*value} fill={i===cursor?'#fff':value>400?'url(#fill)':'#83c9bf'} opacity={i===cursor?1:.87}/>
        {/each}
      </svg>
      <input aria-label="Inspect minute" aria-valuetext={at(cursor)+' UTC, '+point+' milliseconds'} type="range" min="0" max={response.length-1} bind:value={cursor}/>
    </div>
    <div class="axis"><span>09:00</span><span>09:24</span><span>09:47</span></div>
  </section>
  <h2>Incident log</h2>
  <a href="/incident"><span class="flag">P2</span><div>Queue saturation<small>Image worker &nbsp; / &nbsp; 09:25 UTC</small></div><span>Review ↗</span></a>
</main>
<style>
  :global(body){background:#101417;margin:0;color:#f2f5f6;font-family:system-ui,sans-serif}
  main{width:min(90%,68rem);margin:auto;padding-bottom:3rem}
  header,.heading,.metric,.axis,a{display:flex;align-items:center;justify-content:space-between;gap:.75rem}
  header{padding:1.35rem 0;border-bottom:1px solid #394046}
  b{font-size:1.35rem;letter-spacing:-.04em}i{color:#ff965e}
  span,small,.metric{font: .9rem/1.5 ui-monospace,monospace;color:#bdc7cc}
  h1{font-size:clamp(2rem,4vw,3.8rem);letter-spacing:-.055em;margin:.65em 0}
  section{background:#1a2024;border:1px solid #394046;padding:clamp(.8rem,3vw,2rem);border-radius:.7rem}
  strong{display:block;font:500 3rem/1.3 system-ui,sans-serif;letter-spacing:-.04em;font-variant-numeric:tabular-nums;color:#fff}
  small{display:block}strong small{display:inline;font-size:1.35rem}
  .metric div+div{text-align:right;color:#8fd6c2}
  .metric div.warning,.flag{color:#ffac80}
  svg{display:block;width:100%;height:clamp(9rem,32vh,18rem)}
  input{display:block;accent-color:#ff985b;cursor:ew-resize;width:100%;height:44px;margin:0}
  :focus-visible{outline:3px solid #ffac80;outline-offset:3px}
  h2{font-weight:500;letter-spacing:-.04em}
  a{border-block:1px solid #394046;padding:1.15rem 0;color:inherit;text-decoration:none}
  a div{flex:1;font-weight:600}a:hover{background:#1a2024}
  .flag{padding:.18rem .45rem;background:#432718;border-radius:.35rem}
  @media(max-width:600px){
    .heading{display:block;margin-bottom:1.1rem}h1{margin-bottom:.1em}
    span,small,.metric{font-size:.75rem}strong{font-size:2rem}
    .metric{align-items:flex-start;flex-wrap:wrap}.metric div+div{text-align:left}
    header span{max-width:10ch;text-align:right}
  }
</style>
