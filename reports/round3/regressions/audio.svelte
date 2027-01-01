<script lang="ts">
  let muted=$state(false)
  const levels=Array.from({length:41},(_,i)=>40+210*Math.abs(Math.sin(i*.3)*Math.cos(i*.22)))
</script>

<main>
  <header>TOUR / THE RIVER</header>
  <h1>Soundwalk</h1>
  <section><svg viewBox="0 0 510 300" aria-label="Tour waveform" role="img">
      {#each levels as h,i}
        <rect x={10+i*12} y={150-h/2} width="8" height={h} rx="4" class={{ dim: muted }} fill={i<19?'#ebf875':'#acc0ff'}/>
      {/each}
    </svg></section>
  <footer><button onclick={()=>muted=!muted}>{muted?'Unmute':'Mute'}</button><span role="status">{muted?'Muted':'Audible'}</span></footer>
</main>

<style>
  :global(body){margin:0;background:#182641;color:#ebf875}
  main{margin:auto;height:100svh;min-height:490px;padding:4vmin;box-sizing:border-box;max-width:1240px;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:16px}
  header,footer{border-top:1px solid;padding-top:16px;display:flex;align-items:center;justify-content:space-between;gap:10px;font:14px monospace;flex-wrap:wrap}
  h1{font:clamp(48px,9vw,13vh)/1 Georgia,serif;letter-spacing:-.05em;margin:0}
  section{display:grid;place-items:center;min-height:0;position:relative}
  button{padding:14px 22px;cursor:pointer;border:0;border-radius:3px;font:600 17px system-ui;background:#ebf875;color:#182641}
  button:focus-visible{outline:3px dashed #ebf875;outline-offset:4px}
  svg{width:100%;height:100%}rect{transform-origin:center}.dim{transform:scaleY(.08)}
  @media(prefers-reduced-motion:no-preference){rect{transition:transform .23s ease-out}}
</style>

