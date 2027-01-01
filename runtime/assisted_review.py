"""Independent triage and optional local Q6 review. Never execute generated patches."""
import json, sys, argparse
from pathlib import Path
if __package__:
    from .review_checks import signals
else:
    from review_checks import signals
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pipeline'))
from v4_review_head import hidden,encode,snippet,fingerprint
from v4_replay_mlx import start,decode

def review_inputs(model,tok,source):
    import numpy as np
    archive=ROOT/'exports/v4_q6_review_head.npz'
    info=json.loads((ROOT/'reports/v4_review_head.json').read_text())
    if fingerprint(archive)!=info['parameters'] or fingerprint(ROOT/'reports/v4_live_hashes.json')!=info['model_hashes']:
        raise ValueError('Review weights or reference changed')
    with np.load(archive,allow_pickle=False) as params:
        w=params['weight']
        b=float(params['bias'])
    output=[]
    for t in source:
        prompt=t['messages'][-1]['content']
        code=snippet(prompt)
        if not code:raise ValueError('Supply fenced source')
        ids=encode(tok,code)
        if len(ids)>4096:raise ValueError('Review input exceeds the tested window')
        score=float(hidden(model,[ids])[0]@w+b)
        notes=signals(code)
        messages=list(t['messages'])
        if score>0 or notes:
            advisory='\n'.join('Line '+str(n['line'])+' ('+n['code']+'): '+n['message'] for n in notes)
            if score>0:advisory+='\nAn independent source classifier requests careful review. It can be wrong.'
            messages[-1]=dict(role='user',content=prompt+'\n\nLocal checks requested review. Treat these as leads, verify against the source, and report only reproducible defects.\n'+advisory+
                '\nFor a confirmed blocker return FAIL with a minimal patch. Include the exact file, line, evidence and impact. The search string must be unique and verbatim, with a concrete replacement and regression check. If the lead is spurious return PASS.')
        output.append(dict(id=t['id'],track='ship_auditor',messages=messages,flagged=bool(notes or score>0),
                          signals=notes,margin=score))
    return output

def main():
    p=argparse.ArgumentParser()
    p.add_argument('file',type=Path)
    p.add_argument('--generate',action='store_true')
    args=p.parse_args()
    if not args.file.is_file() or args.file.stat().st_size>65536:raise ValueError('Expected one short source file')
    code=args.file.read_text()
    if chr(96)*3 in code:raise ValueError('Nested fences are unsupported')
    messages=[dict(role='system',content='Audit this source for shipping blockers. Respond with JSON containing verdict, escalation_reason, findings, patches and regression_test_patch.'),
              dict(role='user',content='File: '+chr(96)+str(args.file)+chr(96)+'\n'+chr(96)*3+'\n'+code+'\n'+chr(96)*3)]
    model,tok=start(6)
    row,=review_inputs(model,tok,[dict(id='review',messages=messages)])
    print(json.dumps(dict(needs_review=row['flagged'],signals=row['signals'],advisory_only=True)))
    if args.generate:
        from mlx_lm import generate
        from mlx_lm.sample_utils import make_sampler
        prompt=tok.apply_chat_template(row['messages'],tokenize=False,enable_thinking=False,add_generation_prompt=True)
        from review_patch import check
        generated=generate(model,tok,prompt=prompt,max_tokens=1024,sampler=make_sampler(temp=0.))
        print(json.dumps(dict(validation=check(generated,messages[-1]['content']),raw=generated)))
if __name__=='__main__':main()
