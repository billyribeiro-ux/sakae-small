"""Versioned additional checks. The original paired results are immutable."""
from agent8 import *
from skill_grade import grade
def inspect_task(t,folder,live=False):
    a=read(folder/(t['id']+'.answer.json'))
    text=a['text']
    g=grade(t,text,folder,live)
    findings=list(g['issues'])
    extra={}
    if not any(x.startswith('format ') for x in findings):
        spec=parse(text,t['track'])
        extra=json.loads(subprocess.check_output(['node',HERE/'geometry.cjs'],text=True,input=json.dumps([spec])))[0]
        findings.extend(extra['issues'])
        if t['axis'].startswith('r') and spec['start']!=spec['end']:findings.append('Pivot should stay fixed during rotation.')
        if len(spec['moving'])>(12 if t['track']=='3d' else 10) or len(spec['fixed'])>(9 if t['track']=='3d' else 8):
            findings.append('Too many shapes. Use fewer distinct parts.')
    return dict(output=digest(a),grade=digest(g),original_pass=g['passed'],extra=extra,issues=findings,passed=not findings)
def measure(m):
    return {t['id']:inspect_task(t,RUN/m) for t in panel2()}
if __name__=='__main__':
    for m in ARMS:
        report=measure(m)
        f=RUN/(m+'.quality.json')
        if not f.exists():save(f,report)
        need(report==read(f),'quality drift')
        print(m,[k for k,x in report.items() if x['passed']])

