<script lang="ts">
  let depth=$state(3);
  const trail=$derived(Array.from({length:depth},(_,i)=>1-(depth-i-1)/4));
</script>
<main>
  <h1>Onion Skin</h1>
  <svg role="img" aria-label="Phases of a ball bouncing" viewBox="0 0 520 286">
    <path d="M10 257H510" stroke="#88979a" stroke-width="2"/>
    <path d="M54 228Q256 -113 458 228" fill="none" stroke="#88979a" stroke-dasharray="10 8" />
    {#each trail as phase, i (phase)}
      <circle cx={54+404*phase} cy={228-682*phase*(1-phase)} r="29" fill="#b5ff83" fill-opacity={(i+1)/depth}/>
    {/each}
  </svg>
  <output>Frames {depth}</output>
  <div>
    <button disabled={depth===1} onclick={()=>depth=Math.max(1,depth-1)}>Fewer frames</button>
    <button disabled={depth===5} onclick={()=>depth=Math.min(5,depth+1)}>More frames</button>
  </div>
</main>
<style>
  main{max-width:52rem;background:#112d36;color:#eff8ea;padding:clamp(16px,4vw,38px);margin:auto;font:600 1rem system-ui}
  h1{font-size:clamp(2.5rem,8vw,6rem);line-height:1;margin:0 0 .4em;letter-spacing:-.06em}
  svg{display:block;width:100%;background:#051f2a}
  output{display:block;margin:1.1rem 0}
  div{display:flex;flex-wrap:wrap;gap:8px}
  button{border:0;cursor:pointer;min-height:48px;background:#b5ff83;color:#142c36;padding:0 14px;font:inherit}
  button:focus-visible{outline:3px solid white;outline-offset:3px}
  button:disabled{background:#b6c6cb;cursor:default}
</style>
