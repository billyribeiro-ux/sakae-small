<script lang="ts">
  let held=$state(false);
</script>
<main class={held?'held':''}>
  <p>PLAYBACK &nbsp; / &nbsp; 24 FPS</p>
  <h1>Timeline</h1>
  <div aria-hidden="true">
    {#each Array(34) as _,i (i)}
      <i style:height={17+Math.floor(76*Math.abs(Math.sin(i*.35)*Math.cos(i*.11)))+'%'}></i>
    {/each}
  </div>
  <footer><button onclick={()=>held=!held}>{held?'Resume':'Hold frame'}</button><output>{held?'Paused':'Playing'}</output></footer>
</main>
<style>
  main{font:600 1rem system-ui;max-width:53rem;margin:auto;background:#231941;color:#fcf2eb;padding:clamp(16px,5vw,56px)}
  h1{font-size:clamp(3rem,10vw,6rem);letter-spacing:-.06em;margin:.2em 0}
  p{font:700 .85rem monospace}
  div,footer{display:flex;align-items:center;gap:4px}
  div{height:clamp(140px,31vw,240px);position:relative;border-block:1px solid #9e84cf;overflow:hidden}
  i{flex:1;background:#cb99ff;border-radius:8px}
  div::after{content:"";position:absolute;inset:0 auto 0 50%;width:4px;background:#ffe750}
  footer{margin-top:22px;justify-content:space-between}
  button{border:0;background:#ffe750;color:#21123d;cursor:pointer;font:inherit;padding:14px 20px}
  button:focus-visible{outline:3px solid white;outline-offset:3px}
  @media(prefers-reduced-motion:no-preference){
    div::after{animation:move 4s linear infinite}
    .held div::after{animation-play-state:paused}
    @keyframes move{from{left:0}to{left:calc(100% - 4px)}}
  }
</style>
