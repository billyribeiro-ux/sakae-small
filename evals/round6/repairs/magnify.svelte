<script lang="ts">
  let scale = $state(100);
  function adjust(delta: number) { scale = Math.max(50, Math.min(175, scale + delta)); }
</script>
<main>
  <small>NEGATIVE &nbsp; 012 &nbsp; / &nbsp; B</small>
  <h1>Contact Sheet</h1>
  <figure style:--scale={scale/100}>
    <svg viewBox="0 0 500 275" aria-label="Study of ridges beneath the late sun" role="img">
      <rect width="500" height="275" fill="#dfaf76"/>
      <circle cx="308" cy="87" r="51" fill="#fff4ce"/>
      <path fill="#b35136" d="M0 179L110 88L244 173L380 118L500 167V275H0Z"/>
      <path fill="#55393b" d="M0 198Q140 231 220 195T500 164V275H0Z"/>
      <path fill="#182b2e" d="M0 166Q173 252 500 224V275H0Z"/>
    </svg>
  </figure>
  <div>
    <button disabled={scale === 50} onclick={() => adjust(-25)}>Zoom out</button>
    <output>Scale {scale}%</output>
    <button disabled={scale === 175} onclick={() => adjust(25)}>Zoom in</button>
  </div>
</main>
<style>
  main{max-width:52rem;margin:auto;padding:clamp(12px,4vw,42px);background:#1b2021;color:#f7f4da;font:16px system-ui}
  h1{font:normal clamp(2.2rem,7vw,5.5rem)/1 Georgia,serif;letter-spacing:-.05em;margin:.32em 0}
  small,output{font:600 .8rem monospace}
  figure{margin:0;background:#0d1010;aspect-ratio:20/11;overflow:hidden}
  svg{display:block;width:100%;transform:scale(var(--scale))}
  div{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;padding-top:18px}
  button{font:600 .9rem system-ui;min-height:46px;padding:8px 12px;cursor:pointer;border:0;background:#ffdd99;color:#1b2021}
  button:disabled{background:#a4a79e;cursor:default}
  button:focus-visible{outline:3px solid white;outline-offset:4px}
  @media(prefers-reduced-motion:no-preference){svg{transition:transform .18s ease-out}}
</style>
