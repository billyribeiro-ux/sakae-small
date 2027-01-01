"""Produce an inert local review sheet. Never embed candidate HTML or JavaScript."""
from html import escape
from pathlib import Path
import base64
import json
import sys
from infer import inputs,sha
from report import PUBLIC,load_rows,verify_frames,VISUAL,require

STYLE="""
:root{font:16px/1.45 system-ui;color:#1b2027;background:#f7f6f2}
body{overflow-wrap:anywhere;margin:0 auto;padding:3vw;max-width:1540px}
header{border-bottom:2px solid;padding-bottom:2rem}
h1{font-size:clamp(3rem,6vw,6rem);line-height:1;letter-spacing:-.06em;margin:.1em 0}
h2{font-size:2rem;letter-spacing:-.04em;line-height:1.08}
p{max-width:78ch}
.small,summary,figcaption{font:600 .8rem/1.5 ui-monospace,monospace}
.small,figcaption{text-transform:uppercase;letter-spacing:.06em}
summary{cursor:pointer;padding:10px 0}
section{border-bottom:1px solid #a9a9a3;padding:15px 0 32px}
.strip{display:flex;align-items:flex-start;gap:12px;overflow-x:auto;padding:8px 0}
figure{margin:0;flex:none}
img{height:auto;display:block;max-height:450px;max-width:84vw;outline:1px solid #1112;background:white}
figcaption{margin:10px 0}
.fail{color:#982613}.ok{color:#126440}
a{color:inherit;text-underline-offset:3px}
"""
def strip(run,folder,caption):
    pics=run['frames']
    verify_frames(pics,folder)
    content=[]
    for name,record in pics.items():
        encoded=base64.b64encode((folder/record['file']).read_bytes()).decode('ascii')
        label=escape(f'{caption} · {name}')
        content.append(f'<figure><img loading="lazy" alt="{label}" src="data:image/png;base64,{encoded}"><figcaption>{label}</figcaption></figure>')
    return '<div class="strip">'+''.join(content)+'</div>'


def emit(base):
    panels=['<!doctype html><html lang="en"><head><meta charset="utf-8">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">""",
        '<meta name="viewport" content="width=device-width,initial-scale=1">',
        '<title>Local V4 evaluation · Render review</title><style>',STYLE,
        '</style></head><body><header><p class="small">Sakae Mini / V4 preparation</p>',
        '<h1>First responses</h1>',
        '<p>Review actual browser captures at phone and desktop widths. Each strip scrolls horizontally. A behavior pass covers only the specified mechanical tests. Aesthetic quality remains unscored. The final section shows separate authored examples.</p></header>']
    prompts={r['id']:r['prompt'] for r in inputs('fresh')}
    raw=base/'runs'
    extra={r['id']:r for r in load_rows(raw/'fresh-extra.jsonl')}
    probes={r['id']:r for r in load_rows(raw/'probes/records.jsonl')}
    for row in load_rows(raw/'fresh-grades.jsonl'):
        if row['track'] not in VISUAL:
            continue
        g=row['grade']
        key=row['id']
        outcome='<span class="ok">Pass</span>' if g['passed'] else '<span class="fail">Fail</span>'
        panels.append(f'<section><p class="small">{escape(row["track"])} · {outcome}</p><h2>{escape(key.title())}</h2>')
        panels.append('<p>'+escape(g['reason'])+'</p><details><summary>Read the brief</summary><p>'+escape(prompts[key])+'</p></details>')
        results=[(g,raw/'frames','')]
        for part in extra[key]['parts']:
            n=part['index']
            results.append((part['evidence'],raw/'extracted'/key/str(n)/'frames',
                       f'Block {n+1} shown separately for diagnosis. Original verdict stands.'))
        if key in probes:
            probe=probes[key]
            if probe['imports_changed']:
                results.append((probe['observed'],raw/'probes','Separate offline import substitution. The status probe also checks opacity. No model credit.'))
        for evidence,folder,note in results:
            if note:
                panels.append('<p>'+escape(note+' '+evidence.get('reason',''))+'</p>')
            for r in evidence.get('runs',[]):
                if r['name']!='chromium':
                    continue
                desc=str(r['width'])+' px · '+('reduced' if r['reduced'] else 'standard')
                if note:
                    issues=', '.join(dict.fromkeys(r['errors']+r['issues']))[:175] or 'No reported event errors'
                    panels.append('<p class="small">'+escape(desc+' · '+issues)+'</p>')
                if r['width']==1280 or r['reduced']:
                    panels.append('<details><summary>'+desc+'</summary>'+strip(r,folder,desc)+'</details>')
                else:
                    panels.append(strip(r,folder,desc))
            if not evidence.get('runs'):
                panels.append('<p>No renderable submission in this check.</p>')
        panels.append('</section>')
    panels.append('<h2>Existing open briefs</h2><p>Supplemental component probes only. Some files require other project files or props. A blank page in this section alone does not establish a model failure.</p>')
    for row in load_rows(raw/'open-extra.jsonl'):
        for p in row['parts']:
            if p['kind']!='svelte':
                continue
            panels.append('<section><p class="small">'+escape(row['id'])+' · block '+str(1+p['index'])+'</p>')
            if p.get('error'):
                panels.append('<p>'+escape(p['error'])+'</p>')
            for r in p['runs']:
                if not r['reduced']:
                    panels.append(strip(r,raw/'extra-frames',str(r['width'])+' px'))
            panels.append('</section>')
    for doc in json.loads((raw/'documents/observations.json').read_bytes()):
        panels.append('<section><p class="small">'+escape(doc['id'])+' · original HTML document</p>')
        for r in doc['runs']:
            panels.append('<p>'+escape(' '.join(r['errors'])[:240])+'</p>')
            panels.append(strip(r,raw/'documents',str(r['width'])+' px'))
        panels.append('</section>')
    panels.append('<h2>Authored practice examples</h2><p>These separate examples received no model credit. They are outside the locked training set.</p>')
    checks=json.loads((base/'practice/checks.json').read_bytes())
    for name,record in checks.items():
        panels.append('<section><h2>'+escape(name)+'</h2>')
        for run in record['tests']:
            if run['name']=='chromium' and not run['still'] and not run['noGPU']:
                panels.append(strip(run,base/'practice',str(run['w'])+' px'))
        panels.append('</section>')
    panels.append('</body></html>')
    html=''.join(panels)
    require('<script' not in html.lower(),'unexpected script')
    path=PUBLIC/'renders.html'
    path.write_text(html)
    print(path,html.count('<img '),'screenshots',sha(path.read_bytes()))


if __name__=='__main__':
    emit(Path(sys.argv[1]))
