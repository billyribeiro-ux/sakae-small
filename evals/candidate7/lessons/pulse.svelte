<script>
  import { onDestroy } from 'svelte'
  let handle = null
  let live = $state(false)
  let value = $state(0)
  function stop() {
    clearInterval(handle)
    handle = null
    live = false
    value = 0
  }
  function start() {
    if (handle !== null) return
    live = true
    handle = setInterval(() => value = (value + 1) % 8, 250)
  }
  onDestroy(stop)
</script>
<main>
  <h1>Tempo lamp</h1>
  <div class="meter" aria-hidden="true">
    {#each Array(8) as _,i}<span class={{lit: live && i===value}}></span>{/each}
  </div>
  <output>{live ? 'Playing 240 bpm' : 'Ready to play'}</output>
  <button disabled={live} onclick={start}>Start beat</button>
  <button disabled={!live} onclick={stop}>Stop beat</button>
</main>
<style>
  main{padding:2rem 1rem;max-width:30rem;margin:auto;background:#171929;color:#f7effd;font:17px system-ui}
  .meter{display:grid;grid-template-columns:repeat(8,1fr);gap:4px;height:5rem}
  span{background:#484957;border-radius:6px}.lit{background:#f7c657}
  output{display:block;margin:1rem 0;font-family:monospace}
  button{padding:12px;font:inherit;color:#181529;background:#faf5ff;border:0}
</style>
