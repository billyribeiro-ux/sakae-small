<script>
  let copies = $state(0);
  const limit = 3;
  function adjust(delta = 1) {
    copies = Math.max(0, Math.min(limit, copies + delta));
  }
</script>

<main>
  <header><span>PRESS 02</span><span>PROOF RUN</span></header>
  <h1>Proof Desk</h1>
  <section aria-label="Proof sheets">
    <div class="plates" aria-hidden="true">
      {#each [1,2,3] as index (index)}
        <span class={{ink: copies >= index}}>{index.toString().padStart(2,'0')}</span>
      {/each}
    </div>
    <output>Copies {copies}</output>
    <p>Up to three sheets per proof.</p>
    <div class="actions">
      <button onclick={() => adjust(-1)} disabled={copies === 0}>Remove</button>
      <button onclick={() => adjust()} disabled={copies === limit}>Add</button>
    </div>
  </section>
</main>

<style>
  :global(body){margin:0;background:#f7f5ef}
  main{max-width:740px;margin:auto;padding:clamp(24px,6vw,64px);color:#212120;font:17px/1.4 system-ui}
  header,.actions{display:flex;justify-content:space-between;gap:12px}
  header{border-block:2px solid;padding:.9em 0;font:13px monospace;letter-spacing:.14em}
  h1{font:bold clamp(3.1rem,10vw,6rem)/1 Arial,sans-serif;letter-spacing:-.06em}
  .plates{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:2rem}
  .plates span{padding:10px;aspect-ratio:.72;border:1px dashed #645e52;font:1rem monospace}
  .plates .ink{color:white;background:repeating-radial-gradient(circle at 50% 110%,#182cb0 0 15px,#3145c9 15px 24px);border:1px solid transparent}
  output{font-weight:700;font-size:1.7rem}
  p{margin:.4rem 0 2rem}
  button{flex:1;min-height:52px;border:2px solid #182cb0;color:#182cb0;background:none;font:inherit;cursor:pointer}
  button:last-child{background:#182cb0;color:#fff}
  button:disabled{color:#58544e;background:#e6e3db;border-color:#e6e3db;cursor:default}
  button:focus-visible{outline:3px solid #181816;outline-offset:3px}
</style>
