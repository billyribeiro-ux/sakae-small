"""A full-page Svelte story in four scroll runtimes. Absolute mapping supports reversal."""
from v4_diversity import answer,fence,supervised,user
from itertools import product

# Each scene has independent geometry, copy, palette and direction.
SCENES=[
('Tidal', 'Approach the wave','Raise a field of arching surf lines from the ocean floor.','#112e4c','#acffea','#53a8de',
'''{#each Array(32) as _,i}
      <path d={'M 0 '+(280-i*5)+' q 110 '+(-20-p*180)+' 220 0 t 220 0 t 220 0'} stroke={i%4===0?'currentColor':'var(--ink)'} stroke-width="3" fill="none" />
    {/each}'''),
('Parallax','Two moons','Pull an ochre moon away from a cream disc and bring an eclipse into view.','#38180f','#fff2df','#ee6243',
'''<circle cx={182+94*p} cy="150" r="129" fill="currentColor"/>
    <circle cx={410-126*p} cy="150" r="120" fill="var(--ink)"/>
    {#each Array(17) as _,i}
      <line x1="12" x2="548" y1={30+15*i} y2={30+15*i} stroke="var(--paper)" stroke-width={1+3*p}/>
    {/each}'''),
('Prism','A change in pressure','Expand a fan of translucent triangular plates from a shared pivot.','#fbf5df','#224136','#da5033',
'''{#each Array(21) as _,i}
      <path d="M280 275 L257 15 L303 15Z" transform={'rotate('+((i-10)*(1+7*p))+' 280 275)'} fill={i%3?'var(--ink)':'currentColor'} opacity={.26+i/38} />
    {/each}'''),
('Traverse','The way up','Draw a switchback footpath over a ridge and move the summit marker into place.','#f5d547','#0c2544','#fffef8',
'''<path d="M0 240 L170 90 L240 130 L366 25 L560 165 V300 H0Z" fill="currentColor"/>
    <path d="M0 250 Q180 260 225 220 T283 206 Q470 203 313 165 T366 25" pathLength="1" stroke-dasharray="1" stroke-dashoffset={1-p} stroke="var(--ink)" stroke-width="6" fill="none"/>
    <circle cx="366" cy={6+19*p} r={p*13} fill="var(--ink)"/>'''),
('Press','Soft architecture','Rotate a stack of rectangular ink impressions into alignment.','#161419','#f9d5ff','#b070f9',
'''{#each Array(24) as _,i}
      <rect x={78+4*i} y={25+3*i} width={404-8*i} height={250-6*i} rx={4+i*p} stroke={i>12?'var(--ink)':'currentColor'} stroke-width="3" fill="none" transform={'rotate('+(1-p)*(i-12)*3+' 280 150)'}/>
    {/each}'''),
('Phase','An evening transmission','Open a split waveform from a thin baseline to an amplitude envelope.','#e4eee7','#1e2e20','#136748',
'''{#each Array(96) as _,i}
      {const a=$derived(4+(22+Math.sin(i*.11)*17+80*p)*Math.abs(Math.sin(i*.19+p*5)))}
      <line x1={i*5.6+12} x2={i*5.6+12} y1={150-a} y2={150+a} stroke-width="3.8" stroke={i<96*p?'var(--ink)':'currentColor'}/>
    {/each}'''),
('Signal','Orbital mechanics','Separate three satellites along counter-rotating elliptical orbits.','#18243a','#f4f4fa','#ff713d',
'''<circle cx="280" cy="150" r={60-32*p} fill="var(--ink)"/>
    {#each [0,1,2] as n}
      {const angle=$derived(p*(n+1)*Math.PI)}
      <g transform={'rotate('+((n-1)*28*p)+' 280 150)'}>
        <ellipse cx="280" cy="150" rx="217" ry="76" stroke="currentColor" fill="none" stroke-width="2"/>
        <circle cx={280+217*Math.cos(angle)} cy={150+76*Math.sin(angle)} r={15-n*3} fill="currentColor"/>
      </g>
    {/each}'''),
('Shed','The opening','Rotate a bank of shutters to reveal a brilliant orange sky.','#141819','#fffbee','#fd6315',
'''<circle cx="280" cy="150" r="144" fill="var(--ink)" />
    {#each Array(18) as _,i}
      <rect x="0" y={i*17} width="560" height={16*(1-p)+1} fill="var(--paper)" />
      <path d={'M50 '+(i*17)+' h460'} stroke="currentColor" stroke-width={1+p*2}/>
    {/each}''')]

RUNTIMES=[
('native scrolling with a resize observer', '', '''const sync = () => paint(-hero.getBoundingClientRect().top / distance());
    const ro = new ResizeObserver(sync);
    ro.observe(hero);
    window.addEventListener('scroll',sync,{passive:true});
    sync();
    return () => { ro.disconnect(); window.removeEventListener('scroll',sync); };'''),
('GSAP ScrollTrigger',"""import { gsap } from 'gsap';
  import { ScrollTrigger } from 'gsap/ScrollTrigger';""","""gsap.registerPlugin(ScrollTrigger);
    const trigger = ScrollTrigger.create({trigger:hero,start:'top top',end:()=>'+='+distance(),
      onUpdate:self=>paint(self.progress),onRefresh:self=>paint(self.progress)});
    paint(trigger.progress);
    return () => trigger.kill();"""),
('Lenis with one requestAnimationFrame loop',"""import Lenis from 'lenis';""","""const lenis = new Lenis({autoRaf:false});
    const sync = () => paint(-hero.getBoundingClientRect().top / distance());
    const off = lenis.on('scroll',sync);
    sync();
    const ro = new ResizeObserver(sync);
    ro.observe(hero);
    let frame:number;
    const tick = (now:number) => { lenis.raf(now); frame=requestAnimationFrame(tick); };
    frame=requestAnimationFrame(tick);
    jump = top=>lenis.scrollTo(top,{immediate:true});
    return () => { cancelAnimationFrame(frame); off(); ro.disconnect(); lenis.destroy(); };"""),
('Lenis on the GSAP ticker with ScrollTrigger',"""import Lenis from 'lenis';
  import { gsap } from 'gsap';
  import { ScrollTrigger } from 'gsap/ScrollTrigger';""","""gsap.registerPlugin(ScrollTrigger);
    const lenis = new Lenis({autoRaf:false});
    const tick = (seconds:number) => lenis.raf(seconds*1000);
    gsap.ticker.add(tick);
    const off = lenis.on('scroll',()=>ScrollTrigger.update());
    const trigger = ScrollTrigger.create({trigger:hero,start:'top top',end:()=>'+='+distance(),
      onUpdate:self=>paint(self.progress),onRefresh:self=>paint(self.progress)});
    paint(trigger.progress);
    jump = top=>lenis.scrollTo(top,{immediate:true});
    return () => { trigger.kill(); off(); gsap.ticker.remove(tick); lenis.destroy(); };""")]
