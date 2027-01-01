<script lang="ts">
  import { onMount } from 'svelte'
  import { gsap } from 'gsap'
  let sent=$state(false)
  let letter: SVGGElement
  let reverse=()=>{}
  onMount(()=>{
    const preference=matchMedia('(prefers-reduced-motion: reduce)')
    const tween=gsap.to(letter,{x:335,duration:.65,ease:'power2.inOut',paused:true})
    function finish(){tween.pause().progress(Number(sent))}
    reverse=()=>{
      sent=!sent
      if(preference.matches)finish()
      else if(sent)tween.play()
      else tween.reverse()
    }
    preference.addEventListener('change',finish)
    return ()=>{
      preference.removeEventListener('change',finish)
      tween.kill()
    }
  })
</script>
<main>
  <b>MAIL / 08</b>
  <h1>Dispatch</h1>
  <svg viewBox="0 0 560 276" role="img" aria-label="Envelope and conveyor">
    <rect width="560" height="276" fill="#c5dcd8"/>
    <rect x="28" y="176" width="504" height="61" rx="30" fill="#1d3141"/>
    {#each Array(12) as _,i}
      <circle cx={56+i*40.6} cy="206" r="15" fill="#80969c"/>
    {/each}
    <g bind:this={letter}>
      <rect x="42" y="73" width="138" height="94" rx="4" fill="#f1e7cf"/>
      <path d="M42 73L111 126 180 73Z" fill="#ba402c"/>
      <path d="M42 167L94 115M180 167L128 115" stroke="#cf9d81" stroke-width="2"/>
      <circle cx="111" cy="126" r="9" fill="#eaa534"/>
    </g>
  </svg>
  <button aria-pressed={sent} onclick={()=>reverse()}>Send</button>
  <output>{sent?'Delivered':'On belt'}</output>
</main>
<style>
  :global(body){margin:0;background:#f6f3e9;color:#1d3141}
  main{max-width:760px;margin:auto;padding:clamp(18px,5vw,56px);font:600 15px system-ui}
  h1{font-size:clamp(3rem,11vw,6.5rem);margin:.2em 0;letter-spacing:-.035em}
  svg{width:100%;display:block;margin-bottom:1.6em}
  button{padding:1em 2em;margin-right:1em;border:0;border-radius:3em;background:#932e21;color:white;font:inherit;cursor:pointer}
  button:focus-visible{outline:3px solid #1d3141;outline-offset:5px}
</style>
