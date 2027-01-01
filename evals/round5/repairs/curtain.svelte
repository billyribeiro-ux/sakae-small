<script lang="ts">
  let blackout=$state(false)
</script>
<main>
  <small>MONITOR 02</small>
  <h1>Projection</h1>
  <div class={{blackout}} aria-hidden="true">
    {#each ['#ffe8bd','#d3b991','#bc785b','#a43b34','#7c2954','#2b2552'] as tone}
      <i style:background={tone}></i>
    {/each}
  </div>
  <footer>
    <output>{blackout?'Dark':'Lit'}</output>
    <button onclick={()=>blackout=!blackout}>{blackout?'Restore':'Blackout'}</button>
  </footer>
</main>
<style>
  :global(body){margin:0;background:#18151c;color:#fff1d6}
  main{padding:clamp(18px,6vw,60px);max-width:810px;margin:auto;font:16px system-ui}
  small{font:600 .8rem monospace;letter-spacing:.14em}
  h1{font:normal clamp(2.5rem,10vw,6rem) Georgia,serif;margin:.23em 0}
  div{display:flex;background:black;aspect-ratio:2}
  i{flex:1}
  .blackout i{opacity:0}
  @media(prefers-reduced-motion:no-preference){i{transition:opacity .25s ease-out}}
  footer{display:flex;align-items:center;justify-content:space-between;padding-top:1.5em}
  button{border:0;padding:1em 1.6em;background:#ffe8bd;color:#17131f;border-radius:4px;cursor:pointer;font:inherit}
  button:focus-visible{outline:3px solid #fbcd8e;outline-offset:5px}
</style>
