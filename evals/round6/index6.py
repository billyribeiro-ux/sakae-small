"""A visual index made only from verified captures. All links are local."""
from base6 import *
from base64 import b64encode
from html import escape
from catalog6 import catalog

STYLE="""
*{box-sizing:border-box}
body{background:#f6f4ec;color:#222624;margin:0 auto;font:16px/1.45 system-ui,sans-serif;max-width:1500px;padding:0 clamp(16px,4vw,72px) 4rem}
header,nav,footer,.caption,section>div{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px}
header,footer{border-bottom:2px solid;padding:18px 0}
header>b,small,footer,em{font:650 12px/1.4 ui-monospace,monospace;text-transform:uppercase;letter-spacing:.08em}
nav{gap:18px;font-size:.95em}a{color:inherit;text-underline-offset:.25em}
a:focus-visible{outline:3px solid #8f381a;outline-offset:5px}
h1,h2,h3,p{margin:0}
h1,h2{font:normal clamp(3.2rem,8vw,8.4rem)/.98 Georgia,serif;letter-spacing:-.06em}
.intro{padding:clamp(36px,5.2vw,84px) 0;display:grid;align-items:end;grid-template-columns:1.4fr 1fr;gap:24px}
.intro p{max-width:50ch}
em{color:#8d2714;display:block;margin-bottom:10px}
h2{font-size:clamp(1.9rem,3vw,3.1rem);letter-spacing:-.045em}
section{border-top:1px solid;padding-top:20px;margin-bottom:56px}
section p{margin-top:12px;color:#464e47;max-width:70ch}
ol{padding:0;list-style:none;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:24px 18px;margin:24px 0 0}
section:first-of-type ol{grid-template-columns:repeat(3,minmax(0,1fr))}
li a{display:block;text-decoration:none}
figure{height:clamp(226px,22vw,322px);margin:0;background:#e6e3d8;overflow:hidden;display:grid;place-items:center}
figure img{display:block;width:100%;height:100%;min-height:0;object-fit:contain;object-position:50% 50%}
figure.tall{height:clamp(320px,35vw,470px)}
figure.tall img{object-position:center top}
.caption{font-size:1rem;font-weight:630;letter-spacing:-.02em;justify-content:start;gap:.7rem;padding:11px 0 4px}
.caption span:last-child{margin-left:auto} small{color:#586455}
li a:hover .caption{color:#9d2b18;text-decoration:underline}
footer{border-top:2px solid;border-bottom:none}
@media(max-width:860px){.intro{grid-template-columns:1fr}ol,section:first-of-type ol{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:520px){ol,section:first-of-type ol{grid-template-columns:1fr}nav{gap:13px;font-size:.85rem}figure.tall{height:460px}figure{height:280px}section{margin-bottom:36px}.intro{gap:18px}}
"""

def build(base):
    items=catalog()
    score=read(REPORT/'fresh.json')
    rows=['''<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>Sakae Mini · Visual index</title><style>''',STYLE,'''</style>
<header><b>Sakae Mini &nbsp; / &nbsp; V4.06</b>
<nav><a href="preview.html">Play studies</a><a href="review.html">Inspect repairs</a><a href="submissions.html">Model answers</a></nav></header>
<main><div class="intro"><h1>Visual index</h1><div>''',
          f"<em>Training blocked · {score['total']['passed']}/38 first passes</em>",
          '''<p>Explore 42 authored examples. Select an image to try its controls. The model’s original submissions and scores are preserved separately.</p></div></div>''']
    groups=[
        ('studies/True','design_','In the training set','Six new supervised examples cover 3D, reversible motion, scrolling and accessible dialogs.'),
        ('preference-probes/True','interaction_','Under review','Four potential preferences pair a working example with a tested defect. Only the working side is shown.'),
        ('repairs','','Previous panel','Independent visual fixes for 16 of the 23 earlier failures. Kept outside training.'),
        ('followup','','Fresh panel','All 16 visual tasks failed on first pass. These separate implementations passed the original checks.')]
    for (folder,prefix,title,copy),group in zip(groups,dict.fromkeys(i['group'] for i in items.values()),strict=True):
        ids=[(i,k,o) for i,(k,o) in enumerate(items.items(),1) if o['group']==group]
        rows.append(f'<section><div><h2>{title}</h2><small>{len(ids)} examples</small></div><p>{copy}</p><ol>')
        for i,k,o in ids:
            state='half' if o['kind']=='scroll' else 'end' if k in {'fan','lotus','radio','vault','pages','steps3','glasshouse','scope','filltool'} else 'initial'
            path=base/folder/'frames'/f'{prefix}{k}-chromium-360-motion-{state}.png'
            raw=path.read_bytes()
            height=int.from_bytes(raw[20:24],'big')
            tall='tall' if height>510 else ''
            img=b64encode(raw).decode('ascii')
            rows.append(f'<li><a href="preview.html#{i}"><figure class="{tall}"><img alt="" src="data:image/png;base64,{img}"></figure>'
                        f'<div class="caption"><small>{i:02}</small><span>{escape(o["title"])}</span><span aria-hidden="true">↗</span></div></a></li>')
        rows.append('</ol></section>')
    rows.append('</main><footer>Local captures · Chromium · 360 px<a href="#">Back to top ↑</a></footer></html>')
    return ''.join(rows)


if __name__=='__main__':(REPORT/'index.html').write_text(build(Path(sys.argv[1])))
