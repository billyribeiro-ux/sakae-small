<script lang="ts">
  let snap=$state(false);
</script>
<main>
  <small>COMPOSITION &nbsp; / &nbsp; 07</small>
  <h1>Baseline Grid</h1>
  <div class={{aligned:snap}}>
    <span aria-hidden="true">Ag</span>
  </div>
  <footer>
    <button onclick={()=>snap=!snap}>{snap?'Snap off':'Snap on'}</button>
    <output>{snap?'Aligned':'Freeform'}</output>
  </footer>
</main>
<style>
  main{background:#e4eafb;color:#151f60;max-width:49rem;margin:auto;padding:clamp(16px,4vw,56px);font:16px system-ui}
  small{font:600 12px monospace}
  h1{font:normal clamp(2.4rem,8vw,5.5rem)/1 Georgia,serif;letter-spacing:-.06em;margin:.3em 0}
  div{background:repeating-linear-gradient(#819bdb 0 1px,transparent 1px 32px);height:224px;overflow:hidden}
  span{display:inline-block;margin:8px 0 0 24px;font:158px/1.2 Georgia,serif;letter-spacing:-.08em;transform:translate(12px,6px) rotate(-9deg)}
  .aligned span{transform:translateY(8px)}
  footer{display:flex;gap:1.25em;align-items:center;margin-top:16px;flex-wrap:wrap}
  button{background:#222e92;color:white;font:600 1rem system-ui;padding:14px 20px;border:0;cursor:pointer}
  button:focus-visible{outline:3px solid #a3351f;outline-offset:3px}
  @media(prefers-reduced-motion:no-preference){span{transition:transform .26s cubic-bezier(.16,.72,.3,1)}}
</style>
