<script lang="ts">
  import { onMount } from 'svelte';
  import { gsap } from 'gsap';
  let moved=$state(false);
  let cursor:SVGGElement;
  let update=()=>{};
  onMount(()=>{
    const offset={p:0};
    const draw=()=>cursor.setAttribute('transform','translate('+offset.p+' 0)');
    const tween=gsap.to(offset,{p:500,duration:.65,ease:'power1.inOut',paused:true,onUpdate:draw});
    const calm=matchMedia('(prefers-reduced-motion: reduce)');
    update=()=>{
      if(calm.matches){tween.pause().progress(+moved);draw()}
      else if(moved)tween.play();
      else tween.reverse();
    };
    calm.addEventListener('change',update);
    return ()=>{tween.kill(); calm.removeEventListener('change',update)};
  });
</script>
<main>
  <header>LABORATORY TOOLS &nbsp; / &nbsp; 01</header>
  <h1>Slide Rule</h1>
  <svg role="img" aria-label="Graduated rule with a translucent red cursor" viewBox="0 0 640 320">
    <rect width="640" height="320" fill="#d3cbb6"/>
    <rect x="21" y="85" width="598" height="166" fill="#625846" rx="10"/>
    <rect x="21" y="77" width="598" height="162" fill="#fff4d8" rx="10"/>
    {#each Array(101) as _,i (i)}
      <path stroke="#222123" stroke-width={i%10?1:3} d={'M'+(70+5*i)+' 77v'+(i%10?(i%5?19:32):48)}/>
    {/each}
    {#each Array(11) as _,n (n)}
      <text x={70+50*n} y="162" text-anchor="middle" fill="#282521" font-size="23">{n}</text>
    {/each}
    <path d="M70 198H570" stroke="#222123" stroke-width="4"/>
    <g bind:this={cursor}>
      <rect x="35" y="60" width="70" height="194" rx="5" stroke="#933921" fill="#f74920" fill-opacity=".38" stroke-width="4"/>
      <path d="M70 60V253" stroke="#bd270e" stroke-width="4"/>
    </g>
  </svg>
  <footer><button aria-pressed={moved} onclick={()=>{moved=!moved;update()}}>Measure</button><output>{moved?'Mark reached':'At zero'}</output></footer>
</main>
<style>
  main{font:700 .9rem monospace;padding:clamp(16px,3.9vw,48px);margin:auto;max-width:57rem;background:#ede6d8;color:#21201d}
  h1{font:650 clamp(2.9rem,9vw,7rem)/1 system-ui;letter-spacing:-.07em;margin:.25em 0}
  svg{display:block;width:100%}
  footer{display:flex;align-items:center;gap:16px;flex-wrap:wrap;padding-top:20px}
  button{background:#21201d;color:#fff5dc;padding:15px 22px;font:600 1rem system-ui;border:0;cursor:pointer}
  button:focus-visible{outline:3px solid #b42e12;outline-offset:3px}
</style>
