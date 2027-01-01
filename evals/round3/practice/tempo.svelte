<script lang="ts">
  let open = $state(false)
  const steps = [5,2,6,4,7,3,6,1,4,6,2,7,5,1,3,6]
</script>

<main>
  <header><b>FIELD UNIT</b><span>16 STEPS</span></header>
  <h1>Tempo Map</h1>
  <figure>
    <svg viewBox="0 0 560 320" role="img" aria-label="Sixteen steps with a bright pulse on alternate beats">
      {#each steps as level, i}
        <g style:transform={'translateX(' + (open ? 24+i*34 : 128+i*20) + 'px)'}>
          <line y1="8" y2="285" stroke="#3c4150"/>
          {#each Array(7) as _, row}
            <rect x="-8" y={252-row*38} width="16" height="26" rx="3"
              fill={row >= level ? '#30343d' : i%2 === 0 ? '#d9fa51' : '#b1a4ff'}/>
          {/each}
          <circle cy="302" r={i%4 === 0 ? 6 : 3} fill="#f1f0ef"/>
        </g>
      {/each}
    </svg>
    <figcaption><span>01</span><span>ACCENT / VELOCITY</span><span>16</span></figcaption>
  </figure>
  <footer>
    <button aria-pressed={open} onclick={() => open = !open}>Expand <span aria-hidden="true">{open ? '−' : '+'}</span></button>
    <output>{open ? 'Expanded' : 'Compact'}</output>
  </footer>
</main>

<style>
  :global(body){margin:0;background:#14151a}
  main{color:#f8f8f4;padding:clamp(18px,4vw,50px);box-sizing:border-box;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:16px;max-width:1120px;height:100svh;min-height:490px;margin:auto}
  header,footer,figcaption{display:flex;align-items:center;justify-content:space-between;font:14px/1.35 monospace;letter-spacing:.06em}
  h1{margin:0;font:760 clamp(48px,10vw,13vh)/1 system-ui;letter-spacing:-.055em;word-spacing:.06em}
  figure{margin:0;display:grid;align-items:center;grid-template-rows:minmax(0,1fr) auto;gap:16px;border-block:1px solid #747783;padding-block:22px}
  figcaption{font-size:12px;color:#cbced6}
  svg{width:100%;height:100%;display:block}
  button{font:600 18px system-ui;cursor:pointer;border:none;border-radius:7px;padding:16px 22px;background:#d9fa51;color:#14151a}
  button span{margin-left:1em}
  button:focus-visible{outline:3px solid white;outline-offset:4px}
  @media (prefers-reduced-motion:no-preference){
    g{transition:transform 650ms cubic-bezier(.35,0,.15,1)}
  }
</style>

