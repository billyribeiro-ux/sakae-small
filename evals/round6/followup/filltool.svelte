<script lang="ts">
  let enabled=$state(false);
</script>
<main>
  <h1>Paint Bucket</h1>
  <svg role="img" aria-label="Five overlapping flower shapes" viewBox="0 0 430 300">
    <g stroke="#211b1b" stroke-width="4">
      {#each ['#ff7845','#db85c4','#efcd4e','#4fa684','#989be5'] as tint,i (tint)}
        <ellipse transform={'rotate('+i*72+' 215 150)'} fill={enabled?tint:'none'} cx="215" cy="84" rx="51" ry="69"/>
      {/each}
      <circle cx="215" cy="150" r="26" fill={enabled?'#372326':'none'}/>
    </g>
  </svg>
  <section>
    <button onclick={()=>enabled=!enabled}>{enabled?'Disable fill':'Enable fill'}</button>
    <output>{enabled?'Fill active':'Stroke only'}</output>
  </section>
</main>
<style>
  main{max-width:45rem;margin:auto;background:#f5eddb;color:#211b1b;padding:clamp(16px,5vw,64px);font:600 16px system-ui}
  h1{font:normal clamp(2.5rem,9vw,6rem)/1 Georgia;letter-spacing:-.065em;margin:0 0 .45em}
  svg{display:block;width:100%;padding:8px 0}
  section{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap;margin-top:1rem}
  button{color:white;background:#211b1b;font:inherit;border:0;border-radius:32px;padding:15px 20px;cursor:pointer}
  button:focus-visible{outline:3px solid #663125;outline-offset:3px}
</style>
