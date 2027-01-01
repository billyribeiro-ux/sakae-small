<script lang="ts">
  const inks=[
    {label:'Ash',count:5,ink:'#534d50'},
    {label:'Clay',count:12,ink:'#a3371f'},
    {label:'Pine',count:9,ink:'#164331'}
  ]
  let selected=$state(inks[0])
</script>
<main>
  <h1>Pigment Index</h1>
  <nav aria-label="Select ink">
    {#each inks as ink (ink.label)}
      <button style:background={ink.ink} aria-pressed={selected.label===ink.label} onclick={()=>selected=ink}>
        {ink.label}
      </button>
    {/each}
  </nav>
  <section style:color={selected.ink}>
    <output>{selected.label} {selected.count}</output>
    <div aria-hidden="true">
      {#each Array(selected.count) as _,i}<i style:transform={'rotate('+(i*9-14)+'deg)'}></i>{/each}
    </div>
  </section>
</main>
<style>
  :global(body){margin:0;background:#fbf5e9;color:#29201a}
  main{margin:5vh auto;max-width:670px;padding:clamp(18px,5vw,54px)}
  h1{font:normal clamp(2rem,8.8vw,4.8rem)/1.1 Georgia,serif}
  nav{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
  button{color:white;font:600 16px system-ui;padding:1em .3em;border:none;cursor:pointer}
  button[aria-pressed=true]{outline:2px solid #29201a;outline-offset:3px}
  button:focus-visible{box-shadow:inset 0 0 0 4px #f7cc4d}
  section{margin-top:2.5rem}
  output{font:500 clamp(2rem,8vw,4rem) system-ui}
  div{display:flex;flex-wrap:wrap;gap:1.4rem;margin-top:2rem}
  i{width:38px;height:46px;background:currentColor;border-radius:40% 60% 50% 38%}
</style>
