<script lang="ts">
  let seats=$state(1)
  const minimum=1
  const maximum=7
  function step(direction:-1|1) {
    seats=Math.min(maximum,Math.max(minimum,seats+direction*2))
  }
</script>
<main>
  <small>STUDIO THEATER &nbsp; / &nbsp; MATINÉE</small>
  <h1>Box Office</h1>
  <section aria-label="Tickets">
    <output>Tickets {seats}</output>
    <div aria-hidden="true">
      {#each Array(maximum) as _,n}<i class={{sold:n<seats}}></i>{/each}
    </div>
    <footer>
      <button disabled={seats===minimum} onclick={()=>step(-1)}>Remove two</button>
      <button disabled={seats===maximum} onclick={()=>step(1)}>Add two</button>
    </footer>
  </section>
</main>
<style>
  :global(body){margin:0;background:#fff6e1;color:#241828}
  main{margin:8vh auto;padding:clamp(16px,5vw,44px);max-width:630px;font:16px system-ui}
  small{font:600 12px monospace;letter-spacing:.08em}
  h1{font-size:clamp(2.7rem,10vw,5.4rem);margin:.25em 0;letter-spacing:-.035em}
  section{padding:clamp(14px,3vw,28px);background:#f4bf73;border-block:2px dashed}
  output{font:400 2rem Georgia,serif}
  div,footer{display:flex;gap:.45rem}
  div{margin:2em 0}
  i{flex:1;aspect-ratio:1.3;border-radius:9px 9px 2px 2px;border:2px solid}
  .sold{background:#502136}
  button{flex:1;padding:.7em .25em;min-height:48px;font:600 15px system-ui;border:none;background:#241828;color:white;cursor:pointer}
  button:disabled{background:#e1aa5c;color:#453223;cursor:default}
  button:focus-visible{outline:3px solid;outline-color:#762538;outline-offset:3px}
</style>
