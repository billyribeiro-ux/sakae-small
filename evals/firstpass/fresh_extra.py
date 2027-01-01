"""Explain format failures and test every complete, separately supplied UI block.
No result here counts as a first-pass success. Raw answers stay unchanged.
"""
import argparse
import json
from pathlib import Path
from infer import HERE, digest, inputs, sha
from report import load_rows, check_grade
from score import bench, grade_new
from seal import validate
from diagnose import diagnosis


def diagnose(folder):
    validate()
    tasks={t['id']:t for t in inputs('fresh')}
    references=json.loads((HERE/'oracles.json').read_bytes())
    answers={r['id']:r for r in load_rows(folder/'fresh.jsonl')}
    path=folder/'fresh-extra.jsonl'
    recorded={r['id']:r for r in load_rows(path)} if path.exists() else {}
    for grade in load_rows(folder/'fresh-grades.jsonl'):
        key=grade['id']
        t=tasks[key]
        r=answers[key]
        check_grade(t,r,grade)
        if key in recorded:
            if recorded[key]['submission']!=digest(r):
                raise ValueError('candidate changed')
            continue
        info=dict(id=key,submission=digest(r),parts=[])
        if t['track'] in ('rust_build','rust_repair','wasm32'):
            code=bench.extract_code_block(r['text'],('rust','rs'))
            info['standalone']=diagnosis(code,t['track']=='wasm32')
        if grade['grade']['reason']=='expected one file':
            for n,(header,code) in enumerate(bench.FENCE_RE.findall(r['text'])):
                lang=header.strip().lower().split(' ',1)[0]
                if lang not in ('svelte','html','ts','typescript',''):
                    continue
                g=grade_new(t,code,references[key],folder/'extracted'/key/str(n))
                info['parts'].append(dict(index=n,lang=lang,source=sha(code.encode()),evidence=g))
        print(key,info.get('standalone',{}).get('status'),[p['evidence']['reason'][:96] for p in info['parts']],flush=True)
        with path.open('a') as w:
            print(json.dumps(info),file=w)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    diagnose(parser.parse_args().directory)
