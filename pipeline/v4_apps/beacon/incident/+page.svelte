<script lang="ts">
  import { onMount } from 'svelte';
  const key = 'beacon.09-25.notes';
  let note = $state('');
  let committed = $state('');
  let message = $state('');
  let ready = $state(false);
  onMount(() => {
    try {
      committed = sessionStorage.getItem(key) ?? '';
      note = committed;
      ready = true;
    } catch { message = 'Session storage unavailable. Notes are read-only.'; }
  });
  function save(event: SubmitEvent) {
    event.preventDefault();
    if (!ready || !note.trim() || note.trim() === committed) return;
    try {
      sessionStorage.setItem(key, note.trim());
      committed = note = note.trim();
      message = 'Saved in this tab.';
    } catch { message = 'Save failed. Keep this tab open and retry.'; }
  }
</script>
<svelte:head><title>Beacon — Queue saturation</title></svelte:head>
<main>
  <a href="/">← Production</a>
  <small>Incident 42 &nbsp; / &nbsp; Image worker</small>
  <h1>Queue saturation</h1>
  <ol>
    <li><time>09:25</time> Queue depth exceeded 500</li>
    <li><time>09:31</time> API p95 peaked at 889 ms</li>
    <li><time>09:35</time> Two workers added</li>
    <li><time>09:39</time> Response time stabilized</li>
  </ol>
  <form onsubmit={save}>
    <label for="note">Handoff note for this session</label>
    <textarea id="note" disabled={!ready} bind:value={note} oninput={()=>message=''} maxlength="500" rows="4"></textarea>
    <button disabled={!ready || !note.trim() || note.trim() === committed}>Save note</button>
    <button type="button" disabled={!ready || note===committed} onclick={()=>{note=committed;message='Draft discarded.'}}>Discard</button>
    <p role="status">{message}</p>
  </form>
</main>
<style>
  :global(body){background:#101417;margin:0;color:#f1f5f7;font-family:system-ui,sans-serif}
  main{width:min(88%,46rem);margin:auto;padding:4vh 0}
  a{color:#a5dcd2;text-decoration:none;display:inline-block;padding:1rem 0}
  small{display:block;color:#ffac80;text-transform:uppercase;margin-top:2.2rem;font: .9rem monospace}
  h1{font-size:clamp(2.5rem,6vw,4.5rem);letter-spacing:-.05em;line-height:1.03;margin:.3em 0 .65em}
  ol{list-style:none;padding:0;margin-bottom:2rem}
  li{display:grid;grid-template-columns:5rem 1fr;padding:1rem 0;border-top:1px solid #394046}
  time{font:1rem monospace;color:#a5dcd2}
  textarea,button{border-radius:.35rem;font:inherit}
  textarea{width:100%;box-sizing:border-box;resize:vertical;background:#192025;border:1px solid #73828a;color:white;padding:1rem;margin:.75rem 0}
  button{background:#ffac80;border:none;color:#101417;padding:.9rem 1.3rem;font-weight:600;cursor:pointer}
  button+button{background:#354047;color:white}button:disabled{opacity:.6;cursor:default}
  :focus-visible{outline:3px solid #ffac80;outline-offset:3px}
</style>
