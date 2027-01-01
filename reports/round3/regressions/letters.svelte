<script lang="ts">
  let trigger:HTMLButtonElement
  let details:HTMLDialogElement
</script>

<main>
  <header>POSTAL SERVICE / EXPRESS</header>
  <h1>Letters East</h1>
  <section><div class="card"><b>EX</b><p>Dispatch 402</p><strong>East Quay<br>Central Office</strong></div>
    <dialog bind:this={details} aria-labelledby="location" onclose={()=>trigger.focus()}>
      <h2 id="location">Window C</h2>
      <p>East Quay, central office<br>Ground floor, south entrance</p>
      <p>Contact the parcel desk at desk@example.test</p>
      <p>Monday to Friday · 08:00–17:00</p>
      <form method="dialog"><button>Close</button></form>
    </dialog></section>
  <footer><button aria-haspopup="dialog" bind:this={trigger} onclick={()=>details.showModal()}>Delivery</button><span>Collection</span></footer>
</main>

<style>
  :global(body){margin:0;background:#f8f4e8;color:#172e6a}
  main{margin:auto;height:100svh;min-height:490px;padding:4vmin;box-sizing:border-box;max-width:1240px;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:16px}
  header,footer{border-top:1px solid;padding-top:16px;display:flex;align-items:center;justify-content:space-between;gap:10px;font:14px monospace;flex-wrap:wrap}
  h1{font:clamp(48px,9vw,13vh)/1 Georgia,serif;letter-spacing:-.05em;margin:0}
  section{display:grid;place-items:center;min-height:0;position:relative}
  button{padding:14px 22px;cursor:pointer;border:0;border-radius:3px;font:600 17px system-ui;background:#172e6a;color:#f8f4e8}
  button:focus-visible{outline:3px dashed #172e6a;outline-offset:4px}
  .card{box-sizing:border-box;width:min(92%,660px);padding:clamp(24px,5vw,68px);border:9px solid;border-image:repeating-linear-gradient(45deg,#aa3224 0 15px,#fff 15px 30px,#1c3677 30px 45px,#fff 45px 60px) 9;font:clamp(18px,3vw,28px)/1.35 monospace;transform:rotate(-3deg)}
  b{float:right;border:2px dashed;padding:9px}
  dialog{background:#f8f4e8;color:inherit;border:2px solid;box-sizing:border-box;width:min(92vw,420px);padding:28px;overflow-wrap:anywhere;font:18px/1.4 system-ui}
  dialog::backdrop{background:#172e6abb}
</style>

