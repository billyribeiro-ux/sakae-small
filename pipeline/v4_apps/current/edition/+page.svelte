<script lang="ts">
  import { onMount } from 'svelte';
  let saved = $state(false);
  let ready = $state(false);
  let error = $state(false);
  const key = 'archive.tide';
  onMount(() => {
    try { saved = localStorage.getItem(key) === 'saved'; ready = true; }
    catch { error = true; }
  });
  function toggle() {
    try {
      if (saved) localStorage.removeItem(key);
      else localStorage.setItem(key,'saved');
      saved = !saved;
      error = false;
    } catch { error = true; }
  }
</script>
<svelte:head><title>Tide tables — Edition 08</title></svelte:head>
<main>
  <a href="/">← All prints</a>
  <div>
    <svg viewBox="0 0 400 450" role="img" aria-label="Two-color registration detail in coral and cobalt">
      <rect width="400" height="450" fill="#ff794f"/>
      {#each Array(43) as _,i}
        <ellipse cx="90" cy="225" rx={46+8*i} ry={52+i*5} fill="none" stroke="#102ea5" stroke-width="4"/>
      {/each}
    </svg>
    <section>
      <small>08 / Registration detail</small>
      <h1>Tide tables</h1>
      <p>The second pass leaves an edge of unprinted paper between the water and the sky. A shift of just one millimetre changes the horizon.</p>
      <dl><dt>Paper</dt><dd>Cotton, 290 gsm</dd><dt>Size</dt><dd>50 × 70 cm</dd><dt>Edition</dt><dd>60 prints</dd></dl>
      <button disabled={!ready} aria-pressed={saved} onclick={toggle}>{saved ? 'Remove from collection' : 'Save print'}</button>
      <p role="status">{error ? 'Storage unavailable. No changes saved.' : saved ? 'In your collection on this device.' : ''}</p>
    </section>
  </div>
</main>
<style>
  :global(body){margin:0;background:#faf6ec}
  main{padding:4vw 7vw;color:#10264c;font:1.15rem/1.5 Arial,sans-serif}
  a{color:inherit;display:inline-flex;align-items:center;min-height:3rem}
  div{display:grid;grid-template-columns:1fr 1fr;align-items:center;gap:7vw;margin:4vw auto;max-width:72rem}
  svg{width:100%}
  h1{font:italic clamp(3rem,7vw,7rem)/1 Georgia,serif;letter-spacing:-.07em;margin:.25em 0;color:#1549cc}
  dl{display:grid;grid-template-columns:1fr auto;row-gap:.6rem;border-block:1px solid;padding:1.25rem 0}
  dd{margin:0}
  button{background:#10264c;color:white;border:0;padding:1rem 1.2rem;font:inherit;cursor:pointer}
  :focus-visible{outline:3px solid #1549cc;outline-offset:4px}
  @media(max-width:690px){div{grid-template-columns:1fr}svg{height:32svh}main{font-size:1rem}}
</style>
