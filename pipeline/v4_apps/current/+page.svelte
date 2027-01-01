<script lang="ts">
  import { onMount } from 'svelte';
  let progress = $state(0);
  let still = $state(true);
  let sheet: HTMLElement;
  function wave(i:number, position:number) {
    const y=292+i*7.8;
    const bend=118*Math.cos(i*.08+position*1.7);
    return 'M-10 '+y+' C 156 '+(y-bend*2)+' 374 '+(y+bend*1.72)+' 550 '+(y-44);
  }
  onMount(() => {
    const media = matchMedia('(prefers-reduced-motion: reduce)');
    let frame = 0;
    function read() {
      frame = 0;
      still = media.matches;
      const {top, height} = sheet.getBoundingClientRect();
      progress = still ? 0 : Math.min(1, Math.max(0, -top / Math.max(1, height - innerHeight)));
    }
    function update() { if (!frame) frame = requestAnimationFrame(read); }
    read();
    media.addEventListener('change', update);
    window.addEventListener('scroll', update, {passive:true});
    window.addEventListener('resize', update);
    return () => {
      cancelAnimationFrame(frame);
      media.removeEventListener('change', update);
      window.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  });
</script>
<svelte:head><title>Current — Tide tables</title></svelte:head>
<main bind:this={sheet} class={{still}}>
  <article>
    <header><b>◒ Current</b><span>Print archive &nbsp; / &nbsp; Nº 08</span></header>
    <div class="spread">
      <section>
        <small>Study 08 &nbsp; — &nbsp; North Atlantic</small>
        <h1>Tide<br/><em>tables</em></h1>
        <p>One tidal cycle off the coast of Porto, drawn with two inks and a single repeating line.</p>
        <a href="/edition">Explore the print <span aria-hidden="true">↗</span></a>
      </section>
      <figure>
        <svg viewBox="0 0 540 590" role="img" aria-label="A coral sun over sweeping bands of blue ink">
          <rect width="540" height="590" fill="#1549cc"/>
          <circle cx="342" cy={152+progress*156} r="99" fill="#ff794f"/>
          <g data-wave transform={'translate(0 '+(-80*progress)+')'}>
            {#each Array(57) as _,i}
              <path d={wave(i,progress)}
                fill="none" stroke="#faf2dc" stroke-width={2+i*.05}/>
            {/each}
          </g>
        </svg>
        <figcaption><span>Fig. 08 &nbsp; / &nbsp; Ebb to flood</span><span>41°09′ N</span></figcaption>
      </figure>
    </div>
    <footer><span>Offset lithograph</span><div><i style:transform={'scaleX(' + (.05+.95*progress) + ')' }></i></div><span>50 × 70 cm</span></footer>
  </article>
</main>
<style>
  :global(body){margin:0;background:#faf6ec}
  main{height:192svh;color:#10264c;font:1rem Arial,sans-serif}
  main.still{height:auto}
  article{position:sticky;top:0;box-sizing:border-box;min-height:100svh;padding:0 5vw;display:grid;grid-template-rows:auto 1fr auto}
  header,footer,figcaption,a{display:flex;align-items:center;justify-content:space-between}
  header,footer{padding:1.1rem 0;border-bottom:1px solid}
  b{font:bold 1.85rem Georgia,serif;letter-spacing:-.06em}
  header span,small,footer,figcaption{font:.77rem monospace;text-transform:uppercase;letter-spacing:.04em}
  .spread{display:grid;grid-template-columns:1fr 1.1fr;align-items:center;gap:4vw;margin:3vh auto;width:min(100%,76rem)}
  h1{font:normal clamp(5rem,min(14vw,19vh),12rem)/.79 Georgia,serif;letter-spacing:-.075em;margin:.25em 0 .2em -.03em}
  em{color:#1549cc}
  p{font-size:clamp(1.05rem,1.5vw,1.4rem);line-height:1.4;max-width:30ch}
  figure{margin:auto;width:min(100%,61vh)}
  svg{display:block;width:100%}
  figcaption{margin-top:.7rem}
  a{background:#10264c;padding:0 1.2rem;min-height:3.3rem;max-width:14rem;text-decoration:none;color:white;margin-top:2rem}
  a:hover{background:#1549cc} a:focus-visible{outline:3px solid #1549cc;outline-offset:4px}
  a span{font-size:1.5rem}
  footer{border:0;border-top:1px solid;gap:1rem}
  footer div{height:2px;background:#dcd6c9;flex:1}
  i{display:block;height:100%;background:#1549cc;transform-origin:left}
  @media(max-width:680px){
    .spread{grid-template-columns:1fr;gap:1.35rem}
    h1{font-size:17.2vw;line-height:.95}br{display:none}em{margin-left:.15em}
    small,figcaption,footer,header span{font-size:.65rem;letter-spacing:0}
    header,footer{padding:.65rem 0} b{font-size:1.4rem}
    p{margin:.65rem 0;max-width:37ch;font-size:1rem}
    a{margin-top:.8rem;min-height:2.8rem;max-width:none}
    figure{width:min(100%,42svh)}
  }
  @media(max-height:710px){article{position:static}main{height:auto}}
</style>
