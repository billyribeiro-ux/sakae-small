"""Make an offline preview of the exact production scenes from a verified local build."""
import base64
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pipeline'))
import v4_kinetic as study


def bundle(work):
    dist=work/'dist/assets'
    css,=dist.glob('*.css')
    code,=dist.glob('*.js')
    proof=json.loads(study.PROOF.read_bytes())
    study.validate(proof)
    if json.loads((work/'metrics.json').read_bytes())!=proof['results']:
        raise ValueError('Use the browser-verified build directory')
    for key,body in study.variants():
        if (work/(key+'.svelte')).read_text().strip()!=body:
            raise ValueError('Stale source '+key)
    enc=lambda path:base64.b64encode(path.read_bytes()).decode('ascii')
    links=[]
    for index,(name,instruction) in enumerate([
        ('Estuary','Scroll through the tide or choose a plate.'),
        ('Luminaire','Adjust the aperture and watch the fins turn.'),
        ('Pressing','Change editions while the record is moving.')],1):
        photo=enc(study.GALLERY/f'kinetic-{name}-1280-first.png')
        links.append(f'<a href="?study={index}#{name}"><img src="data:image/png;base64,{photo}" width="1280" height="800" alt=""><b>0{index} / {name} ↗</b>{instruction}</a>')
    out="""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Motion studies · Sakae Mini V4</title><style>
*{box-sizing:border-box}body{margin:0}
main{min-height:100vh;background:#f4f1ea;color:#21211d;padding:8vw 5vw;font:16px/1.4 system-ui}
main h1{font:normal clamp(3rem,8.7vw,14rem)/.94 Georgia;letter-spacing:-.07em;margin:.3em 0 .5em}
main div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(325px,100%),1fr));gap:28px}
main a{color:inherit;text-decoration:none;padding-bottom:20px;border-bottom:1px solid #a6a599}
main a:is(:focus-visible,:hover) b{text-decoration:underline}
main img{width:100%;height:auto}main b{display:block;font-size:1.22em;margin:1em 0 .2em}
"""+css.read_text()+"""</style><body><main><strong>SAKAE MINI &nbsp; / &nbsp; V4</strong>
<h1>Motion studies</h1><p>Open a study. Use your browser’s Back button to return.</p><div>"""+''.join(links)+"""</div></main>
<script>if(['#Estuary','#Luminaire','#Pressing'].includes(location.hash)){
document.querySelector('main').remove()
const loader=document.createElement('script')
loader.type='module'
loader.src='data:text/javascript;base64,"""+enc(code)+"""'
document.body.append(loader)
}</script></body></html>"""
    (ROOT/'reports/kinetic_gallery.html').write_text(out)


if __name__=='__main__':
    bundle(Path(sys.argv[1]))
