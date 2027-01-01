"""Build a script-free contact sheet using the exact frames from the independent runs."""
from shared import *
from html import escape
from base64 import b64encode
from repair_tests import summary

TITLES={'saturn':'Orbital ceramics','tiles':'Glaze archive','toolbox':'Enamel chest','shutters':'Timber study',
        'survey':'River scroll','pennant':'Signal flag','pointer':'Mail sorter','ferryboat':'Ferry crossing',
        'foundry':'Print week','habitat':'Bird hide','bistro':'Coffee archive','observing':'Sky walk',
        'curtain':'Projection','capture':'Preview control','swatches':'Pigment picker','tickets':'Admissions'}
GROUPS={'3d':'3D studies','motion':'Motion & scroll','layout':'Responsive dialogs','svelte':'Svelte interactions'}
CSS="""
*{box-sizing:border-box}body{margin:0;background:#f6f4ec;color:#192922;font:16px/1.5 system-ui,sans-serif}
main{margin:auto;max-width:1460px;padding:0 clamp(14px,4vw,66px) 5rem}
nav,header,.band{display:flex;align-items:center;justify-content:space-between;gap:1rem;flex-wrap:wrap}
nav{border-bottom:2px solid;padding:1.1rem 0}nav,b,small,.band,legend{font:700 12px/1.4 ui-monospace,monospace;letter-spacing:.07em;text-transform:uppercase}
header{padding:clamp(1.7rem,4vw,5rem) 0}h1,h2,h3,p{margin:0}h1,h2{font:normal clamp(2.45rem,6vw,6rem)/1 Georgia,serif;letter-spacing:-.05em}
header p{max-width:31rem}h2{font-size:clamp(1.9rem,3.1vw,3rem);padding:1rem 0}
section{border-top:1px solid;margin-top:2.2rem}section:first-of-type{margin-top:0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:clamp(12px,2vw,30px)}
article{min-width:0}h3{font-size:1.15rem;letter-spacing:-.025em;margin-bottom:.6rem}
fieldset{min-width:0;display:flex;flex-wrap:wrap;gap:4px;border:0;margin:0;padding:0}
label,summary{cursor:pointer}input{position:absolute;opacity:0;pointer-events:none}
label{flex:1;text-align:center;color:#334039;border:1px solid #bbc1b4;padding:.7rem 0;font-size:.88rem}
input:checked+label{background:#133c31;color:white;border-color:#133c31}
input:focus-visible+label,summary:focus-visible{outline:solid #aa3b12 3px;outline-offset:2px}
figure{background:#e6e4da;display:none;order:-1;margin:0 0 .5rem;flex:0 0 100%;height:clamp(225px,20vw,325px);overflow:hidden}
input:checked+label+figure{display:block}img{width:100%;height:100%;object-fit:contain;object-position:top}
.tall figure{height:clamp(370px,38vw,600px)}
legend{position:absolute;clip-path:inset(100%)}summary{padding:.85rem 0;color:#174836;font-weight:600}
pre{font:12px/1.6 ui-monospace,monospace;white-space:pre-wrap;overflow-wrap:anywhere;padding:1rem;background:#142821;color:#eff4ec;max-height:30rem;overflow:auto}
details p{overflow-wrap:anywhere;font-size:.9rem}small{color:#3d5c50}
.line{border-bottom:1px solid #b8c3b5}.line summary{display:flex;justify-content:space-between;gap:.7rem;flex-wrap:wrap}
.badge{background:#d6ebaa;padding:.3rem .6rem}
@media(max-width:590px){header p{font-size:.92rem}.tall figure{height:480px}figure{height:300px}.grid{gap:1.7rem}}
"""


def build(base):
    verified=summary(base)
    require(verified==read(REPORT/'repairs.json'),'repairs unverifiable')
    prompts={t['id']:t['prompt'] for t in panel('retry')}
    parts=['<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
           '''<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">''',
           '<title>Sakae Mini · Repair review</title><style>',CSS,'</style><main>',
           '<nav>Sakae Mini &nbsp; / &nbsp; V4.05 <span class="badge">26 of 26 repairs verified</span></nav>',
           '<header><h1>Repair review</h1><p>These independently written solutions passed the original checks. They are excluded from training and model scores. Choose a state to compare browser captures, or open a file to inspect its source.</p></header>']
    def code(k,visual):
        item=verified['repairs'][k]
        name=item['file']
        src=(HERE/'repairs'/name).read_text()
        label='View '+name if visual else name+'<small>'+escape(item['outcome'].replace('_',' '))+'</small>'
        return ('<details class="'+('visual' if visual else 'line')+'"><summary>'+label+'</summary><p>'+
                escape(prompts[k])+'</p><pre tabindex="0">'+escape(src)+'</pre></details>')
    for group,title in GROUPS.items():
        keys=[k for k in TITLES if verified['repairs'][k]['track']==group]
        require(len(keys)==4,group)
        animated=group in ('3d','motion')
        parts.append(f'<section><h2>{title}</h2><div class="grid'+('' if animated else ' tall')+'">')
        for k in keys:
            parts.append(f'<article><h3>{TITLES[k]}</h3><fieldset><legend>{TITLES[k]} state</legend>')
            states=[('Start','initial')]
            if animated:states.append(('Middle','half' if k=='survey' else 'mid'))
            states.append(('End','end'))
            for i,(label,state) in enumerate(states):
                path=base/'repairs/frames'/f'{k}-chromium-360-motion-{state}.png'
                encoded=b64encode(path.read_bytes()).decode()
                sel=' checked' if i==int(animated) else ''
                parts.append(f'<input type="radio" id="{k}{i}" name="{k}"{sel}><label for="{k}{i}">{label}</label>'
                             f'<figure><img alt="{TITLES[k]} · {label}" src="data:image/png;base64,{encoded}"></figure>')
            parts.append('</fieldset>'+code(k,True)+'</article>')
        parts.append('</div></section>')
    parts.append('<section><h2>Rust, WASM &amp; shipping</h2>')
    for k in prompts:
        if k not in TITLES:parts.append(code(k,False))
    parts.append('</section></main></html>')
    return ''.join(parts)


if __name__=='__main__':(REPORT/'review.html').write_text(build(Path(sys.argv[1])))
