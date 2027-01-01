<script lang="ts">
  import {onMount} from 'svelte'
  import {gsap} from 'gsap'
  const chapters=['Soundings','Headland','Horizon']
  let stage:HTMLElement
  let run=$state(0)
  let repeat=()=>{}
  onMount(()=>{
    const media=gsap.matchMedia(stage)
    media.add('(prefers-reduced-motion: no-preference)',()=>{
      const scene=gsap.context(()=>{
        const intro=gsap.timeline()
          .from('h1',{opacity:0,yPercent:65,duration:.5,ease:'power3.out'})
          .from('li',{opacity:0,x:24,duration:.4,stagger:.08},'-=.22')
        repeat=()=>{ intro.restart();run++ }
      },stage)
      return ()=>{repeat=()=>{};scene.revert()}
    })
    return ()=>media.revert()
  })
</script>

<section bind:this={stage}>
  <p>RADIO / 19° N</p>
  <h1>Beacon</h1>
  <ol>{#each chapters as c}<li>{c}</li>{/each}</ol>
  <button type="button" onclick={()=>repeat()}>Replay introduction</button>
  <output>{run}</output>
</section>
<style>
  section{color:#271d23;background:#f4e359;padding:6vw;min-height:100svh;font-family:system-ui;overflow:clip}
  h1{font:bold clamp(3.6rem,17vw,16rem)/1 system-ui;letter-spacing:-.075em;margin:12vh 0 4rem}
  p,li{font:1.1rem monospace;letter-spacing:.08em}
  li{border-top:1px solid;padding:1rem 0}
  button{font:inherit;color:inherit;background:none;min-height:48px;border:1px solid;padding:0 1rem}
  button:focus-visible{outline:3px solid black;outline-offset:4px}
  @media(prefers-reduced-motion:reduce){button,output{display:none}}
</style>
