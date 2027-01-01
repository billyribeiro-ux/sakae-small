<script>
  const groups = [
    { name: 'Leaf', count: 7 },
    { name: 'Bark', count: 4 },
    { name: 'Seed', count: 2 }
  ];
  let active = $state(0);
  const current = $derived(groups[active]);
</script>

<main>
  <small>BOTANY &nbsp; / &nbsp; DRAWER 06</small>
  <h1>Specimen File</h1>
  <div role="group" aria-label="Plant part">
    {#each groups as part, index (part.name)}
      <button aria-pressed={index === active} onclick={() => active = index}>{part.name}</button>
    {/each}
  </div>
  <output>{current.name} {current.count}</output>
  <ul aria-label={current.name + ' specimens'}>
    {#each Array(current.count) as _, i (i)}
      <li>
        <svg viewBox="0 0 120 130" aria-hidden="true">
          <g transform={'rotate(' + (i * 8 - 18) + ' 60 65)'}>
            {#if current.name === 'Leaf'}
              <path d="M61 110Q-2 45 84 9Q110 87 61 110Z"/>
              <path d="M57 121L80 23M66 81L45 54M69 67L87 54" fill="none" stroke="#cbda9b" stroke-width="3"/>
            {:else if current.name === 'Bark'}
              <path d="M35 12L86 19 94 94 76 117 28 110Z" fill="#783724"/>
              <path d="M47 31L44 66 55 104M69 14L74 68 67 86" stroke="#deaa73" fill="none" stroke-width="5"/>
            {:else}
              <path d="M38 93Q15 56 75 24Q112 71 71 102Q52 111 38 93" fill="#ac531f"/>
              <path d="M41 90Q76 74 75 24" stroke="#fff1ad" fill="none" stroke-width="3"/>
            {/if}
          </g>
        </svg>
        {current.name} / 0{i+1}
      </li>
    {/each}
  </ul>
</main>

<style>
  :global(body){margin:0;background:#edf0db}
  main{max-width:900px;margin:auto;padding:clamp(20px,6vw,70px);color:#183a2c;font:16px system-ui}
  small,li{font:13px monospace;letter-spacing:.08em}
  h1{font:normal clamp(2.65rem,9vw,5.4rem)/1 Georgia,serif;letter-spacing:-.05em}
  div{display:flex;border:1px solid}
  button{flex:1;min-height:48px;font:inherit;border:0;background:none;color:inherit;cursor:pointer}
  button[aria-pressed=true]{background:#183a2c;color:#edf0db}
  button:focus-visible{outline:2px solid currentColor;outline-offset:-5px}
  output{display:block;margin:2rem 0 1rem;font-size:1.4rem}
  ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(138px,100%),1fr));gap:10px;list-style:none;margin:0;padding:0}
  li{background:#fffcef;padding:14px}
  svg{width:100%;max-height:158px;display:block;fill:#315437}
</style>
