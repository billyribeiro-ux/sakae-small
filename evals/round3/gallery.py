"""Emit a static gallery with local captures and no executable model text."""
from score_round import verify,check,read,lines,require,sys,Path,DEST
from stage import ART
from html import escape
import base64

def build(base,verify_only=False):
    tasks={t['id']:t for t in verify(base)[0]}
    gallery=[]
    for row in lines(base/'unseen/grades.jsonl'):
        track=tasks[row['id']]['track']
        if track in ('3d','motion','layout','svelte'):
            gallery.append(('blind',base/'unseen',dict(row,track=track)))
    for row in sorted((base/'diagnostics/visual').glob('*.json')):
        gallery.append(('corrected',row.parent,read(row)))
    for label in ('before','after'):
        folder=base/'replay'/label
        for group in ('scene','animation','dialog','component','project'):
            for row in read(folder/(group+'.json')):
                gallery.append((label,folder,row))
    for key,(track,*_) in ART.items():
        grade=read(base/'studio'/(key+'.json'))['positive']
        gallery.append(('studio',base/'studio/True',dict(track=track,id=key,grade=grade)))
    require(len(gallery)==70,'gallery coverage')
    output=render(gallery,read(DEST/'scores.json')['total']['passed']).encode()
    file=DEST/'renders.html'
    if verify_only:require(file.read_bytes()==output,'gallery mismatch')
    else:file.write_bytes(output)
    print(len(gallery),output.count(b'<img '),'captures')

def render(gallery,n):
    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:">
<title>V4 · Round 3 browser evidence</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1260px;padding:4vw;background:#eeeae2;color:#172d29;font:16px/1.5 system-ui}
h1,h2,h3,p,figure{margin:0}h1{font:normal clamp(36px,6vw,72px)/1.1 Georgia,serif;letter-spacing:-.035em}
h3{overflow-wrap:anywhere}h2{font:normal clamp(28px,4.2vw,52px) Georgia,serif;margin:1.6em 0 .3em}p{margin-top:.6em;max-width:80ch;overflow-wrap:anywhere}
small,figcaption{font:13px monospace;letter-spacing:.06em;display:block;margin:.6rem 0}
section{border-top:1px solid #81908b;padding:2rem 0;margin-top:1.5rem}
section>div,details div{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(290px,100%),1fr));gap:1rem;margin-top:1rem}
img{width:100%;height:auto;display:block;border:1px solid #233a3033}summary{cursor:pointer;padding:.9em 0}
details{margin-top:1rem;border-top:1px dotted #81908b}
a{color:#154d41}nav{display:flex;flex-wrap:wrap;gap:1em;margin-top:1em}
</style><main><small>SAKAE MINI / LOCAL REVIEW</small><h1>Round 3 browser evidence</h1>
<p>First answers and maintainer corrections are separate. Each picture is an unedited Chromium capture. Mobile views are 360 pixels wide and desktop views are 1280 pixels wide. Both are 820 pixels high.</p>
<nav><a href="#blind">New blind panel</a><a href="#corrected">Current corrections</a><a href="#after">Earlier repairs</a><a href="#before">Original failures</a><a href="#studio">Practice examples</a></nav>"""]
    for stage,title,caption in [
        ('blind','New blind panel',f'Base model, one attempt per task. {n} of 38 passed across all skills. Only the 16 visual tasks appear here.'),
        ('corrected','Current corrections','Reference work after the first submission. Compare the captures with the model results above.'),
        ('after','Earlier repairs','Maintainer work on the earlier panel. These files contributed zero points to the model score.'),
        ('studio','Practice examples','Six independent examples prepared for review. All six passed their interaction checks.'),
        ('before','Original failures','Replays of the same 16 earlier visual tasks before correction.')]:
        parts.append(f'<h2 id="{stage}">{title}</h2><p>{caption}</p>')
        for label,folder,g in gallery:
            if stage != label:
                continue
            status = 'PASS' if g['grade']['passed'] else 'FAIL'
            reason = escape(g['grade']['reason']) if status=='FAIL' else 'All required checks passed.'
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



if __name__=='__main__':build(Path(sys.argv[1]))
