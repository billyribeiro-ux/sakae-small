<script lang="ts">
  let transferred=$state(false)
</script>

<main>
  <header>JUNCTION / NORTH LINE</header>
  <h1>Track 02</h1>
  <section><svg viewBox="0 0 680 400" role="img" aria-label="A carriage changes tracks at the junction">
      <path d="M0 300H680M0 100H680M120 300C330 300 350 100 560 100" stroke="#8faddc" stroke-width="24" fill="none"/>
      <path d="M0 300H680M0 100H680M120 300C330 300 350 100 560 100" stroke="#162443" stroke-width="13" fill="none"/>
      <g class={{ arrived: transferred }}>
        <rect x="-104" y="-46" width="208" height="92" rx="41" fill="#f9b657"/>
        {#each [0,1,2,3,4] as i}
          <rect x={i*31-74} y="-21" width="24" height="42" rx="5" fill="#182643"/>
        {/each}
      </g>
    </svg></section>
  <footer><button onclick={()=>transferred=!transferred} aria-pressed={transferred}>Transfer</button><output>{transferred?'Transferred':'Platform 01'}</output></footer>
</main>

<style>
  :global(body){margin:0;background:#162443;color:#fff0cc}
  main{margin:auto;height:100svh;min-height:490px;padding:4vmin;box-sizing:border-box;max-width:1240px;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:16px}
  header,footer{border-top:1px solid;padding-top:16px;display:flex;align-items:center;justify-content:space-between;gap:10px;font:14px monospace;flex-wrap:wrap}
  h1{font:clamp(48px,9vw,13vh)/1 Georgia,serif;letter-spacing:-.05em;margin:0}
  section{display:grid;place-items:center;min-height:0;position:relative}
  button{padding:14px 22px;cursor:pointer;border:0;border-radius:3px;font:600 17px system-ui;background:#fff0cc;color:#162443}
  button:focus-visible{outline:3px dashed #fff0cc;outline-offset:4px}
  svg{width:100%;height:100%}
  g{transform:translate(120px,300px)}
  g.arrived{transform:translate(560px,100px)}
  @media(prefers-reduced-motion:no-preference){g{transition:transform .65s cubic-bezier(.4,0,.24,1)}}
</style>

