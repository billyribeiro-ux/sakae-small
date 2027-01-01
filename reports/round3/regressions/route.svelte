<script lang="ts">
  const entries=[{name:'Fern',n:15},{name:'Moss',n:21},{name:'Reed',n:8}]
  let i=$state(0)
  const current=$derived(entries[i])
</script>

<main>
  <header>HERBARIUM / COAST</header>
  <h1>Plant Ledger</h1>
  <section><svg viewBox="0 0 500 330" role="img" aria-label={current.name}>
      {#if i===0}
        <path d="M217 318Q260 164 268 22" stroke="#2e552c" stroke-width="5" fill="none"/>
        {#each Array(10) as _,j}
          <g transform={'translate('+(227+j*4)+' '+(270-j*24)+') scale('+(1-j*.071)+')'}>
            <path d="M0 0Q-90 12 -127 -53Q-45 -64 0 0M0 0Q98 12 132 -65Q36 -51 0 0" fill="#33683e"/>
          </g>
        {/each}
      {:else if i===1}
        {#each Array(21) as _,j}
          <circle cx={250+Math.sin(j*2.4)*j*7} cy={165+Math.cos(j*2.4)*j*5} r={28+j*.45} fill={j%2?'#42613a':'#71915e'} stroke="#203823"/>
        {/each}
      {:else}
        {#each Array(8) as _,j}
          <g transform={'rotate('+(j*8-28)+' 250 325)'}>
            <path d="M250 325V115" stroke="#436344" stroke-width="5"/>
            <rect x="241" y={44+j*3} width="18" height="90" rx="9" fill="#75412e"/>
          </g>
        {/each}
      {/if}
    </svg></section>
  <footer>{#each entries as item,j}<button aria-pressed={j===i} onclick={()=>i=j}>{item.name}</button>{/each}
    <output>{current.name} {current.n}</output></footer>
</main>

<style>
  :global(body){margin:0;background:#edf0df;color:#1c4529}
  main{margin:auto;height:100svh;min-height:490px;padding:4vmin;box-sizing:border-box;max-width:1240px;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:16px}
  header,footer{border-top:1px solid;padding-top:16px;display:flex;align-items:center;justify-content:space-between;gap:10px;font:14px monospace;flex-wrap:wrap}
  h1{font:clamp(48px,9vw,13vh)/1 Georgia,serif;letter-spacing:-.05em;margin:0}
  section{display:grid;place-items:center;min-height:0;position:relative}
  button{padding:14px 22px;cursor:pointer;border:0;border-radius:3px;font:600 17px system-ui;background:#1c4529;color:#edf0df}
  button:focus-visible{outline:3px dashed #1c4529;outline-offset:4px}
  svg{width:100%;height:100%}button{padding-inline:13px;border:1px solid #1c4529}button[aria-pressed=false]{background:transparent;color:inherit}
</style>

