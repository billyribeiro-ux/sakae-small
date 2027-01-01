<script lang="ts">
  let muted=$state(false);
  const bars=Array.from({length:45},(_,i)=>12+60*Math.abs(Math.cos(i*.46)*Math.sin(i*.22))+20*Math.abs(Math.sin(i*.8)));
</script>
<main>
  <header>INPUT &nbsp; / &nbsp; 01</header>
  <h1>Studio Feed</h1>
  <section aria-label="Input signal" class={{muted}}>
    {#each bars as height,i (i)}
      <span style:height={height+'%'}></span>
    {/each}
  </section>
  <footer>
    <output>{muted?'Quiet':'Broadcasting'}</output>
    <button onclick={()=>muted=!muted}>{muted?'Go live':'Go quiet'}</button>
  </footer>
</main>
<style>
  main{max-width:53rem;margin:auto;padding:clamp(18px,4vw,46px);background:#1f193e;color:#fff1df;font:16px system-ui}
  header{font:700 .8rem monospace;letter-spacing:.15em}
  h1{font-size:clamp(2.45rem,8vw,6rem);margin:.25em 0;letter-spacing:-.07em}
  section{height:clamp(136px,32vw,290px);display:flex;align-items:center;gap:1%}
  span{flex:1;background:linear-gradient(#f99469,#ffdae6);border-radius:1rem}
  .muted span{transform:scaleY(.045);background:#cebcf1}
  footer{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-top:24px}
  button{padding:15px 24px;border:0;border-radius:30px;font:600 1rem system-ui;color:#1f193e;background:#fbba93;cursor:pointer}
  button:focus-visible{outline:3px solid white;outline-offset:4px}
  @media(prefers-reduced-motion:no-preference){span{transition:transform .24s ease-out}}
</style>
