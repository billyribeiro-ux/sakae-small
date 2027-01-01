<script lang="ts">
  import { tick, onMount } from 'svelte'
  import gsap from 'gsap'
  import { Flip } from 'gsap/Flip'
  const films=['Tidal','Capsule','Infrared','Lichen','Flare','Amber']
  let strip:HTMLDivElement
  let columns=$state(true)
  let pending=0
  let motion: gsap.core.Timeline | undefined
  function finish() {
    motion?.progress(1).kill()
    motion=undefined
  }
  onMount(()=>{
    gsap.registerPlugin(Flip)
    const pref=matchMedia('(prefers-reduced-motion: reduce)')
    pref.addEventListener('change',finish)
    return ()=>{pending++;finish();pref.removeEventListener('change',finish)}
  })
  async function rearrange(){
    finish()
    const serial=++pending
    const before=matchMedia('(prefers-reduced-motion: reduce)').matches ? null :
      Flip.getState(Array.from(strip.children))
    columns=!columns
    await tick()
    if(serial!==pending || !before || matchMedia('(prefers-reduced-motion: reduce)').matches)return
    motion=Flip.from(before,{duration:.46,ease:'power3.inOut',scale:true,stagger:.018})
  }
</script>

<main>
  <header>
    <h1>Proofs</h1>
    <button type="button" onclick={rearrange} aria-pressed={columns}>Grid view</button>
  </header>
  <div class={['set',{grid:columns}]} bind:this={strip}>
    {#each films as film,i (film)}
      <article style:--hue={String(i*49+22)}>
        <strong>{film}</strong><small>0{i+1}</small>
      </article>
    {/each}
  </div>
</main>
<style>
  main{background:#efede5;color:#242424;font-family:system-ui;padding:clamp(1rem,4vw,3rem);min-height:100svh}
  header,article{display:flex;align-items:center;justify-content:space-between}
  h1{font:500 clamp(2.6rem,7vw,5rem)/1 Georgia,serif;margin:1rem 0 2rem}
  button{background:none;color:inherit;border:1px solid;padding:0 1rem;min-height:46px}
  button[aria-pressed=true]{background:#242424;color:white}
  button:focus-visible{outline:3px solid #2142cc;outline-offset:4px}
  .set{display:grid;gap:12px}
  .grid{grid-template-columns:repeat(3,minmax(0,1fr))}
  article{padding:1rem;align-items:end;min-height:2.4rem;background:linear-gradient(120deg,oklch(.8 .14 var(--hue)),oklch(.92 .06 var(--hue)))}
  .grid article{min-height:clamp(7rem,19vw,18rem);align-items:start;flex-direction:column}
  small{font:1rem monospace}
  @media(max-width:650px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
