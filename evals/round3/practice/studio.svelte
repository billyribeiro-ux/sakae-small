<script lang="ts">
  let drawer: HTMLDialogElement
  let trigger: HTMLButtonElement
  function openSheet() {
    if (!drawer.open) drawer.showModal()
  }
</script>

<main>
  <header>KEEL LETTERPRESS <span>PROOF 04</span></header>
  <h1>Type Shop</h1>
  <section aria-label="Featured sort">
    <div class="type" aria-hidden="true">R<span>r</span></div>
    <p>Roman<br/>Black ink<br/>360 pt</p>
  </section>
  <footer>
    <div>Series No. 8<br/><i>Wood type</i></div>
    <button bind:this={trigger} aria-haspopup="dialog" onclick={openSheet}>Sorts <span aria-hidden="true">↗</span></button>
  </footer>
</main>
<dialog aria-labelledby="name" bind:this={drawer} onclose={() => trigger.focus()}>
  <form method="dialog"><button>Close</button></form>
  <h2 id="name">Type specimen</h2>
  <strong>River<br/>&amp; Rail</strong>
  <p>Roman · Upper and lower case</p>
  <p>Oil black on uncoated cream stock. Set the baseline with the first R. Proof once at light pressure before the edition.</p>
</dialog>

<style>
  :global(body){margin:0;background:#eee7d2;color:#191a18}
  main{box-sizing:border-box;max-width:1200px;margin:auto;padding:clamp(16px,4vw,56px);display:grid;grid-template-rows:auto auto 1fr auto;min-height:480px;height:100svh}
  header,footer{display:flex;align-items:center;justify-content:space-between}
  header,p{font:14px/1.5 monospace}
  header{padding-bottom:10px;border-bottom:2px solid}
  h1{font:bold clamp(58px,11vw,16vh)/.95 Georgia,serif;margin:.18em 0;letter-spacing:-.055em;word-spacing:.06em}
  section{background:#ac301b;color:#fff1dd;display:grid;position:relative;place-items:center;overflow:hidden}
  section p{position:absolute;right:16px;bottom:0;text-align:right}
  .type{font:bold min(40vw,40vh)/1 Georgia,serif;letter-spacing:-.09em;transform:rotate(-9deg) translate(-8%,-7%);color:#171813}
  .type span{color:#eee7d2;font-style:italic}
  footer{font:24px/1.05 Georgia,serif;margin-top:1rem;border-top:2px solid;padding-top:1rem}
  button{background:#191a18;color:#fff1dd;border:none;min-height:50px;padding:.8em 1.3em;font:600 18px system-ui;cursor:pointer}
  button span{margin-left:1em}
  button:focus-visible{outline:3px dashed #982313;outline-offset:4px}
  dialog{box-sizing:border-box;margin:auto 0 auto auto;background:#eee7d2;color:inherit;width:min(95vw,32rem);max-height:100dvh;border:0;border-left:5px solid;padding:clamp(24px,5vw,52px)}
  dialog::backdrop{background:#171612aa}
  form{text-align:right}
  h2{font:italic 32px Georgia,serif;padding-block:.5em;border-block:2px solid}
  strong{font:bold clamp(52px,16vw,100px)/.92 Georgia,serif;letter-spacing:-.06em;color:#962410}
  @media (prefers-reduced-motion:no-preference){
    dialog[open]{animation:unpack .21s ease-out}
    @keyframes unpack{from{transform:translateX(20%);opacity:0}}
  }
</style>

