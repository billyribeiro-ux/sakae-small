<script lang="ts">
  let frozen=$state(false)
  const levels=[12,35,48,24,18,43,61,25,12,30,52,19,33,16,45,55,36,15]
</script>
<main>
  <header><b>PREVIEW</b><output>{frozen?'Frozen':'Running'}</output></header>
  <h1>Frame Store</h1>
  <div class={{frozen}} aria-hidden="true">
    {#each levels as level,i}
      <i style:height={level+'%'} style:animation-delay={i*(-.07)+'s'}></i>
    {/each}
  </div>
  <button onclick={()=>frozen=!frozen}>{frozen?'Resume':'Freeze'}</button>
</main>
<style>
  :global(body){margin:0;background:#0b221e;color:#deffbf}
  main{font:16px system-ui;max-width:830px;margin:auto;padding:clamp(18px,5vw,54px)}
  h1{font-size:clamp(2.3rem,9vw,5.8rem);margin:.28em 0;letter-spacing:-.035em}
  header{display:flex;justify-content:space-between;align-items:center;font:14px monospace;border-bottom:1px solid;padding:1rem 0}
  div{background:#153c34;display:flex;align-items:center;gap:1%;aspect-ratio:2.8;padding-inline:3%;margin-bottom:1.2em}
  i{background:#9ed6a2;border-radius:10px;flex:1}
  @media(prefers-reduced-motion:no-preference){i{animation:wave .62s ease-in-out infinite alternate}.frozen i{animation-play-state:paused}}
  @keyframes wave{from{transform:scaleY(.48)}to{transform:scaleY(1.23)}}
  button{border:0;border-radius:40px;background:#deffbf;color:#0b221e;cursor:pointer;font:600 1rem system-ui;padding:.95em 1.6em}
  button:focus-visible{outline:3px solid #deffbf;outline-offset:5px}
</style>
