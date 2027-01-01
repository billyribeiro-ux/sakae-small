<script>
  let guests = $state(2)
  const portion = 90
  const total = $derived(guests * portion)
</script>
<main>
  <header>
    <h1>Pasta night</h1>
    <div class="canopy"></div>
  </header>
  <output>{guests} guests · {total} g</output>
  <button disabled={guests <= 1} onclick={() => guests--}>Remove guest</button>
  <button disabled={guests >= 8} onclick={() => guests++}>Add guest</button>
</main>
<style>
  main{min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#fdf6e3;color:#583325;font:1.1rem system-ui}
  header{margin-bottom:2rem}h1{font:clamp(1.8rem,4vw,2.8rem) Georgia;margin:0}
  .canopy{width:100%;max-width:32rem;height:1.2rem;background:repeating-linear-gradient(90deg,#d4a373 0 1rem,#faedcd 0 1.1rem)}
  output{font:1.5rem system-ui;margin:1rem 0 2rem}
  button{font:inherit;padding:.6em 1.2em;margin:.2em;border:2px solid #faedcd;background:#faedcd;color:#583325}
  button:disabled{opacity:.5}
</style>
