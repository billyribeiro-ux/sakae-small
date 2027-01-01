"""Standalone local gallery repairs with native, keyboard-operable modal interactions."""
from documents import save
from string import Template


def layout(k,title,trigger,heading,imprint,subtitle,copy,details,ink,bg,accent,art,style):
    template=Template('''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>$title</title>
<style>
:root{--ink:$ink;--paper:$bg;--accent:$accent}
*{box-sizing:border-box}
body{background:var(--paper);color:var(--ink);margin:0;font:16px/1.5 system-ui}
main{max-width:1360px;padding:clamp(16px,4vw,56px);margin:auto}
header,footer,dl div,button{display:flex;align-items:center;justify-content:space-between;gap:12px}
header,footer{border-bottom:1px solid;padding:.8rem 0;font:600 12px/1.4 ui-monospace,monospace;letter-spacing:.055em}
section{display:grid;grid-template-columns:5fr 6fr;gap:4vw;align-items:center;margin-top:clamp(16px,3vw,52px)}
article,figure{min-width:0;margin:0}
h1{font-size:clamp(2.6rem,8.3vw,7.4rem);letter-spacing:-.045em;line-height:.98;margin:0;text-wrap:balance}
p{max-width:34ch}
svg{width:100%;max-height:66svh;display:block}
button{border:0;background:var(--ink);color:var(--paper);font:600 16px system-ui;min-height:48px;padding:.9em 1.1em;gap:2em;cursor:pointer}
button:focus-visible{outline:3px solid var(--ink);outline-offset:5px}
dialog{background:var(--paper);color:var(--ink);width:min(88vw,410px);max-height:88svh;border:none;padding:clamp(22px,4vw,38px)}
dialog::backdrop{background:#0c101ad9}
h2{font:500 clamp(2rem,4vw,3.3rem)/1 Georgia,serif;letter-spacing:-.025em;margin:0}
dl{margin:1.5rem 0}
dl div{border-top:1px solid;padding:.8rem 0}
dd{font-weight:650;margin:0}
@media(prefers-reduced-motion:no-preference){dialog[open]{animation:raise .18s ease-out both}}
@keyframes raise{from{transform:translateY(8px);opacity:0}}
$style
@media(max-width:730px){
section{grid-template-columns:1fr;gap:16px}
figure{grid-column:1;grid-row:1}
article{grid-column:1;grid-row:2}
svg{max-height:36svh}
p{margin:.9em 0}
h1{font-size:clamp(2.4rem,11vw,4.2rem)}
}
</style></head>
<body>
<main>
<header><strong>$imprint</strong><span>$subtitle</span></header>
<section>
<article><h1>$title</h1><p>$copy</p>
<button id="open-details" aria-haspopup="dialog">$trigger<span aria-hidden="true">↗</span></button></article>
<figure><svg aria-hidden="true" viewBox="0 0 480 448">$art</svg></figure>
</section></main>
<dialog aria-labelledby="label">
<h2 id="label">$heading</h2>
<dl>$details</dl>
<form method="dialog"><button autofocus>Close</button></form>
</dialog>
<script>
const trigger=document.getElementById('open-details')
const panel=document.querySelector('dialog')
trigger.addEventListener('click',()=>panel.showModal())
panel.addEventListener('close',()=>trigger.focus({preventScroll:true}))
</script>
</body></html>''')
    details=''.join(f'<div><dt>{dt}</dt><dd>{dd}</dd></div>' for dt,dd in details)
    save(k,template.substitute(**locals()))


def build():
    wood=''.join(f'<ellipse cx="234" cy="208" rx="{12+j*6.2}" ry="{28+j*5}" transform="rotate({24+j*.33} 234 208)"/>' for j in range(31))
    layout('foundry','Open Studios','Workshop','Room Nine','PRESS / 14','PRINTMAKING WEEK',
        'Pull your first impression. Explore a soft-ground plate with the printmakers in our shared workshop.',
        [('Class','Soft Etching'),('Start','14:00')],'#1d1715','#fff6df','#f94832',
        f'''<rect width="480" height="448" fill="#e0442f"/><g stroke="#231819" stroke-width="3" fill="none">{wood}</g>
        <path d="M0 243L169 148 301 262 480 176V221L294 324 155 208 0 302Z" fill="#ffedac"/>''',
        'h1{font-weight:850;text-transform:uppercase}button{box-shadow:5px 5px var(--accent)}figure{grid-column:1;grid-row:1}article{grid-column:2;grid-row:1}')
    stars=''.join(f'<circle cx="{(31*i*i+19*i)%460+10}" cy="{(79*i+17*i*i)%295+7}" r="{i%3*.58+.5}" fill="#e7ecff"/>' for i in range(91))
    layout('observing','After Dark','Visit','North terrace','SKY / FIELD NOTES','WALK 09',
        'Follow the ridge past dusk, then watch the first stars appear over the observatory.',
        [('Meet','20:15'),('Step-free entry','Ramp B')],'#f9efd0','#101730','#8f99ca',
        f'''<defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#151a43"/><stop offset=".85" stop-color="#725f99"/></linearGradient></defs>
        <rect width="480" height="448" fill="url(#sky)"/>{stars}
        <path fill="#ffe5af" d="M313 51A101 101 0 1 0 425 180A112 112 0 0 1 313 51"/>
        <path fill="#312f5b" d="M0 322L88 245 212 331 357 288 480 168V448H0Z"/>
        <path fill="#0b132c" d="M0 272L104 345 258 396 410 300 480 324V448H0Z"/>
        <path fill="#9695c4" d="M295 372V296A44 44 0 0 1 383 296V338Z"/>
        <path fill="#151a43" d="M323 253L348 253 362 297 339 297Z"/><path d="M295 304H383" stroke="#272b56" stroke-width="5"/>''',
        'h1{font-family:Georgia,serif;font-weight:400;font-style:italic}button{border-radius:2em}svg{border-radius:48% 48% 0 0}')
    beans=''.join(f'<g transform="translate({x} {y}) rotate({angle})"><ellipse rx="31" ry="46" fill="{color}"/><path d="M0 -39 Q-16 -16 0 0T0 39" fill="none" stroke="#e3ac7c" stroke-width="4"/></g>' for x,y,angle,color in
                  [(72,318,-23,'#36190f'),(118,374,51,'#74371d'),(390,88,-52,'#6a2b13'),(384,231,34,'#432014')])
    layout('bistro','Coffee Archive','Origin','Lot 47','CUPPING INDEX','LOT COLLECTION',
        'A small release from the hillside. Open the tasting record for grower and flavor notes.',
        [('Grower','Ana Silva'),('Notes','apricot')],'#432014','#fff2d9','#f49450',
        f'''<rect width="480" height="448" fill="#f29959"/><circle cx="242" cy="230" r="148" fill="#e36c3e"/>
        <g transform="rotate(12 240 216)"><path d="M134 70H346L363 380H117Z" fill="#fff3d7"/>
        <path d="M133 92H347M121 353H359" stroke="#5b351e" stroke-width="3"/>
        <rect x="156" y="122" width="168" height="206" fill="#132f25"/>
        <circle cx="239" cy="190" r="42" fill="#ffa154"/>
        <path fill="#ec662f" d="M156 265L200 180 270 246 324 170V328H156Z"/>
        </g>{beans}''',
        'h1{font-family:Georgia,serif;font-weight:500}button{border-radius:6px}dialog{border-radius:15px}')


if __name__=='__main__':build()

