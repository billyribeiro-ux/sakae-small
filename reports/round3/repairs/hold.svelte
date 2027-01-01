<script lang="ts">
  let paused = $state(false)
  const samples = [2,5,7,4,3,1,4,7,11,9,4,5,9,6,2,3,5,7,9,6,5,3,1,4,7,8,4,7,2,5,4,2]
</script>

<main>
  <header>RADIO 03 <span>STUDIO B</span></header>
  <h1>Studio Feed</h1>
  <p>Inside the print workshop</p>
  <div class={{wave:true,paused}} aria-hidden="true">
    {#each samples as h,i (i)}
      <i style:height={h*8+'%'} style:animation-delay={'-'+(i*.23)+'s'}></i>
    {/each}
  </div>
  <footer>
    <span role="status">{paused?'Paused':'Playing'}</span>
    <button onclick={() => paused=!paused}>{paused?'Resume':'Pause'}</button>
  </footer>
</main>

<style>
  :global(body){margin:0;background:#451331}
  main{max-width:920px;color:#fff3de;margin:auto;padding:5vmin;font:19px system-ui}
  header,footer{display:flex;align-items:center;justify-content:space-between;border-block:1px solid #e7a6ca;padding:1rem 0}
  header{font:14px monospace;letter-spacing:.14em}
  h1{font:600 clamp(3rem,12vw,15vh)/1.05 Arial,sans-serif;letter-spacing:-.062em;margin:2.3rem 0 1rem}
  p{margin:0}
  .wave{display:flex;justify-content:space-between;align-items:center;height:35svh;margin-block:3vh}
  i{width:1.8%;border-radius:99px;background:#ffad76}
  @keyframes pulse{to{transform:scaleY(.46)}}
  @media(prefers-reduced-motion:no-preference){i{animation:pulse .9s ease-in-out alternate infinite}.paused i{animation-play-state:paused}}
  .paused i{background:#d59dbb}
  button{font:600 18px system-ui;padding:.7rem 1.75rem;color:#451331;background:#fff3de;cursor:pointer;border:none;border-radius:90px;min-width:8rem}
  button:focus-visible{outline:3px solid #ffad76;outline-offset:5px}
</style>
