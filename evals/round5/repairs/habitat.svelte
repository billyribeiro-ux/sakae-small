<script lang="ts">
  const heading=$props.id()
  let modal: HTMLDialogElement
  let trigger: HTMLButtonElement
</script>
<main>
  <header>Field maps &nbsp; / &nbsp; Marsh birds</header>
  <svg viewBox="0 0 680 280" role="img" aria-label="Reeds against the pale early sun">
    <rect width="680" height="280" fill="#a6ccbc"/>
    <circle cx="406" cy="128" r="104" fill="#ffdfa4"/>
    <path fill="#426752" d="M0 159Q144 138 278 182T680 131V201H0Z"/>
    <path fill="#639586" d="M0 193H680V280H0Z"/>
    {#each Array(25) as _,i}
      <path d={'M'+((i*197)%680)+' 280 q15 -50 '+(i%5*8-18)+' '+(-65-(i*31)%140)} fill="none" stroke="#1b4937" stroke-width={2+i%4}/>
    {/each}
  </svg>
  <h1>Wetlands</h1>
  <p>Listen for the first calls of the reed warblers from the sheltered lookout.</p>
  <button bind:this={trigger} aria-haspopup="dialog" onclick={()=>modal.showModal()}>Bird hide</button>
</main>
<dialog bind:this={modal} aria-labelledby={heading} onclose={()=>trigger.focus()}>
  <h2 id={heading}>Lookout A</h2>
  <p>Approach via Reed path. The hide opens at 06:30.</p>
  <form method="dialog"><button>Close</button></form>
</dialog>

<style>
  :global(body){margin:0;background:#fcf4df;color:#173b27}
  main{max-width:850px;margin:auto;padding:clamp(18px,5vw,64px)}
  header{font:600 .8rem monospace;text-transform:uppercase;letter-spacing:.12em;padding:1em 0}
  svg{width:100%;max-height:40svh}
  h1,h2{font:400 clamp(3rem,9vw,6rem)/.98 Georgia,serif;letter-spacing:-.04em;margin:.3em 0}
  h2{font-size:2rem}
  p{font:1rem/1.55 system-ui;max-width:46ch}
  button{background:#173b27;color:#fcf4df;min-height:48px;padding:.85em 1.7em;border:none;border-radius:4px;cursor:pointer;font:600 16px system-ui}
  button:focus-visible{outline:3px solid #a33317;outline-offset:4px}
  dialog{box-sizing:border-box;width:min(90vw,435px);background:#fcf4df;color:#173b27;border:0;padding:2rem}
  dialog::backdrop{background:rgb(9 39 29 / .65)}
</style>
