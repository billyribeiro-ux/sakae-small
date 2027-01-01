"""A stricter, supplemental runtime check. Leave the historical graphics grade unchanged."""
from pathlib import Path
import sys,json,tarfile
from v4_score_pilot import ROOT,sha,frozen
TARGET=ROOT/'reports/v4_canvas_runtime.json'
ARCHIVE=ROOT/'exports/v4_specialist_generations_20261231.tar.gz'

def works(row):
    if len(row['views'])!=4 or {(v['width'],v['reduced']) for v in row['views']}!={(w,r) for w in (390,1440) for r in (False,True)}:
        return False
    for v in row['views']:
        g=v.get('graphics')
        if not v['ok'] or not g or g['compileFailures'] or g['linkFailures']:return False
        if v['reduced']:
            if g['draws'] or not g['poster']:return False
        elif not (g['validDraws'] and g['pixelVariation'] and g['visibleCanvas']):return False
    return True

def summarize(rows):
    report=json.loads((ROOT/'reports/v4_specialist.json').read_text())
    if sha(ARCHIVE.read_bytes())!=report['archive']:raise ValueError('Archive mismatch')
    with tarfile.open(ARCHIVE) as f:
        gpu=json.load(f.extractfile('graphics.json'))
    ids={t['id'] for t in frozen() if t.get('subtrack')=='svelte5_webgl_canvas'}
    scores={r['id']:r for r in gpu if r['id'] in ids}
    positive,=[r for r in rows if r['stage']=='control' and r['id']=='webgl']
    items=[r for r in rows if r['stage']=='canvas']
    if len(items)!=5 or {r['id'] for r in items}!=ids or not works(positive):
        raise ValueError('Missing browser coverage or failed WebGL control')
    for r in items:
        if r['response']!=scores[r['id']]['response_sha256']:raise ValueError('Different answer')
    return dict(cases=len(items),frozen_pass=sum(x['passed'] for x in scores.values()),
        browser_pass=sum(works(r) for r in items),both=sum(works(r) and scores[r['id']]['passed'] for r in items),
        positive_control=True,archive=report['archive'],
        condition='Two widths. Normal motion requires a visible canvas, a valid WebGL draw and varied pixels with a 2.5 second readiness window. Reduced motion requires a visible loaded poster without WebGL draws. Browser offline.')

if __name__=='__main__':
    data=json.loads((Path(sys.argv[1]) if len(sys.argv)>1 else TARGET).read_text())
    record=summarize(data['rows'])
    if len(sys.argv)>1:
        TARGET.write_text(json.dumps(dict(**data,summary=record),indent=2)+'\n')
    elif record!=data['summary']:raise ValueError('Changed canvas report')
    print(record)
