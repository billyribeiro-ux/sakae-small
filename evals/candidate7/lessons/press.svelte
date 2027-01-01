<script>
  let queued = $state(0)
  let sheets = $derived(queued * 12)
</script>
<main>
  <header>INK / 02</header>
  <h1>Print bench</h1>
  <output>{sheets} sheets</output>
  <div class="rack" aria-hidden="true">
    {#each Array(6) as _, i}<i class={{loaded: i < queued}}></i>{/each}
  </div>
  <button disabled={queued >= 6} onclick={() => queued++}>Add batch</button>
  <button disabled={!queued} onclick={() => queued--}>Remove batch</button>
</main>
<style>
  main{margin:6vw auto;max-width:28rem;padding:1.4rem;background:#ffe9cf;color:#371612;font:600 1rem system-ui}
  header{letter-spacing:.14em}h1{margin:.4em 0 1em}output{font:2rem monospace}
  .rack{display:flex;gap:.3rem;margin:1.4em 0}i{flex:1;height:6rem;border:2px solid #79280f;transform:skewY(-7deg)}
  .loaded{background:repeating-linear-gradient(#ad390e 0 5px,#f4b15f 5px 7px)}
  button{font:inherit;min-height:46px;margin:.2em 0;padding:.65em;background:#371612;border:none;color:#fff}
  button:disabled{opacity:.65}
</style>
