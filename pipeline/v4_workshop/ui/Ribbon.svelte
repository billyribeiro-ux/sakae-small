<script lang="ts">
  import { onMount } from 'svelte'
  import { gsap } from 'gsap'
  import { ScrollTrigger } from 'gsap/ScrollTrigger'
  import Lenis from 'lenis'

  let story: HTMLElement
  let track: HTMLDivElement
  const stops=['Origami','Wind','Descent','Landing']
  onMount(()=>{
    gsap.registerPlugin(ScrollTrigger)
    const media=gsap.matchMedia(story)
    media.add('(prefers-reduced-motion: no-preference)',()=>{
      const scroller=new Lenis({autoRaf:false,lerp:.115})
      const drive=(seconds:number)=>scroller.raf(seconds*1000)
      const update=()=>ScrollTrigger.update()
      scroller.on('scroll',update)
      gsap.ticker.add(drive)
      const tween=gsap.to(track,{
        x:()=>-(track.scrollWidth-story.clientWidth),
        ease:'none',
        scrollTrigger:{trigger:story,start:'top top',end:'bottom bottom',scrub:true,invalidateOnRefresh:true}
      })
      const reflow=new ResizeObserver(()=>{scroller.resize();ScrollTrigger.refresh()})
      reflow.observe(story)
      return ()=>{
        reflow.disconnect()
        tween.scrollTrigger?.kill()
        gsap.ticker.remove(drive)
        scroller.off('scroll',update)
        scroller.destroy()
      }
    })
    return ()=>media.revert()
  })
</script>

<section bind:this={story} aria-label="Paper flight">
  <div class="window">
    <div bind:this={track} class="ribbon">
      {#each stops as stop,i}
        <article>
          <header>PAPER FLIGHT / 0{i+1}</header>
          <svg viewBox="0 0 400 300" aria-hidden="true">
            <g transform={'rotate('+(i*19-33)+' 200 150)'}>
              <path fill="#a7d3ff" d="M35 125 372 38 129 180Z"/>
              <path fill="#387df4" d="M129 180 372 38 158 263Z"/>
              <path fill="#fff9d6" d="M167 187 372 38 233 248Z"/>
            </g>
          </svg>
          <h2>{stop}</h2>
        </article>
      {/each}
    </div>
  </div>
</section>
<style>
  @import "lenis/dist/lenis.css";
  section{background:#0b1a32;color:#fcf4dd}
  article{box-sizing:border-box;display:grid;align-content:space-between;padding:6vw;min-height:80svh}
  header{font:.85rem monospace;letter-spacing:.18em}
  svg{display:block;width:min(78vw,62vh);margin:auto}
  h2{margin:0;font:600 clamp(3rem,12vw,9rem)/1 system-ui;letter-spacing:-.06em}
  @media(prefers-reduced-motion:no-preference){
    section{height:400svh}
    .window{position:sticky;top:0;overflow:clip;height:100svh}
    .ribbon{display:flex}
    article{flex:0 0 100%;height:100svh}
  }
</style>
