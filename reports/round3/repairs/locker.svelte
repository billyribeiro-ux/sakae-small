<script lang="ts">
  let claimed = $state(false)
</script>

<main>
  <p>WEST ENTRANCE &nbsp; / &nbsp; 1F</p>
  <h1>North Hall</h1>
  <div class="cabinet" aria-hidden="true">
    <strong>B.14</strong>
    <div class="lock"><span class={{ engaged: claimed }}></span></div>
  </div>
  <section aria-label="Locker B.14">
    <div>Locker B.14 <span role="status">{claimed ? 'Claimed' : 'Available'}</span></div>
    <button onclick={() => claimed = !claimed}>{claimed ? 'Release' : 'Claim'}</button>
  </section>
</main>

<style>
  :global(body){margin:0;background:#f0efea}
  main{margin:auto;padding:clamp(24px,6vw,72px);max-width:700px;color:#1c2455;font:18px/1.45 system-ui}
  p{font:13px monospace;letter-spacing:.12em}
  h1{font:700 clamp(3.5rem,13vw,7rem)/.98 system-ui;letter-spacing:-.08em;margin:1.9rem 0}
  .cabinet{background:#2235a0;min-height:30vh;display:flex;flex-direction:column;justify-content:space-between;align-items:start;padding:2rem;color:#fffdf4}
  .cabinet::before{content:"";background:repeating-linear-gradient(0deg,#10194c 0 5px,transparent 5px 13px);width:49%;height:54px}
  strong{font-size:clamp(4.4rem,11vw,7rem);letter-spacing:-.06em}
  .lock{align-self:end;border-radius:50%;background:#eeeed9;width:64px;height:64px;display:grid;place-items:center}
  .lock span{background:#202955;width:8px;height:36px}
  .engaged{transform:rotate(90deg)}
  @media(prefers-reduced-motion:no-preference){.lock span{transition:transform .2s ease}}
  section{margin-block:1.25rem;display:flex;align-items:center;justify-content:space-between;gap:10px}
  [role=status]{display:block;font-weight:700}
  button{min-width:118px;min-height:52px;background:#1c2455;color:white;border:0;font:inherit;cursor:pointer}
  button:focus-visible{outline:3px solid #1c2455;outline-offset:4px}
</style>