MAPS=[('hold the opening frame until one quarter, then advance linearly','Math.max(0,(x-.25)/.75)'),
      ('use smoothstep across the full travel','x*x*(3-2*x)'),
      ('accelerate quadratically','x*x'),
      ('finish at three quarters of the distance','Math.min(1,x/.75)')]

TPL="""<script lang="ts">
  import { prefersReducedMotion } from 'svelte/motion';
  IMPORTS
  let hero: HTMLElement;
  let pin: HTMLElement;
  let p=$state(0);
  let jump:(top:number)=>void;
  const distance=()=>Math.max(1,hero.offsetHeight-pin.offsetHeight);
  function paint(raw:number) {
    const x=Math.max(0,Math.min(1,raw));
    p=CURVE;
  }
  function go(to:number) {
    if (prefersReducedMotion.current) paint(to);
    else jump(hero.getBoundingClientRect().top+window.scrollY+to*distance());
  }
  $effect(()=>{
    if (prefersReducedMotion.current) { paint(1); return; }
    jump = top=>window.scrollTo({top,behavior:'instant'});
    RUNTIME
  });
</script>
<section bind:this={hero} aria-label="TITLE">
  <div bind:this={pin}>
    <header><span>Field notes / TITLE</span><span>{Math.round(p*100)}%</span></header>
    <h2>HEADLINE</h2>
    <svg viewBox="0 0 560 300" aria-hidden="true">
    GRAPHIC
    </svg>
    <footer>
      <button onclick={()=>go(0)}>Start</button>
      <button onclick={()=>go(.5)}>Middle</button>
      <button onclick={()=>go(1)}>End</button>
    </footer>
  </div>
</section>
<style>
  section{--paper:PAPER;--ink:ACCENT;background:var(--paper);color:TYPE;min-height:260svh}
  div{box-sizing:border-box;position:sticky;top:0;min-height:100svh;display:flex;flex-direction:column;
    justify-content:space-between;padding:clamp(16px,4vw,52px);gap:16px}
  header,footer{display:flex;align-items:center;justify-content:space-between;gap:8px}
  header{font:600 13px/1.4 ui-monospace,monospace;text-transform:uppercase;border-bottom:1px solid;padding-bottom:14px}
  h2{font:normal clamp(32px,min(10vw,10svh),110px)/.98 FONT;letter-spacing:-.05em;margin:0;text-wrap:balance}
  svg{display:block;width:100%;max-height:48svh;align-self:center}
  button{color:inherit;border:1px solid;font:600 15px/1 system-ui;background:none;min-height:44px;flex:1;cursor:pointer}
  button:focus-visible{outline:3px solid;outline-offset:3px}
  @media(prefers-reduced-motion:reduce){section{min-height:auto}div{position:static}}
</style>"""

def examples():
    for i,j in product(range(len(SCENES)),range(len(RUNTIMES))):
        name,heading,brief,bg,fg,accent,geometry=SCENES[i]
        engine,imports,body=RUNTIMES[j]
        key=f'{i}_{j}'
        src=TPL
        for k,v in dict(TITLE=name,HEADLINE=heading,GRAPHIC=geometry,PAPER=bg,TYPE=fg,ACCENT=accent,
                        FONT='Georgia,serif' if i%2 else 'system-ui,sans-serif',IMPORTS=imports,RUNTIME=body).items():
            src=src.replace(k,v)
        q=(f'Create a full-page Svelte 5 TypeScript scroll story called {name} using {engine}. '
           f'{brief} Use {bg} paper, {fg} type and {accent} accents. Show motion completion and support keyboard operation of native Start, Middle and End buttons. '
           'Keep progress reversible on resize and scroll. In reduced motion remove the scroll runway, show the finished state and let buttons select static frames. Dispose listeners and tickers. Return a fenced Svelte component.')
        curve=(i+j)%4
        label,formula=MAPS[curve]
        good=src.replace('CURVE',formula)
        bad=src.replace('CURVE',['x*x*x','1-x','Math.sqrt(x)','Math.round(x)'][i%4])
        row=supervised('v4_travel_'+key,q+' Use linear motion.',fence('svelte',src.replace('CURVE','x')),'motion_gsap_lenis')
        note='Check the quarter points in both directions. Keep the geometry and percentage on one absolute motion curve.'
        pair=dict(id='dpo_travel_'+key,category='svelte5_sk37_canon',
                  prompt_messages=[user(q+' Set up scroll progress so the illustration and indicator '+label+'.')],
                  chosen=answer(fence('svelte',good),note),rejected=answer(fence('svelte',bad),note))
        yield row,pair,curve
