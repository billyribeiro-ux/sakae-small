<script lang="ts">
  let pinned=$state(false)
</script>

<main>
  <header>GRID 34 / CITY SURVEY</header>
  <h1>Map Index</h1>
  <section><svg viewBox="0 0 580 390" role="img" aria-label="Location on a river map">
      <defs><pattern id="map-grid" width="52" height="48" patternUnits="userSpaceOnUse" patternTransform="rotate(-19)">
        <rect width="45" height="41" fill="#e0c8a6"/>
      </pattern></defs>
      <rect width="580" height="390" fill="url(#map-grid)"/>
      <path d="M-30 78 Q224 72 334 284T600 290" stroke="#5396aa" stroke-width="43" fill="none"/>
      <g class={{ fixed: pinned }}>
        <path d="M290 240Q183 104 290 96Q397 104 290 240" fill={pinned?'#b33016':'#23324e'}/>
        <circle cx="290" cy="145" r="21" fill="white"/>
      </g>
    </svg></section>
  <footer><button onclick={()=>pinned=!pinned}>{pinned?'Unpin':'Pin'}</button><span role="status">{pinned?'Pinned':'Loose'}</span></footer>
</main>

<style>
  :global(body){margin:0;background:#fcf3e2;color:#23324e}
  main{margin:auto;height:100svh;min-height:490px;padding:4vmin;box-sizing:border-box;max-width:1240px;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:16px}
  header,footer{border-top:1px solid;padding-top:16px;display:flex;align-items:center;justify-content:space-between;gap:10px;font:14px monospace;flex-wrap:wrap}
  h1{font:clamp(48px,9vw,13vh)/1 Georgia,serif;letter-spacing:-.05em;margin:0}
  section{display:grid;place-items:center;min-height:0;position:relative}
  button{padding:14px 22px;cursor:pointer;border:0;border-radius:3px;font:600 17px system-ui;background:#23324e;color:#fcf3e2}
  button:focus-visible{outline:3px dashed #23324e;outline-offset:4px}
  svg{width:100%;height:100%}g{transform:translateY(-45px)}.fixed{transform:translateY(0)}
  @media(prefers-reduced-motion:no-preference){g{transition:transform .18s ease-out}}
</style>

