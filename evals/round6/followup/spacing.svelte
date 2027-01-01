<script lang="ts">
  const styles = [{name:'Tight',tracking:2},{name:'Book',tracking:9},{name:'Wide',tracking:18}];
  let selected=$state(1);
  const current=$derived(styles[selected]);
</script>
<main>
  <header>STUDIO 05 / TYPESETTING</header>
  <h1>Type Lab</h1>
  <div class="proof" style:letter-spacing={current.tracking+'px'}>Aa</div>
  <fieldset>
    <legend>Letter spacing</legend>
    {#each styles as style,index (style.name)}
      <button type="button" onclick={()=>selected=index} aria-pressed={selected===index}>{style.name}</button>
    {/each}
  </fieldset>
  <output>{current.name} {current.tracking}</output>
</main>
<style>
  main{max-width:48rem;margin:auto;background:#ebe6d7;color:#1e201b;font:700 14px monospace;padding:clamp(16px,5vw,56px)}
  header{padding:0 0 12px;border-bottom:2px solid}
  h1{font:650 clamp(40px,7vw,80px)/1 system-ui;letter-spacing:-.06em;margin:.35em 0}
  .proof{background:linear-gradient(transparent 74%,#b84729 74% 75%,transparent 75%),#ffd259;color:#241c21;text-align:center;font:italic clamp(6rem,33vw,19rem)/1.28 Georgia}
  fieldset{border:0;padding:0;display:flex;margin:22px 0 12px;min-width:0;gap:4px}
  legend{padding:0 0 9px}
  button{flex:1;cursor:pointer;font:600 1rem system-ui;color:inherit;background:none;border:1px solid;min-height:48px}
  button[aria-pressed=true]{background:#211f1d;color:#f9f6ec}
  button:focus-visible{outline:3px solid #933108;outline-offset:2px}
  @media(prefers-reduced-motion:no-preference){.proof{transition:letter-spacing .22s ease-out}}
</style>
