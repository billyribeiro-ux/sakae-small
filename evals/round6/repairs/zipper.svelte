<script lang="ts">
  import { onMount } from 'svelte';
  import { gsap } from 'gsap';
  let open=$state(false);
  let pull:SVGGElement;
  let gap:SVGPathElement;
  let update=()=>{};
  onMount(()=>{
    const position={y:0};
    const calm=matchMedia('(prefers-reduced-motion: reduce)');
    function paint(){
      const amount=position.y;
      pull.setAttribute('transform','translate(0 '+(amount*245)+')');
      gap.setAttribute('d','M'+(240-68*amount)+' 24 L240 '+(32+245*amount)+' L'+(240+68*amount)+' 24Z');
    }
    const tween=gsap.to(position,{y:1,duration:.65,paused:true,onUpdate:paint,ease:'power1.inOut'});
    update=()=>{
      if(calm.matches){tween.pause().progress(Number(open));paint()}
      else if(open)tween.play();
      else tween.reverse();
    };
    calm.addEventListener('change',update);
    return ()=>{calm.removeEventListener('change',update);tween.kill()};
  });
</script>
<main>
  <small>OUTPOST / FIELD TEST 08</small>
  <h1>Trail Pack</h1>
  <svg role="img" aria-label="Olive canvas pack with amber zipper pull" viewBox="0 0 480 380">
    <defs>
      <pattern id="weft" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M0 0h7v7" fill="none" stroke="#aeac83" stroke-width="1.5"/></pattern>
      <pattern id="teeth" width="22" height="12" patternUnits="userSpaceOnUse"><rect width="20" height="9" fill="#e0c891" rx="3"/></pattern>
    </defs>
    <rect width="480" height="380" fill="#c7c4a6"/>
    <path d="M54 380V120Q54 24 150 24H330Q426 24 426 120V380" fill="#4c573a"/>
    <path d="M80 380V128Q80 45 162 45H318Q400 45 400 128V380" fill="url(#weft)" stroke="#d2c5a5" stroke-width="2" stroke-dasharray="6 7"/>
    <path d="M240 24V380" stroke="#252b23" stroke-width="48"/>
    <rect x="220" y="24" width="40" height="356" fill="url(#teeth)"/>
    <path bind:this={gap} fill="#1a211d" d="M240 24V32Z"/>
    <g bind:this={pull}>
      <rect x="216" y="27" width="48" height="53" rx="12" fill="#271c11"/>
      <rect x="225" y="35" width="30" height="65" rx="11" fill="#f49b36"/>
      <rect x="233" y="48" width="14" height="39" rx="7" fill="#58331b"/>
      <path d="M240 77L231 113M240 77L248 114" stroke="#e7591d" stroke-width="7"/>
    </g>
  </svg>
  <footer>
    <button aria-pressed={open} onclick={()=>{open=!open;update()}}>Unzip</button>
    <output>{open?'Zip released':'Sealed'}</output>
  </footer>
</main>
<style>
  main{background:#f0e9d4;color:#263020;max-width:52rem;margin:auto;padding:clamp(14px,4vw,46px);font:16px system-ui}
  h1{margin:.18em 0;font:900 clamp(2.7rem,8vw,6rem)/1 system-ui;letter-spacing:-.07em}
  small,output{font:700 .85rem ui-monospace,monospace}
  svg{width:100%;max-height:50svh;display:block;background:#c7c4a6}
  footer{display:flex;align-items:center;gap:22px;margin-top:18px}
  button{padding:15px 28px;border:0;background:#293420;color:white;font:600 1rem system-ui;cursor:pointer}
  button:focus-visible{outline:3px solid #ae441d;outline-offset:3px}
</style>
