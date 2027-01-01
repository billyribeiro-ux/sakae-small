<script lang="ts">
  let n=$state(2)
</script>

<main>
  <header>BAKING / PORTIONS</header>
  <h1>Cup Lab</h1>
  <section><div>
      {#each Array(n) as _}
        <span aria-hidden="true">◡</span>
      {/each}
    </div></section>
  <footer><button disabled={n>=8} onclick={()=>n=Math.min(8,n*2)}>Double</button>
    <button disabled={n<=1} onclick={()=>n=Math.max(1,n/2)}>Halve</button>
    <output>Portions {n}</output></footer>
</main>

<style>
  :global(body){margin:0;background:#fff1d5;color:#722514}
  main{margin:auto;height:100svh;min-height:490px;padding:4vmin;box-sizing:border-box;max-width:1240px;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:16px}
  header,footer{border-top:1px solid;padding-top:16px;display:flex;align-items:center;justify-content:space-between;gap:10px;font:14px monospace;flex-wrap:wrap}
  h1{font:clamp(48px,9vw,13vh)/1 Georgia,serif;letter-spacing:-.05em;margin:0}
  section{display:grid;place-items:center;min-height:0;position:relative}
  button{padding:14px 22px;cursor:pointer;border:0;border-radius:3px;font:600 17px system-ui;background:#722514;color:#fff1d5}
  button:focus-visible{outline:3px dashed #722514;outline-offset:4px}
  div{display:flex;flex-wrap:wrap;gap:1rem;justify-content:center;max-width:680px}
  span{background:#fcba69;display:grid;place-items:center;width:min(17vw,16vh);aspect-ratio:1;border-radius:50%;box-shadow:inset 0 0 0 8px #fccc8d;font:bold min(10vw,12vh) Georgia}
  button:disabled{background:#dac4aa;color:#4b2a1d;cursor:default}
</style>

