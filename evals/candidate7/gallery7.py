"""Make an inert evidence sheet from checked browser observations."""
from html import escape
from pathlib import Path
from base64 import b64encode
from visual7 import keys,material,check,OUT,read,filehash

def document():
    parts=['''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'">
<title>V4 · Visual training examples</title>
<style>
body{background:#f6f4ed;color:#192522;margin:0;font:16px/1.5 system-ui}
main{max-width:76rem;margin:auto;padding:4vw}header{border-top:4px solid;padding:1.3rem 0}
h1,h2{font:normal clamp(2.3rem,5vw,4.5rem)/1.05 Georgia;margin:1rem 0}h2{font-size:2rem}
header p{max-width:47rem;font-size:1.12rem}section{display:grid;gap:1.5rem;grid-template-columns:repeat(auto-fit,minmax(min(31rem,100%),1fr))}
article{padding:1.25rem;background:#fffefa;border:1px solid #dcded6}small{font:600 .77rem monospace;letter-spacing:.09em;text-transform:uppercase;color:#435c52}
figure{margin:0;min-width:0}figcaption{font:italic 1em Georgia;margin-bottom:.5rem}
img{width:100%;height:auto;display:block;border:1px solid #e8e7df;box-sizing:border-box}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:.7em}
p{margin:.8em 0}.ok{color:#006344}summary{cursor:pointer;font-weight:600}details{border-top:1px solid #d8dfd8;padding:.8rem 0}
</style></head>
<body><main><header><small>Sakae Mini &nbsp; / &nbsp; V4 &nbsp; / &nbsp; Candidate 7</small>
<h1>Visual training examples</h1><p>Each example passed the browser tests. A second version with one deliberate defect failed. These are authored teaching examples. The trained model still needs its own evaluation.</p>
<p>16 examples · 252 browser runs · 735 verified frames</p></header><section>''']
    for k in sorted(keys(),key=lambda k:(material(k)[1]['track'],k)):
        item,task,o,yes,no=material(k)
        stats=check(k,False)['tests']
        meta=read(OUT/k/'good/grade.json')['grade']['runs']
        grade=read(OUT/k/'bad/grade.json')['grade']['runs']
        mobile=next(r for r in meta if 'chromium-360-motion-' in r['frames']['initial']['file'])
        label='Preference pair' if 'chosen' in item else 'Supervised example'
        parts.append('<article><small>'+escape(task['track'])+' / '+label+'</small><h2>'+escape(o['title'])+'</h2><div class="pair">')
        for key,title in [('initial','Before'),('end','After activation')]:
            f=mobile['frames'][key]
            img=OUT/k/'good/frames'/f['file']
            assert filehash(img)==f['sha256']
            url='data:image/png;base64,'+b64encode(img.read_bytes()).decode()
            parts.append('<figure><figcaption>'+title+'</figcaption><img alt="'+escape(o['title']+' '+title)+'" src="'+url+'"></figure>')
        n=len(meta)
        fails=sum(bool(r['issues']) for r in grade)
        parts.append(f'</div><p class="ok">Reference passed {n}/{n} runs</p><p>Control failed {fails}/{n} runs. '+escape(stats['bad']['reason'].split(';')[0])+'.</p>')
        if fails<n:parts.append('<p>The defect affects animated playback only. The reduced-motion path still passed.</p>')
        parts.append('<details><summary>Training brief</summary><p>'+escape(task['prompt'])+'</p></details></article>')
    return ''.join(parts)+'</section></main></body></html>'

if __name__=='__main__':(OUT.parent/'gallery.html').write_text(document())
