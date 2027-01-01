<script>
  let reserved = $state(false);
</script>

<main>
  <p class="date">Saturday &nbsp; 14.00 – 16.00</p>
  <h1>Paper Lab</h1>
  <div class="sheets" aria-hidden="true"></div>
  <h2>Fold a Japanese binding</h2>
  <p>Studio B, north entrance<br>All materials provided</p>
  <footer>
    <span role="status" class={{booked: reserved}}>{reserved ? 'Reserved' : 'Open'}</span>
    <button onclick={() => reserved = !reserved}>{reserved ? 'Cancel' : 'Join'}</button>
  </footer>
</main>

<style>
  :global(body){margin:0;background:#f5ecd3}
  main{max-width:650px;margin:auto;padding:clamp(22px,6vw,68px);font:17px/1.5 system-ui;color:#431a1b}
  h1,h2{font:normal 2rem/1.1 Georgia,serif;letter-spacing:-.04em;margin:1.6rem 0 1rem}
  h1{font-size:clamp(3.7rem,12vw,7rem)}
  .date{border-bottom:1px solid;padding-bottom:20px;font:14px monospace}
  .sheets{margin-top:2rem;height:clamp(150px,28vh,260px);background:linear-gradient(140deg,transparent 55%,#ee9456 55% 67%,#b43422 67% 81%,#651d24 81%),repeating-linear-gradient(52deg,#9da98d 0 30px,#e2d7aa 30px 65px)}
  footer{margin-top:2rem;border-top:1px solid;padding-top:1.25rem;display:flex;align-items:center;justify-content:space-between}
  span{display:flex;align-items:center;gap:10px}
  span::before{content:"";width:12px;height:12px;border:1px solid;border-radius:50%}
  .booked::before{background:#335f39}
  button{min-height:52px;min-width:7rem;background:#641e28;color:#fff4de;border:none;border-radius:40px;font:inherit;cursor:pointer}
  button:focus-visible{outline:3px solid #641e28;outline-offset:4px}
</style>
