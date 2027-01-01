<script lang="ts">
  let opener:HTMLButtonElement;
  let sheet:HTMLDialogElement;
  const panels=Array.from({length:40},(_,i)=>25+65*Math.abs(Math.sin(.37*i)*Math.cos(.18*i)));
</script>
<main>
  <header>ROOMS &nbsp; / &nbsp; RECORDING</header>
  <h1>Timing Room</h1>
  <div class="spectrum" aria-hidden="true">
    {#each panels as level,i (i)}
      <span style:height={level+'%'}></span>
    {/each}
  </div>
  <footer>
    <div>Two-person recording suite<br>Friday &nbsp; · &nbsp; 15:00</div>
    <button aria-haspopup="dialog" bind:this={opener} onclick={()=>sheet.showModal()}>Reserve</button>
  </footer>
  <dialog aria-labelledby="room" bind:this={sheet} onclose={()=>opener.focus()}>
    <header>RESERVATION PREVIEW</header>
    <h2 id="room">Booth 5</h2>
    <p>Friday, 15:00–15:45</p>
    <p>45 minutes · Two seats</p>
    <form method="dialog"><button>Close</button></form>
  </dialog>
</main>
<style>
  main{font:16px/1.45 system-ui;background:#211d1b;color:#ede7d9;padding:clamp(18px,4vw,52px);max-width:55rem;margin:auto}
  header{font:700 .8rem ui-monospace,monospace;color:#ffbb63}
  h1,h2{font:500 clamp(2.5rem,8vw,6rem)/1 Georgia,serif;letter-spacing:-.055em;margin:.32em 0}
  h2{font-size:2.5rem}
  .spectrum{height:clamp(175px,28vw,290px);display:flex;align-items:center;gap:1%;background:#342e27;padding:0 5%}
  span{flex:1;background:linear-gradient(#ff8245,#fbda92)}
  footer{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;padding-top:22px}
  button{border:0;padding:14px 24px;background:#ffbb63;color:#211d1b;font:700 1rem system-ui;cursor:pointer}
  button:focus-visible{outline:3px solid white;outline-offset:4px}
  dialog{width:min(88vw,27rem);box-sizing:border-box;border:1px solid #857464;padding:28px;background:#211d1b;color:#ede7d9}
  dialog::backdrop{background:#0f0b09cd}
  @media(prefers-reduced-motion:no-preference){dialog[open]{animation:reveal .16s ease-out}@keyframes reveal{from{opacity:0;transform:translateY(12px)}}}
</style>
