<script lang="ts">
  const uid = $props.id();
  const journeys = [
    { code:'IR 61',name:'Grindelwald', time:'08:10', end:'09:46', length:'1h 36', seats:2, price:38 },
    { code:'IC 81',name:'Interlaken', time:'09:25', end:'10:22', length:'57 min', seats:8, price:29 },
    { code:'RE 11',name:'Lauterbrunnen', time:'10:40', end:'12:12', length:'1h 32', seats:5, price:36 }
  ];
  let chosen = $state(journeys[0]);
  let saved = $state<string[]>([]);
  let active = $derived(saved.includes(chosen.code));
  function toggle() {
    saved = active ? saved.filter(code => code !== chosen.code) : [...saved, chosen.code];
  }
</script>

<section class="dispatch" aria-label="Rail departures">
  <header>
    <strong><svg viewBox="0 0 32 22" width="36" aria-hidden="true"><path fill="#bb361c" d="M0 19 10 2h7L7 19zm10 0L20 2h4l8 17h-8l-3-7-4 7Z"/></svg>Ferrovia</strong>
    <span>Bernese Oberland</span>
  </header>
  <div class="split">
    <div class="board">
      <small>Departures · Bern HB</small>
      <h2>Into the <i>Alps.</i></h2>
      <p>Three scenic routes through the Swiss highlands.</p>
      <div class="routes">
        {#each journeys as trip (trip.code)}
          <button type="button" aria-pressed={chosen.code === trip.code} onclick={() => chosen = trip}>
            <time>{trip.time}</time><span>{trip.name}</span>
            <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12h17m-7-7 7 7-7 7" fill="none" stroke="currentColor" stroke-width="1.7"/></svg>
          </button>
        {/each}
      </div>
      <div class="detail" aria-live="polite">
        <div><small>{chosen.code} · {chosen.length} · {chosen.seats} seats left</small>
          <h3>{chosen.name}</h3><span>Arrival {chosen.end} · CHF {chosen.price}</span>
        </div>
        <button class="save" type="button" aria-pressed={active} onclick={toggle}>
          <svg width="14" height="18" viewBox="0 0 14 18" aria-hidden="true"><path d="M1 1h12v15l-6-4-6 4Z" fill={active ? 'currentColor':'none'} stroke="currentColor" stroke-width="1.6"/></svg>
          {active ? 'Saved' : 'Save trip'}
        </button>
      </div>
    </div>
    <figure>
      <svg viewBox="0 0 540 600" role="img" aria-label="A red electric train crossing a high stone viaduct in the Bernese Alps" preserveAspectRatio="xMidYMid slice">
        <defs>
          <linearGradient id={uid+'sky'} x2="0" y2="1">
            <stop stop-color="#407d99"/><stop offset=".57" stop-color="#f4d5a4"/><stop offset="1" stop-color="#ffe9b5"/>
          </linearGradient>
          <pattern id={uid+'arch'} width="88" height="205" patternUnits="userSpaceOnUse" y="414">
            <path fill="#e7a662" d="M0 0h88v205H77V48a33 34 0 0 0-66 0v157H0Z"/>
            <path fill="#793f33" d="M11 48a33 34 0 0 1 60-19Q23 9 24 60v145H11Z"/>
          </pattern>
          <path id={uid+'fir'} d="M0 0 9 40 4 37 15 67 9 65 22 93 2 89 2 112-2 112-2 89-22 93-9 65-15 67-4 37-9 40Z"/>
          <filter id={uid+'grain'}><feTurbulence type="fractalNoise" baseFrequency=".74" numOctaves="3" stitchTiles="stitch"/></filter>
        </defs>
        <path fill={'url(#'+uid+'sky)'} d="M0 0h540v600H0Z"/>
        <circle cx="386" cy="155" r="92" fill="#ffd377"/>
        <g fill="#ffefca"><path d="m306 106 45-7 14-7 52 4 24 5 99 5ZM-10 72l72 3 24-10 19 9 16 3 82 4H0Zm288 79 105-4 23-6 31 5 95 5Z"/></g>
        <path d="M0 235 75 160l51 23 30-15 76 66 62-48 54 47 99-68 45 31 50-14v199H0Z" fill="#839ba3"/>
        <path d="m318 256 126-92 15 5 27 25-47-12-18 19-15-5-32 35Z" fill="#ffedc1"/>
        <path d="m-8 268 62-61 27-9 96-97 28 18 12-3 25 33 13 4 84 99 28 7 38 45L0 435Z" fill="#365878"/>
        <path d="m54 207 27-9 96-97 28 18 12-3 25 33 13 4 84 99-78-52 11 24-42-44 3 21-49-68-13 40-10-15-27 39 11-31-67 74 13-29-56 42Z" fill="#fff0cc"/>
        <path d="m178 105 18 28 9-5 38 46-3-16 50 51-39-23-9 3-23-28-8 6Z" fill="#f9b35f"/>
        <path d="m0 338 116-100-12 32 72-74-10 33 21-9 23 31 9-11 25 27 9-9 55 40 70 17 162-100v244H0Z" fill="#23495c"/>
        <path fill="#658e86" d="M0 318q66-42 139-24l77 10 33 12 129-37 104-47 58-38v259H0Z"/>
        <path d="m0 345 113-17 115 16 160-37 152-68v240H0Z" fill="#e6aa58"/>
        <path d="M0 355q155-35 244 18l97-25 199-43v295H0Z" fill="#448582"/>
        <path fill="#b2c4a2" d="m191 365 164-8 82 6-112 7 42 4-84 5 19 6-98-7 57-7zm114 36 82-4 49 4-91 4Z"/>
        <path d="m0 263 98 69 89 55 130 39L0 521Zm540 13-119 73-29 35-85 48-33 80 266-30Z" fill="#183c43"/>
        {#each Array(42) as _, i}
          <use href={'#'+uid+'fir'} transform={'translate('+(i*14-10)+' '+(382-Math.abs(i-20)*5-(i*13%27))+') scale('+(0.28+i%7/19)+')'} fill="#183c43"/>
        {/each}
        <path d="M0 516q174-60 298-43t242-18v145H0Z" fill="#0e2c35"/>
        <path d="M0 414h540v192H0Z" fill={'url(#'+uid+'arch)'}/>
        <path d="M0 408h540v6H0z" fill="#4c3034"/>
        <path d="M0 390h540M0 382h540M62 382v27m180-27v27m180-27v27" stroke="#203437" stroke-width="1.6"/>
        {#key chosen.code}
          <g class="rail">
            {#each [0,1,2,3] as i}
              <g transform={'translate('+(64+i*90)+' 387)'}>
                <path d="M1 20V4q0-3 4-3h76l7 13v6Z" fill="#e63816"/>
                <path d="M2 3h76l5 7H2Z" fill="#fff5d4"/>
                {#each Array(8) as _, j}<rect x={5+j*9} y="4" width="7" height="5" fill="#193641"/>{/each}
                <path fill="#102932" d="M0 19h88v3H0Z"/>
              </g>
            {/each}
          </g>
        {/key}
        <path fill="#102932" d="m0 394 87 40 65 85 89 48 131-33 168-110v176H0Z"/>
        {#each [14,42,88,113,469,491,529] as x, i}
          <use href={'#'+uid+'fir'} transform={'translate('+x+' '+(304+i*37%120)+') scale('+(1.4+i%3/3)+')'} fill="#102932"/>
        {/each}
        <rect width="540" height="600" filter={'url(#'+uid+'grain)'} opacity=".14" style="mix-blend-mode:overlay"/>
      </svg>
      <figcaption>Swiss rail journeys <span>46° N &nbsp; 07° E</span></figcaption>
    </figure>
  </div>
</section>
<style>
  .dispatch { container-type:inline-size; background:#faf6ec; color:#102932; font:1rem/1.4 system-ui,sans-serif }
  header,strong,button,.detail,figcaption {display:flex;align-items:center;justify-content:space-between;gap:.65rem}
  header {padding:1.2rem 4cqw;border-bottom:1px solid #10293235}
  strong {font-size:clamp(1.2rem,3cqw,1.65rem);letter-spacing:-.06em}
  header span,small,figcaption {font:600 clamp(.64rem,1.28cqw,.74rem)/1.5 ui-monospace,monospace;text-transform:uppercase;letter-spacing:.07em}
  .split {display:grid;grid-template-columns:minmax(0,1fr)}
  .board {padding:clamp(1rem,4cqw,3rem);align-self:center}
  small {color:#994023}
  h2,h3,p,figure {margin:0}
  h2 {font:normal clamp(2.8rem,10cqw,5rem)/1 Georgia,serif;letter-spacing:-.065em;margin:.65rem 0 1rem}
  h2 i {color:#b6371e}
  p {color:#505b5c;max-width:32ch}
  .routes {margin:clamp(1.25rem,3.5cqw,3rem) 0;border-top:1px solid #10293240}
  button {font:inherit;cursor:pointer;border:0;color:inherit;background:none;min-height:48px}
  .routes button {display:grid;grid-template-columns:auto 1fr auto;text-align:left;width:100%;padding:1.15rem 0;gap:clamp(.8rem,2.5cqw,2rem);border-bottom:1px solid #10293240;font-size:clamp(1rem,1.9cqw,1.22rem);font-weight:600;letter-spacing:-.02em}
  time {font-family:ui-monospace,monospace;font-size:.94em;font-weight:400}
  .routes button[aria-pressed=true],.routes button:hover {color:#b6371e}
  .routes button[aria-pressed=false] svg {opacity:.35;transform:rotate(-45deg)}
  button:focus-visible {outline:3px solid #226aa3;outline-offset:3px}
  .detail {flex-wrap:wrap;font-size:.9rem}
  h3 {font:normal 1.9rem Georgia,serif;letter-spacing:-.04em;margin:.35rem 0}
  .save {background:#102932;color:#fffaf1;padding:0 1.15rem;border-radius:3rem;font-weight:600}
  .save[aria-pressed=true] {background:#b6371e}
  figure {position:relative;min-height:21rem;grid-row:1}
  figure>svg {position:absolute;inset:0;width:100%;height:100%}
  figcaption {position:absolute;inset:auto 6% 5%;color:#fffaf1}
  @container (min-width:50rem) {
    .split {grid-template-columns:repeat(2,minmax(0,1fr))}
    figure {grid-area:1/2}
    h2 {font-size:6.7cqw}
  }
  @media (prefers-reduced-motion:no-preference) {
    .routes svg {transition:transform .35s cubic-bezier(.2,.7,.2,1)}
    .rail {animation:arrive 1.45s cubic-bezier(.18,.7,.28,1) both}
    @keyframes arrive {from {transform:translateX(-420px)} to {transform:translateX(0)}}
  }
</style>
