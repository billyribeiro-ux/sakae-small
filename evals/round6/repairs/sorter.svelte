<script lang="ts">
  const stock=[{name:'Coarse',count:16,pitch:16},{name:'Fine',count:27,pitch:5},{name:'Grain',count:38,pitch:9}];
  let active=$state(stock[0]);
</script>
<main>
  <h1>Film Rack</h1>
  <div class="pattern" style:--pitch={active.pitch+'px'} aria-hidden="true"></div>
  <section aria-label="Stock">
    {#each stock as item (item.name)}
      <button aria-pressed={active.name===item.name} onclick={()=>active=item}>{item.name}</button>
    {/each}
  </section>
  <output>{active.name} {active.count}</output>
</main>
<style>
  main{background:#f3efdf;color:#21201d;max-width:48rem;margin:auto;padding:clamp(16px,4vw,56px)}
  h1{margin:0 0 .4em;font:800 clamp(2.75rem,9vw,6rem)/1 system-ui;letter-spacing:-.07em}
  .pattern{height:clamp(160px,32vw,310px);background:radial-gradient(circle,#231e1b 28%,transparent 30%) 0 0/var(--pitch) var(--pitch),linear-gradient(147deg,#df451f 42%,#ffbe40 42% 66%,#9db6a7 66%)}
  section{display:grid;grid-template-columns:repeat(3,1fr);margin:18px 0;gap:4px}
  button{min-height:48px;font:600 .9rem system-ui;background:none;border:1px solid #21201d;color:inherit;cursor:pointer}
  button:focus-visible{outline:3px solid #8a2a19;outline-offset:2px}
  button[aria-pressed=true]{color:#fff;background:#21201d}
  output{font:700 1.1rem monospace}
</style>
