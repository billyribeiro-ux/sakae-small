"""Verify grades and frame evidence and emit the compact decision for the release."""
import base64
import json
from collections import Counter
from pathlib import Path
import sys
from html import escape
from run import ROOT, DIR, sha, digest, validate
from grade import require, lines
from report import fresh_detail
from checks import load
from v4_firstpass_gate import REPORT, RECEIPT, TRACKS

DEST = ROOT/'reports/blind'
WEB = {'layout','svelte','motion','3d'}


def read(file):
    return json.loads(file.read_bytes())


def emit(path, raw, verify):
    if verify:
        require(path.read_bytes() == raw, 'recount mismatch ' + path.name)
    else:
        path.write_bytes(raw)


def audit(base, verify):
    lock = validate(base/'controls')
    tasks = {t['id']: t for t in load()[0]}
    records = lines(base/'blind/fresh.jsonl')
    grades = lines(base/'blind/scored.jsonl')
    stored = read(DEST/'scores.json')
    meta = read(base/'blind/fresh.json')
    require(digest(records)==stored['responses'] and stored['results']==digest(grades)
            and stored['inputs']==digest(list(tasks.values()))==meta['tasks'], 'unbound grades')
    require(len(grades)==len(records)==len(tasks)==32 and {g['id'] for g in grades}==set(tasks), 'missing tasks')
    require([r['id'] for r in records] == sum(meta['batches'],[]), 'reorder or retry')
    require(meta['attempts']==1 and meta['temperature']==0 and meta['thinking'] is False
            and meta['runner']==lock['runner'] and meta['cap']==6144, 'changed decoding')
    rows = []
    observations = Counter()
    gallery = []
    def observe(label, folder, items):
        for g in items:
            k = g['id']
            runs,frames = fresh_detail(dict(track=g['track'],id=k),g,folder/'frames')
            observations[label+'_runs'] += runs
            observations[label+'_frames'] += frames
            if g['track'] in WEB:
                gallery.append((label,folder,g))
    for r,g in zip(records,grades,strict=True):
        t = tasks[g['id']]
        require(r['task']==digest(t) and g['submission']==digest(r) and r['response']==sha(r['text'].encode())
                and t['id']==r['id'] and t['track']==g['track'] and g['at_limit'] is (r['tokens']==6144)
                and 0 < r['tokens'] <= r['cap'] == 6144, 'unbound input '+r['id'])
        rows.append(dict(prompt=r['prompt'], submission=g['submission'],track=g['track'],passed=g['grade']['passed']))
    n = sum(r['passed'] for r in rows)
    require(Counter(g['track'] for g in grades) == TRACKS and n==stored['passed']
            and stored['passed_threshold'] is (n==32) and stored['percent']==n*100/32,'wrong score')
    for k,size in TRACKS.items():
        require(stored['tracks'][k]==[sum(r['passed'] for r in rows if r['track']==k),size], k)
    observe('blind',base/'blind',grades)
    require(observations['blind_frames']==stored['verified_frames'],'frame count')
    corrections = read(DEST/'repairs.json')['rows']
    for stage in ('before','after'):
        folder = base/'repairs'/stage
        items = [g for p in sorted(folder.glob('*.json')) for g in read(p)]
        index = {g['id']:g for g in items}
        require(len(items)==len(index)==len(corrections)==27 and not set(index)&set(tasks),'repair panel')
        for row in corrections:
            g=index[row['id']]
            require(g['response']==row['original'] and row['sha256']==sha((ROOT/row['fix']).read_bytes())
                    and g['source']==row['sha256' if stage=='after' else 'original']
                    and g['grade']['passed'] is (stage=='after'), 'repair binding')
        observe(stage,folder,items)
    require(len(lock['controls'])==6 and stored['controls']==64 and stored['policy']==lock['rule'],'controls')
    gate = dict(receipt=sha(RECEIPT.read_bytes()),model=meta['model'],revision=meta['revision'],
                attempts=1,guided=False,controls=64,decisions=rows,panel=sha((DIR/'lock.json').read_bytes()),
                results=stored['results'],responses=stored['responses'])
    for path,obj in [(REPORT,gate),(DEST/'observation-counts.json',dict(observations))]:
        emit(path,(json.dumps(obj,indent=2)+'\n').encode(),verify)
    emit(DEST/'renders.html',render(gallery,n).encode(),verify)
    print(n, 'blind wins',dict(observations))


