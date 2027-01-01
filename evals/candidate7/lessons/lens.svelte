<script>
  const filters = ['Unfiltered', 'Amber glass', 'Silver mist']
  let selected = $state(filters[0])
</script>
<article>
  <h1>Light table</h1>
  <div class={{film:true, warm:selected === filters[1], frost:selected === filters[2]}}></div>
  <nav aria-label="Filter">
    {#each filters as f}
      <button type="button" aria-pressed={selected === f} onclick={() => selected = f}>{f}</button>
    {/each}
  </nav>
  <p role="status">Preview • {selected}</p>
</article>
<style>
  article{max-width:44rem;margin:auto;color:#163442;font:18px Georgia}
  .film{aspect-ratio:2;background:radial-gradient(circle at 60% 33%,#fffbd4 0 10%,transparent 10.5%),linear-gradient(160deg,transparent 55%,#245f6e 55% 74%,#183743 74%),linear-gradient(#73c8dd,#cef6e5)}
  .warm{filter:sepia(.87) saturate(2)}.frost{filter:grayscale(1) brightness(1.2)}
  nav{display:flex;flex-wrap:wrap;gap:6px;padding-top:18px}button{font:inherit;min-height:44px;border:1px solid;background:white;color:inherit}
  [aria-pressed=true]{background:#12323f;color:white;text-decoration:underline}
</style>
