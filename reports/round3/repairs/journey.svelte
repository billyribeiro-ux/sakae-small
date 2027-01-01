<script lang="ts">
  const modes = [
    {name: 'Metro', distance: 12, route: 'M30 195 L90 135 H240 L300 75 H450'},
    {name: 'Tram', distance: 6, route: 'M30 195 V80 Q30 45 65 45 H290 Q330 45 330 85 V135 H450'},
    {name: 'Bus', distance: 19, route: 'M30 195 H120 V105 H220 V170 H360 V45 H450'}
  ]
  let index = $state(0)
  const active = $derived(modes[index])
</script>

<main>
  <p>TRANSFER OFFICE &nbsp; / &nbsp; CITY DISTANCES</p>
  <h1>Lines</h1>
  <div role="group" aria-label="Travel mode">
    {#each modes as mode, i (mode.name)}
      <button aria-pressed={index === i} onclick={() => index = i}>{mode.name}</button>
    {/each}
  </div>
  <svg aria-hidden="true" viewBox="0 0 480 240">
    {#each modes as mode, i (mode.name)}
      <path class={{ chosen: i === index }} d={mode.route} pathLength="100" />
    {/each}
    <circle cx="30" cy="195" r="10" />
    <circle cx="450" cy={[75,135,45][index]} r="10" />
  </svg>
  <footer><output>{active.name} {active.distance}</output><span>Miles</span></footer>
</main>

<style>
  :global(body){margin:0;background:#f9f4df}
  main{font:18px system-ui;max-width:820px;margin:auto;padding:clamp(20px,4.5vmin,40px);color:#103934}
  p{font:13px monospace;letter-spacing:.075em}
  h1{font:800 clamp(4.5rem,13vmin,8rem)/1 Arial,sans-serif;margin:2rem 0;letter-spacing:-.09em}
  div{display:flex;gap:8px}
  button{flex:1;border:1px solid #103934;color:inherit;font:inherit;background:transparent;cursor:pointer;min-height:50px;border-radius:3rem}
  button[aria-pressed=true]{background:#103934;color:#f9f4df}
  button:focus-visible{outline:2px solid currentColor;outline-offset:-6px}
  svg{display:block;margin:4vh 0;width:100%;max-height:39svh;background:radial-gradient(#25473938 1.2px,transparent 1.3px) 0 0/20px 20px}
  path{fill:none;stroke:#b3b9ab;stroke-width:4;stroke-linejoin:round}
  .chosen{stroke:#b53418;stroke-width:10}
  circle{fill:#f9f4df;stroke:#103934;stroke-width:5}
  footer{display:flex;justify-content:space-between;align-items:baseline;border-top:2px solid;padding-top:1rem}
  output{font-size:clamp(2rem,7vw,4rem);font-weight:bold;letter-spacing:-.045em}
</style>
