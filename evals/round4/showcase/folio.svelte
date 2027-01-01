<script lang="ts">
  import { tick } from 'svelte'
  let notes: HTMLDialogElement
  let opener: HTMLButtonElement
  const label = $props.id()
  const blocks = Array.from({length: 11}, (_,i) => 10 + i * 17)

  async function restore() {
    await tick()
    if (!notes.open && opener.isConnected) opener.focus({preventScroll:true})
  }
</script>

<main>
  <div class="byline"><strong>EDITION HOUSE</strong><span>PRINT ROOM &nbsp; / &nbsp; Nº 06</span></div>
  <h1>Forms in ink</h1>
  <div class="exhibit">
    <figure>
      <svg viewBox="0 0 600 370" role="img" aria-label="Twin linocuts in cobalt and acid yellow, one radiating sun and one arch of parallel cuts">
        <rect width="292" height="370" fill="#203498"/>
        <rect x="308" width="292" height="370" fill="#ecff56"/>
        <g fill="#ecff56">
          <circle cx="146" cy="180" r="56"/>
          {#each Array(39) as _,i}
            <path transform={'rotate('+(i*360/39)+' 146 180)'} d={'M141 119 L143 '+(39+i%4*9)+' L153 119Z'}/>
          {/each}
        </g>
        <g fill="none" stroke="#203498" stroke-width="8">
          {#each blocks as x,i}
            <path d={'M'+(341+x*.58)+' 340V156a'+(113-x*.58)+' '+(113-x*.58)+' 0 0 1 '+(226-x*1.16)+' 0v'+(184-i*8)}/>
          {/each}
        </g>
      </svg>
      <figcaption><span>Halo / Passage</span><span>01 + 02</span></figcaption>
    </figure>
    <section>
      <p class="number">06</p>
      <h2>Two impressions</h2>
      <p>Carved marks fan out, then fold back into a doorway. Two blocks share the same pair of inks.</p>
      <button bind:this={opener} onclick={() => notes.showModal()} aria-haspopup="dialog">View edition <span aria-hidden="true">↗</span></button>
    </section>
  </div>
</main>

<dialog bind:this={notes} aria-labelledby={label} onclose={restore}>
  <h2 id={label}>Edition notes</h2>
  <dl>
    <div><dt>Medium</dt><dd>Relief print</dd></div>
    <div><dt>Sheet size</dt><dd>50 × 70 cm</dd></div>
    <div><dt>Paper</dt><dd>Cotton rag</dd></div>
    <div><dt>Run</dt><dd>24 pairs</dd></div>
  </dl>
  <form method="dialog"><button>Close</button></form>
</dialog>

<style>
  :global(body){margin:0;background:#f6f5ee;color:#161711}
  main,dialog{font:16px/1.5 system-ui;box-sizing:border-box}
  main{width:min(100%,1400px);padding:clamp(16px,4vw,68px);margin:auto}
  .byline,figcaption,dl div,button{display:flex;justify-content:space-between;align-items:baseline;gap:.5rem}
  .byline,figcaption{font:12px/1.3 ui-monospace,monospace;letter-spacing:.06em}
  .byline{padding-bottom:1rem;border-bottom:2px solid}
  h1{font-size:clamp(2rem,12vw,10rem);letter-spacing:-.025em;word-spacing:.045em;line-height:.98;margin:.15em 0 .25em}
  .exhibit{display:grid;grid-template-columns:2.2fr 1fr;gap:5vw}
  figure{margin:0;min-width:0}
  svg{display:block;width:100%;max-height:54svh}
  figcaption{margin-top:.8rem}
  .number{font-size:clamp(2rem,6vw,5rem);font-weight:300;line-height:1;margin:0;color:#203498}
  h2{font-size:clamp(1.6rem,3vw,3rem);line-height:1.05;letter-spacing:-.02em;margin:.5em 0}
  p{max-width:30ch}
  button{padding:.85rem 1.1rem;width:100%;background:#171811;color:#fff;border:none;font:600 1rem/1.5 system-ui;cursor:pointer}
  button:hover{background:#203498}
  button:focus-visible{outline:3px solid #c53a12;outline-offset:4px}
  dialog{width:min(90vw,430px);max-height:88svh;padding:1.6rem;border:0;background:#ecff56;color:#171811}
  dialog::backdrop{background:rgb(15 15 10 / .62)}
  dl div{padding:.7rem 0;border-top:1px solid}
  dd{margin:0;font-weight:600}
  @media(prefers-reduced-motion:no-preference){dialog[open]{animation:enter .18s ease-out both}}
  @keyframes enter{from{opacity:0;transform:translateY(12px)}}
  @media(max-width:720px){.exhibit{grid-template-columns:1fr}.number{display:none}h1{margin-block:.5em;font-size:14vw}p{max-width:42ch}svg{max-height:40svh}}
</style>
