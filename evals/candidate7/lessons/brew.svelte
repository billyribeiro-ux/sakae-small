<script>
  const pots = [{label:'Cup', water:240},{label:'Flask', water:640}]
  let size = $state(0)
  let grams = $derived(pots[size].water / 16)
</script>
<section>
  <h1>Bean ledger</h1>
  <p>BREW RATIO · 1 / 16</p>
  <output>{grams} g coffee for {pots[size].water} ml</output>
  {#each pots as p,i}
    <button aria-pressed={size === i} onclick={() => size=i}>{p.label}</button>
  {/each}
</section>
<style>
  section{max-width:35rem;margin:2rem auto;padding:5%;border:3px double currentColor;color:#462c1f;background:#fff8e6}
  h1{font:italic 2.5rem Georgia;margin:0}
  p{font:700 .85rem system-ui;letter-spacing:.14rem}
  output{display:block;font:1.8rem/1.4 Georgia;padding:1rem 0;border-top:1px dashed}
  button{border:2px solid #462c1f;padding:.7rem 1.3rem;font:600 1rem system-ui;background:none;color:inherit}
  button[aria-pressed=true]{color:white;background:#462c1f}
</style>
