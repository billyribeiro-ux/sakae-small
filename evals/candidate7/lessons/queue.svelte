<script>
  let entries = $state(['Pine', 'Larch', 'Cedar'])
  let last = $state(null)
  function dispatch() {
    if (!entries.length) return
    last = entries.shift()
  }
  function restore() {
    if (last !== null) entries.unshift(last)
    last = null
  }
</script>
<main>
  <h1>Seed library</h1>
  <ol>{#each entries as tree (tree)}<li>{tree}</li>{/each}</ol>
  <div aria-live="polite">{entries.length} orders waiting</div>
  <button disabled={!entries.length} onclick={dispatch}>Send next</button>
  {#if last !== null}<button onclick={restore}>Undo {last}</button>{/if}
</main>
<style>
  main{color:#103827;max-width:32rem;margin:5vh auto;font:18px system-ui}
  ol{padding:0;list-style-position:inside}
  li{background:#e9f5db;padding:1rem;border-left:6px solid #627731;margin-block:5px}
  button{font:inherit;padding:.8rem;background:#133e30;color:white;border-radius:2rem;border:none;margin-top:1rem}
</style>
