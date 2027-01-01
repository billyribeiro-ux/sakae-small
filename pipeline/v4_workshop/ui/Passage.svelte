<script lang="ts">
  import { onMount, tick } from 'svelte'
  const prints=[
    {name:'Harbour',number:'01',ink:'#f4b944',tray:'#092d41'},
    {name:'Hillside',number:'02',ink:'#dadb8a',tray:'#203d2e'},
    {name:'Nocturne',number:'03',ink:'#ef9ebd',tray:'#271a39'}
  ]
  let index=$state(0)
  let art=$derived(prints[index])
  let list: HTMLDivElement
  let ticket=0
  let transition: ViewTransition | undefined
  onMount(()=>{
    const media=matchMedia('(prefers-reduced-motion: reduce)')
    const cancel=()=>transition?.skipTransition()
    media.addEventListener('change',cancel)
    return ()=>{ ++ticket; cancel(); media.removeEventListener('change',cancel) }
  })
  function choose(next:number){
    const intent=++ticket
    transition?.skipTransition()
    const swap=async()=>{
      if(intent!==ticket)return
      index=next
      await tick()
      if(intent===ticket) list.querySelectorAll('button')[next]?.focus({preventScroll:true})
    }
    if(!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches){
      void swap()
      return
    }
    const active=document.startViewTransition(swap)
    transition=active
    void active.ready.catch(()=>{})
    void active.finished.catch(()=>{}).finally(()=>{if(active===transition)transition=undefined})
  }
  function move(event:KeyboardEvent){
    const button=(event.target as Element).closest('button')
    if(!button)return
    const at=Number(button.dataset.at)
    const total=prints.length
    const keys:Record<string,number>={Home:0,End:total-1,ArrowLeft:(at+total-1)%total,ArrowRight:(at+1)%total}
    if(!Object.hasOwn(keys,event.key))return
    event.preventDefault()
    const next=keys[event.key]
    list.querySelectorAll('button')[next].focus()
    choose(next)
  }
</script>

<div class="book" style:--ink={art.ink} style:--tray={art.tray}>
  <div bind:this={list} role="tablist" tabindex="-1" aria-label="Coastal prints" onkeydown={move}>
    {#each prints as print,i}
      <button role="tab" data-at={i} id={'print-'+i} tabindex={i===index?0:-1}
        aria-controls="proof" aria-selected={i===index} onclick={()=>choose(i)}>{print.name}</button>
    {/each}
  </div>
  <div id="proof" role="tabpanel" aria-labelledby={'print-'+index} tabindex="0">
    <small>PROOF {art.number} / 03</small>
    <svg viewBox="0 0 600 320" aria-hidden="true">
      <circle cx={400-index*108} cy={118+index*18} r="90" fill="currentColor"/>
      {#each Array(14) as _,i}
        <path d={'M-20'+' '+(180+i*12)+' q 180 '+(-120+index*48)+' 340 0 t 340 0'} stroke="currentColor" stroke-width="5" fill="none" />
      {/each}
    </svg>
    <h1>{art.name}</h1>
  </div>
</div>
<style>
  .book{background:var(--tray);color:var(--ink);padding:clamp(.8rem,4vw,4rem);min-height:100svh}
  [role=tablist]{display:flex;gap:1rem;flex-wrap:wrap;margin-bottom:2rem}
  button{border:none;background:none;color:inherit;font:1rem system-ui;padding:0;min-height:46px}
  [aria-selected=true]{box-shadow:inset 0 -2px}
  :focus-visible{outline:2px solid currentColor;outline-offset:3px}
  #proof{view-transition-name:coastal-print}
  small{font:.8rem monospace;letter-spacing:.18em}
  svg{height:54svh;display:block;width:min(100%,58rem);margin:auto}
  h1{font:400 clamp(2.7rem,13vw,11rem)/1 Georgia,serif;margin:0;letter-spacing:-.06em}
  @media(prefers-reduced-motion:no-preference){
    :global(::view-transition-new(coastal-print)){animation:lift .38s cubic-bezier(.2,.8,.2,1)}
    @keyframes lift{from{clip-path:inset(95% 0 0);opacity:.25}to{clip-path:inset(0);opacity:1}}
  }
</style>
