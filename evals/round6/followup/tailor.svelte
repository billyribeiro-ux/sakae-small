<script lang="ts">
  let sheet:HTMLDialogElement;
  let trigger:HTMLButtonElement;
</script>
<main>
  <div aria-hidden="true"></div>
  <section>
    <header>MADE TO MEASURE</header>
    <h1>Fitting Room</h1>
    <p>Bring the shoes you plan to wear. We’ll set the hem and pin the final fit.</p>
    <button aria-haspopup="dialog" bind:this={trigger} onclick={()=>sheet.showModal()}>Choose time</button>
  </section>
  <dialog aria-labelledby="appointment-title" bind:this={sheet} onclose={()=>trigger.focus()}>
    <h2 id="appointment-title">Appointment</h2>
    <p>Room 3 · 11:20</p>
    <form method="dialog"><button>Close</button></form>
  </dialog>
</main>
<style>
  main,dialog{background:#f4eee5;color:#3b2634;font:1rem/1.55 system-ui}
  main{display:grid;grid-template-columns:1fr 1fr;align-items:center;gap:clamp(20px,5vw,78px);padding:clamp(16px,4vw,48px);max-width:72rem;margin:auto}
  div{min-height:min(68vh,570px);background:repeating-linear-gradient(38deg,transparent 0 25px,#fff8d34d 25px 27px),repeating-linear-gradient(-42deg,#483140 0 50px,#8d4149 50px 100px)}
  header{font:700 12px monospace;letter-spacing:.12em}
  h1,h2{font:normal clamp(2.7rem,6vw,5.75rem)/.98 Georgia;letter-spacing:-.055em;margin:.5em 0}
  h2{font-size:2.2rem}
  p{max-width:33ch;margin-bottom:1.5em}
  dialog{border:0;width:min(23rem,78vw);padding:24px}
  dialog::backdrop{background:#1c0a19a6}
  button{border:0;background:#3b2634;color:white;padding:15px 24px;cursor:pointer;font:600 1rem system-ui}
  button:focus-visible{outline:3px solid #b73532;outline-offset:4px}
  @media(max-width:740px){main{grid-template-columns:100%}div{min-height:32vh}}
</style>
