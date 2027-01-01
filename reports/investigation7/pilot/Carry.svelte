<script>
  let packed = $state(false)
  let weight = $derived(packed ? 4 : 3)
  let label = $derived(packed ? '4 kg packed' : '3 kg packed')
</script>
<main>
  <h1>Carry on</h1>
  <output>{label}</output>
  <div role="img" aria-label="Suitcase illustration">
    <svg viewBox="0 0 100 100" width="100%" height="100%">
      <rect x="10" y="20" width="80" height="60" rx="5" fill="#222" stroke="#fff" stroke-width="2"/>
      <circle cx="30" cy="30" r="5" fill="#fff"/>
      <circle cx="70" cy="30" r="5" fill="#fff"/>
      <circle cx="50" cy="50" r="5" fill="#fff"/>
      <rect x="10" y="80" width="80" height="10" fill="#333"/>
      <rect x="40" y="20" width="20" height="60" fill="#fff"/>
    </svg>
  </div>
  <button disabled={packed} onclick={() => packed = true}>Pack camera</button>
  <button disabled={!packed} onclick={() => packed = false}>Unpack camera</button>
</main>
<style>
  main{min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#f4f1ea;color:#111;font:1.2rem system-ui}
  h1{margin:0 0 1rem}output{font:1.5rem monospace;margin-bottom:2rem}
  svg{filter:drop-shadow(0 4px 6px rgba(0,0,0,0.1))}
  button{font:inherit;padding:.8em 1.5em;margin:.4em;background:#fff;border:2px solid #111;color:#111}
  button:disabled{opacity:.5}
</style>
