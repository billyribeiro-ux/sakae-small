"""Reproduce prior faults and test maintainer repairs. These results cannot feed the model score."""
import json
from pathlib import Path
import sys
import zipfile
from collections import Counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = HERE.parent / 'firstpass'
sys.path.insert(0, str(OLD))
from infer import digest, sha
from score import grade_new

REPORT = ROOT / 'reports/blind'
BATCH = {'rust_build': 'native', 'rust_repair': 'native', 'wasm32': 'native',
         'shipping': 'services', 'ts_repair': 'services'}
SUFFIX = {'native': 'rs', '3d': 'html', 'motion': 'html', 'layout': 'html',
          'svelte': 'svelte', 'services': 'json'}


def failures():
    prior = json.loads((ROOT / 'reports/firstpass/evidence.json').read_bytes())
    path = ROOT / 'exports' / prior['name']
    if sha(path.read_bytes()) != prior['sha256']:
        raise ValueError('prior archive changed')
    with zipfile.ZipFile(path) as archive:
        lock = json.loads(archive.read('sources/evals/firstpass/lock.json'))
        for name, checksum in lock['files'].items():
            if sha((OLD / name).read_bytes()) != checksum:
                raise ValueError('prior grader or benchmark changed ' + name)
        def rows(name):
            return list(map(json.loads, archive.read('runs/fresh' + name + '.jsonl').splitlines()))
        records, grades = rows(''), rows('-grades')
    tasks = {t['id']: t for t in map(json.loads, (OLD / 'briefs.jsonl').read_bytes().splitlines())}
    checks = json.loads((OLD / 'oracles.json').read_bytes())
    bad = {}
    if len(records) != 32 or {r['id'] for r in records} != set(tasks):
        raise ValueError('incomplete panel')
    for r, g in zip(records, grades, strict=True):
        key = r['id']
        t = tasks[key]
        if (g['id'] != key or g['submission'] != digest(r) or r['task'] != digest(t)
                or r['response'] != sha(r['text'].encode())):
            raise ValueError('unbound submission')
        if not g['grade']['passed']:
            batch = BATCH.get(t['track'], t['track'])
            ext = 'ts' if t['track'] == 'ts_repair' else SUFFIX[batch]
            bad[key] = (t, r, checks[key], batch, REPORT / 'fixes' / (key + '.' + ext))
    if len(bad) != 27:
        raise ValueError('prior miss count')
    return bad


def evaluate(folder, group, stage):
    if group not in SUFFIX or stage not in ('before', 'after'):
        raise ValueError('unknown replay group or stage')
    out = folder / 'repairs' / stage
    out.mkdir(parents=True, exist_ok=True)
    results = []
    for key, (task, attempt, check, batch, file) in failures().items():
        if batch != group:
            continue
        source = attempt['text'] if stage == 'before' else file.read_text()
        payload = '```rust\n' + source + '\n```' if group == 'native' and stage == 'after' else source
        grade = grade_new(task, payload, check, out)
        results.append(dict(id=key, track=task['track'], task=digest(task), response=attempt['response'],
                            source=sha(source.encode()), grade=grade))
        print(stage, key, grade['passed'], grade['reason'][:150], flush=True)
    (out / (group + '.json')).write_text(json.dumps(results, indent=2) + '\n')
    if any(r['grade']['passed'] != (stage == 'after') for r in results):
        sys.exit(2)


def summarize(folder):
    def index(stage):
        items = [r for k in SUFFIX for r in json.loads((folder/'repairs'/stage/(k+'.json')).read_bytes())]
        if len(items) != 27:
            raise ValueError('missing repairs')
        return {r['id']: r for r in items}
    before, after = index('before'), index('after')
    items = []
    for key, (task, attempt, _, _, file) in failures().items():
        a, b = before[key], after[key]
        if (a['source'] != attempt['response'] or b['source'] != sha(file.read_bytes())
                or any(row['task'] != digest(task) or row['response'] != attempt['response'] for row in (a,b))):
            raise ValueError(key)
        items.append(dict(id=key, track=task['track'], original=attempt['response'], fix=str(file.relative_to(ROOT)),
                          sha256=b['source'], reproduced=not a['grade']['passed'], reason=a['grade']['reason'],
                          repaired=b['grade']['passed']))
    doc = dict(scope='Maintainer corrections only. Excluded from SFT and model grades.',
               reproduced=sum(r['reproduced'] for r in items), repaired=sum(r['repaired'] for r in items),
               tracks=Counter(r['track'] for r in items), rows=items)
    (REPORT/'repairs.json').write_text(json.dumps(doc, indent=2) + '\n')
    print(doc['reproduced'], doc['repaired'], doc['tracks'])
    if doc['repaired'] != 27:
        sys.exit(2)


if __name__ == '__main__':
    if len(sys.argv) == 2:
        summarize(Path(sys.argv[1]))
    else:
        evaluate(Path(sys.argv[1]), *sys.argv[2:])
