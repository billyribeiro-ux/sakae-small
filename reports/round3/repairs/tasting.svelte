<script lang="ts">
  let sheet: HTMLDialogElement
  let trigger: HTMLButtonElement
  const ingredients = [
    ['Ripe pears', '4'],
    ['Thyme', '6 sprigs'],
    ['Spring water', '600 ml'],
    ['Sugar', '150 g'],
    ['Lemon', '1']
  ]
</script>

<main>
  <header>THE WINTER CELLAR &nbsp; / &nbsp; RECIPE 08</header>
  <h1>Orchard Notes</h1>
  <svg role="img" aria-label="Two pears with a sprig of thyme" viewBox="0 0 520 300">
    <g transform="rotate(-12 170 150)">
      <path d="M175 72Q162 38 175 21" fill="none" stroke="#54331d" stroke-width="9"/>
      <path d="M168 56Q88 55 101 18Q151 13 168 56" fill="#405c33"/>
      <path d="M171 60C114 61 145 111 100 163C6 263 208 316 249 234C281 169 222 153 211 98Q205 56 171 60" fill="#e79120"/>
      <ellipse cx="122" cy="203" rx="25" ry="44" fill="#f5b83b"/>
    </g>
    <g transform="translate(466 19) rotate(56)">
      <path d="M47 17Q24 11 0 34" fill="none" stroke="#4b3521" stroke-width="7"/>
      <path d="M37 32C31 79 72 75 72 145C71 243 237 210 206 104C185 35 126 43 98 17Q48 -17 37 32" fill="#87932d"/>
    </g>
    <g transform="rotate(-24 372 214)" fill="#214f35">
      <path d="M280 280Q325 205 471 159" fill="none" stroke="#214f35" stroke-width="4"/>
      {#each Array(7) as _,i (i)}
        <ellipse cx={310+i*22} cy={222-i*11} rx="10" ry="22" transform={`rotate(-30 ${310+i*22} ${222-i*11})`}/>
        <ellipse cx={329+i*22} cy={248-i*12} rx="19" ry="9"/>
      {/each}
    </g>
  </svg>
  <footer>
    <p>Pear cordial<br><small>30 minutes · 750 ml</small></p>
    <button bind:this={trigger} aria-haspopup="dialog" onclick={() => sheet.showModal()}>Ingredients</button>
  </footer>
  <dialog bind:this={sheet} aria-labelledby="recipe" onclose={() => trigger.focus()}>
    <h2 id="recipe">Pear and thyme</h2>
    <dl>
      {#each ingredients as pair (pair[0])}
        <dt>{pair[0]}</dt><dd>{pair[1]}</dd>
      {/each}
    </dl>
    <button onclick={() => sheet.close()}>Close</button>
  </dialog>
</main>

<style>
  :global(body){margin:0;background:#fbf0d6}
  main{max-width:880px;margin:auto;padding:5vmin;color:#243c28;font:20px/1.36 Georgia,serif}
  header{font:13px monospace;letter-spacing:.12em;border-bottom:1px solid;padding-bottom:1rem}
  h1{font:italic clamp(2.6rem,12vw,12vh)/1 Georgia;letter-spacing:-.06em}
  svg{display:block;margin:auto;width:100%;max-height:40svh}
  footer{display:flex;align-items:center;justify-content:space-between;border-top:1px solid;margin-top:5vh;gap:10px;flex-wrap:wrap}
  small{font:14px system-ui}
  button{font:16px system-ui;cursor:pointer;min-height:48px;padding:.7em 1.25em;border:none;border-radius:33px;background:#243c28;color:#fffbe6}
  button:focus-visible{outline:3px solid #82351b;outline-offset:4px}
  dialog{width:min(82vw,420px);color:inherit;background:#fbf0d6;border:none;padding:clamp(20px,5vw,40px)}
  dialog::backdrop{background:#183119aa}
  h2{font-weight:normal;font-size:2rem;margin-top:0}
  dl{display:grid;grid-template-columns:1fr auto;font:17px system-ui}
  dt,dd{margin:0;border-top:1px solid;padding:.85rem 0}
  dd{text-align:right}
</style>
