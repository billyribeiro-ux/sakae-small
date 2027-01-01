<script lang="ts">
  let level = $state(2)
  function change(by: number) {
    level = Math.max(1, Math.min(5, level + by))
  }
</script>

<main>
  <header>LISTENING STATION <span>ROOM 02</span></header>
  <h1>Sound Desk</h1>
  <p>Clay, wind and water &nbsp; / &nbsp; 04:16</p>
  <div class="display" aria-hidden="true">
    {#each [1,2,3,4,5] as n (n)}
      <i style:height={n * 20 + '%'} class={{ active: n <= level }}></i>
    {/each}
  </div>
  <section aria-label="Listening level">
    <button disabled={level === 1} onclick={() => change(-1)}>Down</button>
    <output>Level {level}</output>
    <button disabled={level === 5} onclick={() => change(1)}>Up</button>
  </section>
</main>

<style>
  :global(body) { margin:0; background:#1c2323 }
  main { color:#f4f1df; padding:clamp(22px,6vw,72px); max-width:780px; margin:auto; font:17px system-ui }
  header,section { display:flex; align-items:center; justify-content:space-between; gap:.5rem }
  header { font:13px monospace; letter-spacing:.08em; padding-block:12px; border-block:1px solid #909691 }
  h1 { font:550 clamp(3rem,10vw,6rem)/1 system-ui; letter-spacing:-.065em; margin:2.75rem 0 1rem }
  p { margin:0; color:#cee0d4 }
  .display { margin-block:8vh 3vh; height:35vh; display:flex; gap:2%; align-items:end }
  i { flex:1; background:repeating-linear-gradient(to top,#414a49 0 10px,transparent 10px 15px) }
  i.active { background:repeating-linear-gradient(to top,#cefb78 0 10px,transparent 10px 15px) }
  output { font:600 clamp(16px,3vw,24px) monospace }
  button { font:inherit; color:inherit; min-height:52px; min-width:27%; background:transparent; border:1px solid; border-radius:32px; cursor:pointer }
  button:disabled { color:#a1a99e; cursor:default }
  button:focus-visible { outline:3px solid #cefb78; outline-offset:4px }
</style>
