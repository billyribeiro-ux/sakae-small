<script lang="ts">
  import { Tween } from 'svelte/motion';
  import { cubicOut } from 'svelte/easing';
  import { prefersReducedMotion } from 'svelte/motion';
  const uid = $props.id();
  const series = [
    [21,33,28,35,24,42,49,41,57,44,55,54,57,68,59,69,58,62,89,67,72,64,77,86],
    [47,40,52,31,42,36,28,31,52,51,63,56,42,47,41,62,58,63,51,71,58,76,85,79],
    [27,32,37,46,41,59,54,55,35,43,27,34,32,24,35,31,52,57,68,69,83,78,79,96]
  ];
  const periods = ['24 hours','7 days','30 days'];
  let selected = $state(0);
  let focus = $state(18);
  const samples = new Tween(series[0]);
  let current = $derived(series[selected]);
  let line = $derived(samples.current.map((y,i) => (i?'L':'M')+(i*30)+' '+(260-y*2.55)).join(' '));
  let total = $derived(current.reduce((a,b)=>a+b)*10);
  function change(i:number) {
    selected=i;
    void samples.set(series[i],{duration:prefersReducedMotion.current ? 0 : 420,easing:cubicOut});
  }
</script>
<section class="pulse" aria-label="Traffic analytics">
  <header><strong><svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true"><path d="M0 14h5l4-11 6 20 4-12 3 3h4" fill="none" stroke="#a0f8cd" stroke-width="3"/></svg>Relay</strong>
    <span>studio / production</span></header>
  <div class="main">
    <div class="top">
      <h2>Traffic overview</h2>
      <nav aria-label="Time period">{#each periods as period,i}
        <button type="button" aria-pressed={selected===i} onclick={()=>change(i)}>{period}</button>
      {/each}</nav>
    </div>
    <div class="stats">
      <div><span>Requests</span><b aria-live="polite">{total.toLocaleString('en-US')}</b></div>
      <div><span>Peak volume</span><b>{Math.max(...current)*10}</b></div>
      <div><span>Success rate</span><b>{[99.98,99.92,99.95][selected]}%</b></div>
    </div>
    <div class="key"><span>Requests per interval</span><output>Interval {focus+1} · {current[focus]*10} requests</output></div>
    <div class="chart">
      <svg viewBox="0 0 690 260" aria-hidden="true" preserveAspectRatio="none">
        <defs><linearGradient id={uid} x2="0" y2="1"><stop stop-color="#6fffc0" stop-opacity=".36"/><stop offset="1" stop-color="#6fffc0" stop-opacity=".005"/></linearGradient></defs>
        {#each [0,65,130,195,260] as y}<path d={'M0 '+y+'H690'} stroke="#364245" stroke-dasharray="4 4"/>{/each}
        <path d={line+' L690 260 H0Z'} fill={'url(#'+uid+')'}/>
        <path d={line} stroke="#8bf2c1" fill="none" stroke-width="2.5" vector-effect="non-scaling-stroke"/>
        <path d={'M'+focus*30+' 0v260'} stroke="#bccbc6" stroke-dasharray="3 4"/>
      </svg>
      <i style:left={focus/23*100+'%'} style:bottom={samples.current[focus]*2.55/260*100+'%'}></i>
      <input type="range" aria-label="Explore traffic by interval" aria-valuetext={current[focus]*10+' requests'} min="0" max="23" bind:value={focus}/>
    </div>
    <div class="axis"><span>{periods[selected]} ago</span><span>Now</span></div>
  </div>
</section>
<style>
  .pulse {container-type:inline-size;color:#f0f6f4;background:#0f1518;font:1rem/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
  .top,header,strong,nav,.key,.axis {display:flex;align-items:center;justify-content:space-between;gap:.7rem;flex-wrap:wrap}
  header {border-bottom:1px solid #31393c;padding:1.15rem 5%;color:#c0cacc;font: .85rem ui-monospace,monospace}
  strong {font:650 1.5rem system-ui;letter-spacing:-.06em;color:#f4fff9}
  .main {padding:5%}
  h2 {font:550 clamp(1.7rem,4cqw,2.35rem) system-ui;letter-spacing:-.05em;margin:0}
  nav {border:1px solid #394246;border-radius:.6rem;padding:.18rem;gap:.12rem}
  button {background:transparent;color:#bdc7ca;border:0;border-radius:.42rem;font:550 .86rem system-ui;padding:.5rem clamp(.48rem,1.4cqw,1.2rem);min-height:44px;cursor:pointer}
  button[aria-pressed=true] {background:#344046;color:white}
  button:hover {color:#8bf2c1}
  button:focus-visible,.chart:focus-within {outline:2px solid #8bf2c1;outline-offset:5px}
  .stats {display:grid;grid-template-columns:repeat(3,1fr);border-block:1px solid #303b3d;padding:1.6rem 0;margin:2.25rem 0}
  span {font-size:clamp(.74rem,1.55cqw,.95rem);color:#bac6c8}
  b {display:block;font-weight:500;font-size:clamp(1.35rem,4.7cqw,3rem);letter-spacing:-.045em;margin-top:.25rem}
  .stats>div+div {border-left:1px solid #303b3d;padding-left:4cqw}
  .key {margin:0 0 1.8rem}
  output {color:#8bf2c1;font:.82rem ui-monospace,monospace}
  .chart {position:relative;height:clamp(11rem,27cqw,18rem)}
  .chart svg {width:100%;height:100%;display:block}
  i {position:absolute;width:10px;height:10px;border-radius:50%;background:#8bf2c1;border:3px solid #0f1518;transform:translate(-50%,50%);box-shadow:0 0 0 6px #8bf2c11f}
  input {position:absolute;inset:0;margin:0;opacity:0;width:100%;height:100%;cursor:crosshair}
  .axis {margin-top:.85rem}
  @container(max-width:29rem){.stats {grid-template-columns:1fr;gap:.8rem}.stats>div {display:flex;justify-content:space-between;align-items:center}.stats>div+div {padding:0;border:none}}
</style>
