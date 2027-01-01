"""Offline review book. Render only verified PNGs and escape every code string."""
from experiment import *
from checks import fixtures
from html import escape
import base64
import showcase

STYLE="""
:root{font:16px/1.55 -apple-system,BlinkMacSystemFont,system-ui,sans-serif;color:#202321;background:#f6f6f2}
*{box-sizing:border-box}body{max-width:1220px;margin:auto;padding:2rem clamp(1rem,4vw,5rem)}
h1{font-size:clamp(2.7rem,5vw,5rem);line-height:1.02;letter-spacing:-.045em;margin:.4em 0}
h2{font-size:clamp(1.55rem,3vw,2.45rem);letter-spacing:-.035em;margin-top:2em;line-height:1.12}
h3{font-size:1.25rem}p{max-width:70ch}small,header{font:600 .8rem/1.5 ui-monospace,monospace;letter-spacing:.05em}
header,summary{display:flex;justify-content:space-between;gap:.75rem;align-items:baseline;flex-wrap:wrap}
header{padding-bottom:1em;text-transform:uppercase;border-bottom:2px solid}
summary{padding:1rem 0;cursor:pointer;font-size:1.05rem;overflow-wrap:anywhere}
summary:after{content:'+';margin-left:.5em}details[open]>summary:after{content:'−'}
details{border-top:1px solid #bdc2bd}details:last-child{border-bottom:1px solid #bdc2bd}summary span{flex:1;min-width:9em}
pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:1rem;background:#e8ece8;font:14px/1.5 ui-monospace,monospace}
p,li{overflow-wrap:anywhere}b{color:#04624c}.fail{color:#962d17}figure{margin:0;min-width:0}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:1rem}.grid img{max-width:100%;height:auto;display:block;border:1px solid #d5d8d2}
.mobile{display:grid;grid-template-columns:repeat(3,1fr);gap:1rem}.mobile img{max-width:100%}
figcaption{margin:.6rem 0 1.2rem;font-size:.88rem}a{color:#115945;text-underline-offset:4px}
@media(max-width:700px){.grid,.mobile{grid-template-columns:1fr}.mobile img{max-height:70vh}body{padding-top:1rem}}
"""


def content(base):
    scores=read(RESULTS/'scores.json')
    alerts=read(RESULTS/'public_contracts.json')['records']
    tasks=rows(HERE/'briefs.jsonl')
    controls=read(HERE/'private.json')
    manifest=read(base/'renders/production.json')
    frames={(r['id'],r['width']):r['frames'] for r in manifest['runs']}
    def picture(k,width,label,caption):
        item=frames[k,width][label]
        raw=(base/'renders'/item['file']).read_bytes()
        require(sha(raw)==item['sha256'],k)
        b64=base64.b64encode(raw).decode()
        return f'<figure><img src="data:image/png;base64,{b64}" alt="{escape(caption)}"><figcaption>{escape(caption)}</figcaption></figure>'
    parts=['''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
      <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; base-uri 'none'">
      <title>V4 local review</title><style>'''+STYLE+'''</style>
      <header><span>Sakae Mini / V4</span><span>Local evaluation &nbsp; 04</span></header><main>
      <h1>First-pass review</h1>''']
    total=scores['total']
    parts.append(f"<p><strong>{total['passed']} of {total['total']} passed.</strong> One completion per request on the untrained-for-V4 Qwen base. The gate requires all 38. Each result below keeps the original response separate from the control used to validate the grader.</p>")
    parts.append('<p><a href="#failures">Inspect failed tasks</a> &nbsp; <a href="#passes">Inspect passes</a></p>')
    parts.append('<h2>Independent training examples</h2><p>I built these Svelte studies separately from the test panel. The images are production browser captures. They show what the proposed lessons teach. They are excluded from the model score.</p><div class="mobile">')
    for k in showcase.ART:
        parts.append(picture(k,390,'after' if k=='optic' else 'before',showcase.ART[k][1]+' at 390 px'))
    parts.append('</div>')
    for k in showcase.ART:
        parts.append('<details><summary><span>'+escape(showcase.ART[k][1])+' · desktop</span></summary><div class="grid">')
        parts.append(picture(k,1280,'before','Initial render')+picture(k,1280,'after','After keyboard activation')+'</div></details>')
    for ok,tag,title in [(False,'failures','Failures'),(True,'passes','Passes')]:
        parts.append(f'<h2 id="{tag}">{title}</h2>')
        for n,t in enumerate(tasks):
            k=t['id']
            d=scores['decisions'][k]
            if d['passed'] is not ok:continue
            raw=read(base/'fresh'/(k+'.answer.json'))
            grade=read(base/'fresh'/(k+'.grade.json'))['grade']
            status='<b>Pass</b>' if ok else '<b class="fail">Fail</b>'
            panel='Primary' if n<32 else 'Project'
            parts.append(f'<details><summary>{status}<span>{escape(k)} · {escape(t["track"])}</span><small>{panel} · {d["tokens"]:,} tokens</small></summary>')
            def section(label,body):
                if body:parts.append('<h3>'+escape(label)+'</h3><pre>'+escape(body.strip())+'</pre>')
            section('Brief',t['prompt'])
            section('Grader',grade['reason']+'\n'+grade.get('evidence',''))
            if k in alerts:section('Advisory checks after scoring','\n'.join(alerts[k]['issues']))
            section('Model output',raw['text'] if raw['text'].strip() else 'No final answer before the token limit.')
            if not ok:
                src=fixtures(t,controls[k])[0]
                section('Passing grader control · excluded from training and score',src)
            parts.append('</details>')
    return ''.join(parts)+'</main></html>\n'


if __name__=='__main__':
    (RESULTS/'review.html').write_text(content(Path(sys.argv[1])))

