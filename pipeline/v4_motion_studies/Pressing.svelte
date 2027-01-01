<script lang="ts">
  import { onMount } from 'svelte'
  import { gsap } from 'gsap'

  const titles = [
    {name:'Fugue',artist:'Mira Salvat',tone:'#edff38',ink:'#21231e',sleeve:'#1b3abc',length:'41′ 12″'},
    {name:'Balsa',artist:'Juno Colet',tone:'#ff8256',ink:'#31132d',sleeve:'#511248',length:'36′ 50″'},
    {name:'Drift',artist:'Somi Voss',tone:'#ace2ff',ink:'#152148',sleeve:'#cf3221',length:'52′ 03″'}
  ]
  let selected=$state(0)
  let record=$derived(titles[selected])
  let pose=$state(0)
  let direct=(index:number)=>{ pose=index }
  function cue(index:number) {
    selected=index
    direct(index)
  }
  onMount(()=>{
    const mq=matchMedia('(prefers-reduced-motion: reduce)')
    const head={value:pose}
    let tween:gsap.core.Tween | undefined
    function sync() {
      tween?.kill()
      pose=head.value=selected
    }
    direct=index=>{
      if(mq.matches) { sync(); return }
      tween?.kill()
      tween=gsap.to(head,{value:index,duration:.72,ease:'power3.inOut',
        onUpdate:()=>{pose=head.value},onComplete:sync})
    }
    mq.addEventListener('change',sync)
    return ()=>{tween?.kill();mq.removeEventListener('change',sync)}
  })
</script>

<section style:--paper={record.tone} style:--ink={record.ink} data-position={pose}>
  <header><b><i></i> Cutroom</b><span>12″ &nbsp; STEREO</span></header>
  <div class="grid">
    <div class="label" aria-live="polite" aria-atomic="true">
      <small>CR — 00{selected+1} &nbsp; / &nbsp; {record.length}</small>
      <h1>{record.name}</h1>
      <p>{record.artist}</p>
    </div>
    <div class="art" aria-hidden="true">
      <div class="disc" style:transform={`translateX(`+(11*Math.sin(Math.PI*pose))+`%) rotate(`+(pose*316)+`deg)`}></div>
      <svg viewBox="0 0 360 360" style:background={record.sleeve}>
        {#each Array(27) as _,i}
          {const offset = $derived(i/27 * Math.PI*2)}
          {const spread = $derived(63+14*Math.sin(3*offset+pose*3.4))}
          <ellipse cx={180+Math.sin(offset)*spread} cy={180+Math.cos(offset)*spread} rx={25+pose*8} ry="71"
            transform={`rotate(`+(i*40+pose*87)+` 180 180)`} stroke={record.tone} stroke-width="2.4" fill="none"/>
        {/each}
        <g fill={record.tone} font-family="monospace" font-size="9">
          <text x="15" y="23">CUTROOM®</text>
          <text x="345" y="23" text-anchor="end">CR—00{selected+1}</text>
          <text x="15" y="344">{record.artist.toUpperCase()}</text>
          <text x="345" y="344" text-anchor="end">{record.name.toUpperCase()}</text>
        </g>
      </svg>
    </div>
  </div>
  <nav aria-label="Browse pressings">
    {#each titles as album,i}
      <button aria-pressed={selected===i} onclick={()=>cue(i)}><span>0{i+1}</span> {album.name}</button>
    {/each}
  </nav>
</section>

<style>
  section {color:var(--ink);background:var(--paper);padding:3.8vh 4vw;min-height:100svh;display:grid;grid-template-rows:auto 1fr auto;gap:4vh;font:700 14px/1 Arial,sans-serif}
  header,nav,header b {display:flex;justify-content:space-between;align-items:center}
  header b {gap:.4em;font-size:clamp(23px,2.7vw,54px);letter-spacing:-.07em}
  i {width:.77em;aspect-ratio:1;border-radius:50%;background:radial-gradient(circle,transparent 13%,currentColor 14%)}
  .grid {display:grid;grid-template-columns:43% 57%;align-items:center}
  small,header span,button span {font:600 clamp(11px,1.06vw,19px)/1.4 monospace}
  h1 {font:900 12.85vw/.96 Arial;letter-spacing:-.072em;margin:.09em 0 .14em -.055em}
  p {font-size:clamp(26px,3.8vw,82px);letter-spacing:-.075em;margin:0}
  .art {position:relative;max-width:min(100%,79vh)}
  svg,.disc {width:70%;aspect-ratio:1;display:block}
  svg {position:relative;box-shadow:4px 12px 24px #10132344}
  .disc {position:absolute;right:3%;top:2%;width:67%;border-radius:50%;background:
    radial-gradient(circle,var(--paper) 1%,#19191d 1.2% 3%,var(--paper) 3% 26%,transparent 26.2%),
    repeating-radial-gradient(circle,#0000 0 2px,#0007 3px 4px),
    conic-gradient(from 1turn,#121113,#51514d 11%,#111014 27% 40%,#202025 48%,#08090b 54%,#626266 67%,#141418 83%,#121113)}
  nav {gap:1.4vw}
  button {border:0;border-top:2px solid;color:inherit;cursor:pointer;flex:1;background:none;text-align:left;font:inherit;font-size:clamp(16px,2vw,36px);padding:.9em .5em;min-height:48px;letter-spacing:-.055em}
  button span {margin-right:.8em;letter-spacing:0}
  button[aria-pressed=true] {background:var(--ink);color:var(--paper);border-color:var(--ink)}
  button:focus-visible {outline:3px dashed var(--ink);outline-offset:4px}
  @media(max-aspect-ratio:1/1) {
    .grid {grid-template-columns:1fr;align-content:center;gap:4vh}
    h1 {font-size:29vw}
    .art {width:min(100%,54vh);margin:auto}
    button span {display:block;margin:0 0 .25em}
  }
</style>
