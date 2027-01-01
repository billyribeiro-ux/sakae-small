<script lang="ts">
  let up = $state(false)
</script>

<main>
  <header>PORT 06 &nbsp; / &nbsp; BRIDGE CONTROL</header>
  <h1>Night Crossing</h1>
  <svg viewBox="0 0 760 420" role="img" aria-label="A hinged bridge opens over the channel to let vessels through">
    <circle cx="522" cy="134" r="100" fill="#f7e2a3"/>
    <path d="M0 244L78 189 104 203 163 143 254 200 333 184 413 224 491 185 600 243 674 186 760 210V330H0Z" fill="#283e68"/>
    <path d="M0 322H760V420H0Z" fill="#275d83"/>
    {#each Array(7) as _,i (i)}
      <path d={`M${430+i*8} ${333+i*12}h${168-i*16}`} stroke="#f7e2a3" stroke-width="4"/>
    {/each}
    <path d="M0 252H185V350H115V274H0ZM760 252H542V350H615V274H760Z" fill="#f37845"/>
    <g class={{ bridge:true, raised:up }}>
      <path d="M168 258H572M168 244H572M176 242L232 171H502L568 242M232 171L286 242 342 171 397 242 452 171 501 242" fill="none" stroke="#ff9d5e" stroke-width="10" stroke-linejoin="round"/>
      <path d="M180 259H567" stroke="#f7e2a3" stroke-width="4" stroke-dasharray="17 8"/>
    </g>
    <circle cx="168" cy="258" r="19" fill="#f7e2a3" stroke="#141c36" stroke-width="6"/>
  </svg>
  <footer><button aria-pressed={up} onclick={() => up=!up}>Raise</button><output>{up?'Raised':'Lowered'}</output></footer>
</main>

<style>
  :global(body){margin:0;background:#101c38}
  main{box-sizing:border-box;color:#fae9c5;padding:5vmin;max-width:1180px;margin:auto;min-height:460px;height:100svh;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:1rem}
  h1{font:italic clamp(39px,10vw,13vh)/1 Georgia;letter-spacing:-.05em;margin:0}
  header,footer{font:14px monospace;letter-spacing:.08em}
  svg{width:100%;height:100%;min-height:0}
  .bridge{transform-origin:168px 258px}
  .raised{transform:rotate(-36deg)}
  @media(prefers-reduced-motion:no-preference){.bridge{transition:transform 650ms cubic-bezier(.25,.35,.25,1)}}
  footer{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid;padding-bottom:1rem}
  button{cursor:pointer;font:700 17px system-ui;padding:14px 34px;background:#ff9d5e;color:#101c38;border:none}
  button:focus-visible{outline:2px solid #fff;outline-offset:4px}
</style>
