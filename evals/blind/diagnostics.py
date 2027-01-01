"""Unscored compiler and runtime diagnostics for all native and format-rejected web answers."""
import json
from pathlib import Path
import re
import sys
import tempfile
from run import validate, digest, sha, ROOT, DIR
from checks import load, grade, score
from diagnose import diagnosis


def compiler_probe(task, response, oracle):
    # Keep all witnesses and warnings, and ask rustc to forbid unsafe items,
    # including nested allow attributes. No heuristic match on comment text.
    original = (DIR / 'rust_worker.py').read_text()
    probe = original.replace(r'\bunsafe\b|', '').replace('bench.rust_source(folder,code+injected)',
                         r"bench.rust_source(folder,'#![forbid(unsafe_code)]\n'+code+injected)")
    if probe == original or 'forbid(unsafe_code)' not in probe:
        raise RuntimeError('unrecognized worker')
    with tempfile.TemporaryDirectory() as tmp:
        worker = Path(tmp) / 'rust_worker.py'
        worker.write_text(probe)
        old = score.HERE
        try:
            score.HERE = worker.parent
            return score.sandbox(task, response, oracle['test'])
        finally:
            score.HERE = old


def run(base, partial):
    validate(base/'controls')
    rows, checks = load()
    tasks = {t['id']:t for t in rows}
    def read(file):
        return list(map(json.loads, (base/'blind'/file).read_bytes().splitlines()))
    raw = {r['id']: r for r in read('fresh.jsonl')}
    out = base/'diagnostics'
    out.mkdir(exist_ok=True)
    data = []
    for record in read('scored.jsonl'):
        key = record['id']
        task, src = tasks[key], raw[key]['text']
        if record['submission'] != digest(raw[key]) or raw[key]['response'] != sha(src.encode()):
            raise ValueError(key)
        item = dict(id=key, submission=record['submission'], track=task['track'],
                    sealed=record['grade']['reason'])
        if task['track'] in ('rust_build', 'rust_repair', 'wasm32'):
            blocks = re.findall(r'```(?:rust|rs)[ \t]*\n(.*?)(?:```|\Z)', src, re.S)
            if not blocks:
                blocks = [src]
            item['fragments'] = []
            for index, code in enumerate(blocks):
                result = diagnosis(code, task['track']=='wasm32')
                item['fragments'].append(dict(index=index, hash=sha(code.encode()), **result))
            if item['sealed'] == 'unsafe_or_warning_suppression':
                item['compiler_probe'] = compiler_probe(task, src, checks[key])
        elif task['track'] == 'shipping':
            # Exercise even an unnecessary replacement. A wrong verdict fails regardless.
            try:
                patch = json.loads(src).get('replacement')
            except (ValueError, AttributeError):
                patch = None
            item['expected'] = checks[key]['expected']
            item['fragments'] = []
            if isinstance(patch, str):
                result = grade(task | dict(track='ts_repair'), patch, checks[key], out/'patches')
                item['fragments'].append(dict(hash=sha(patch.encode()), grade=result))
        elif key == 'immutable':
            # The frozen test exercises a missing index but omits the fresh-array
            # condition for that branch. Preserve this additional finding separately.
            test = 'const a=[[1,2]],b=m.move(a,4,3);return b!==a && b.length===1 && b[0]===a[0]'
            result = grade(task, src, checks[key] | dict(test=test), out/'edge')
            item['fragments'] = [dict(hash=sha(src.encode()), grade=result)]
        elif item['sealed'] == 'expected one file':
            blocks = re.findall(r'```(?:html|svelte|ts|typescript)[ \t]*\n(.*?)(?:```|\Z)', src, re.S)
            item['fragments'] = [dict(hash=sha(block.encode()), grade=grade(task,block,checks[key],out/str(i)))
                                 for i,block in enumerate(blocks) if block.strip()]
        else:
            continue
        data.append(item)
        print(key, [x.get('status', x.get('grade',{}).get('passed')) for x in item['fragments']],
              item.get('compiler_probe',{}).get('reason',''),flush=True)
    if not partial and (len(raw)!=32 or len(read('scored.jsonl'))!=32):
        raise ValueError('incomplete')
    (out/'observations.json').write_text(json.dumps(data,indent=2)+'\n')


if __name__=='__main__':
    run(Path(sys.argv[1]),'--partial' in sys.argv)