def render(gallery,n):
    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>V4 · Browser evidence</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1260px;padding:4vw;background:#eeeae2;color:#172d29;font:16px/1.5 system-ui}
h1,h2,h3,p,figure{margin:0}h1{font:normal clamp(36px,6vw,72px)/1.1 Georgia,serif;letter-spacing:-.035em}
h2{font:normal clamp(28px,4.2vw,52px) Georgia,serif;margin:1.6em 0 .3em}p{margin-top:.6em;max-width:80ch;overflow-wrap:anywhere}
small,figcaption{font:13px monospace;letter-spacing:.06em;display:block;margin:.6rem 0}
section{border-top:1px solid #81908b;padding:2rem 0;margin-top:1.5rem}
section>div,details div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(290px,100%),1fr));gap:1rem;margin-top:1rem}
img{width:100%;height:auto;display:block;border:1px solid #233a3033}summary{cursor:pointer;padding:.9em 0}
details{margin-top:1rem;border-top:1px dotted #81908b}
a{color:#154d41}nav{display:flex;flex-wrap:wrap;gap:1em;margin-top:1em}
</style><main><small>SAKAE MINI / LOCAL REVIEW</small><h1>Browser evidence</h1>
<p>First answers and maintainer corrections are separate. Each picture is an unedited Chromium capture. Mobile views are 360 pixels wide and desktop views are 1280 pixels wide. Both are 820 pixels high.</p>
<nav><a href="#blind">New blind panel</a><a href="#after">Repaired files</a><a href="#before">Original failures</a></nav>"""]
    for stage,title,caption in [
        ('blind','New blind panel',f'Base model, one attempt per task. {n} of 32 passed across all skills. Only the 12 visual tasks appear here.'),
        ('after','Repaired files','Maintainer work on the earlier panel. These files contributed zero points to the model score.'),
        ('before','Original failures','Replays of the same 12 earlier visual tasks before correction.')]:
        parts.append(f'<h2 id="{stage}">{title}</h2><p>{caption}</p>')
        for label,folder,g in gallery:
            if stage != label:
                continue
            status = 'PASS' if g['grade']['passed'] else 'FAIL'
            reason = escape(g['grade']['reason'])
            parts.append(f'<section><small>{escape(g["track"]).upper()} / {status}</small><h3>{escape(g["id"]).title()}</h3><p>{reason}</p>')
            for run in g['grade'].get('runs',[]):
                if run['name']!='chromium' or run['reduced'] or not run['frames']:
                    continue
                desktop = run['width']==1280
                if not desktop:
                    parts.append('<details><summary>Phone captures</summary>')
                parts.append('<div>')
                for k,frame in run['frames'].items():
                    if k in ('back','recovered','early','start'):
                        continue
                    image=base64.b64encode((folder/'frames'/frame['file']).read_bytes()).decode()
                    alt=escape(g['id']+' '+k+' at '+str(run['width']))
                    parts.append(f'<figure><img loading="lazy" alt="{alt}" src="data:image/png;base64,{image}"><figcaption>{escape(k)}</figcaption></figure>')
                parts.append('</div>' if desktop else '</div></details>')
            if not any(run['frames'] for run in g['grade'].get('runs',[])):
                parts.append('<p>No captured frame. See the failure above.</p>')
            parts.append('</section>')
    return '\n'.join(parts+['</main></html>\n'])


if __name__=='__main__':
    audit(Path(sys.argv[1]),'--verify' in sys.argv)
