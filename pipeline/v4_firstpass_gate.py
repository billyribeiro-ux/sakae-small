"""Training requires a complete, sealed first-pass decision for these exact inputs."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT/'reports/v4_firstpass_gate.json'
RECEIPT = ROOT/'data/sakae_mini_v4_ready/V4_APEX_CORPUS_RECEIPT.json'
TRACKS = {'rust_build':4, 'rust_repair':4, 'wasm32':2, 'ts_repair':2,
          'shipping':6, 'agent':2, '3d':3, 'motion':3, 'layout':3, 'svelte':3}


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def verify(doc, receipt, base):
    if (doc['receipt'] != receipt or doc['model'] != base['repo'] or doc['revision'] != base['snapshot']
            or doc['attempts'] != 1 or doc['controls'] != 64 or doc['guided'] is not False):
        raise ValueError('wrong release or evaluation protocol')
    rows = doc['decisions']
    if Counter(r['track'] for r in rows) != TRACKS:
        raise ValueError('incomplete skill coverage')
    for field in ('prompt', 'submission'):
        values = {r[field] for r in rows}
        if len(values) != len(rows) or any(not re.fullmatch('[a-f0-9]{64}', v) for v in values):
            raise ValueError('duplicate or missing ' + field)
    if any(type(r['passed']) is not bool for r in rows):
        raise ValueError('invalid decision')
    n = sum(r['passed'] for r in rows)
    if n != len(rows):
        raise ValueError(f'only {n}/{len(rows)} blind tasks passed on the first attempt. All are required.')


def main():
    lock = json.loads((ROOT/'toolchains/v4/release.json').read_bytes())
    if lock.get(str(REPORT.relative_to(ROOT))) != digest(REPORT):
        raise ValueError('first-pass record is outside the release lock')
    base = json.loads((ROOT/'reports/v4_gpu_cache.json').read_bytes())[0]
    verify(json.loads(REPORT.read_bytes()), digest(RECEIPT), base)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError) as error:
        raise SystemExit(f'Training blocked. {error}')
