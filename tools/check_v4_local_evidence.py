"""Check the local Rust evidence after the temporary model cache is removed.

Only reads two data files per trial from the archive. Never runs archived code.
Use audit_v4_local.py with the original worker and model for compiler and prompt replay.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile
import zipfile

from audit_v4_local import ROOT, fingerprint, recount, require


def check(path):
    record = json.loads(path.read_bytes())
    data = ROOT / 'data/sakae_mini_v4_ready'
    require(record['data'] == fingerprint(data / 'sft_train.jsonl'), 'training corpus')
    require(record['release_receipt'] == fingerprint(data / 'V4_APEX_CORPUS_RECEIPT.json'), 'receipt')
    require(record['full_training_allowed'] is False, 'inference cannot approve training')
    archive = ROOT / 'exports/v4-local-rust-evidence.zip'
    require(record['archive_sha256'] == fingerprint(archive), 'archive digest')
    guidance = fingerprint(ROOT / 'pipeline/v4_rust_guidance.py')
    image = json.loads((ROOT / 'reports/v4_rust_coverage.json').read_bytes())['image']
    pins = dict(line.split('==') for line in (ROOT / 'toolchains/v4/macos-py313.lock').read_text().splitlines())
    versions = {k: pins[k] for k in ('mlx', 'mlx-lm', 'transformers')}
    model = json.loads((ROOT / 'reports/v4_gpu_cache.json').read_bytes())[0]
    require(record['model'] == model['repo'] and record['snapshot'] == model['snapshot'], 'base revision')
    selected = []
    credit = {}
    with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        require(z.testzip() is None and len(set(z.namelist())) == len(z.namelist()), 'archive entries')
        full_files = {p.split('/')[0] for p in z.namelist() if p.endswith('/guidance.txt')}
        require(full_files == set(record['trials']), 'omitted trial')
        for name, saved in record['trials'].items():
            require(re.fullmatch('[a-z]+[0-9]+', name), 'trial name')
            for key in ('report.json', 'generations.jsonl'):
                (folder / key).write_bytes(z.read(name + '/' + key))
            meta = json.loads((folder / 'report.json').read_bytes())
            actual = recount(folder)
            guide = hashlib.sha256(z.read(name + '/guidance.txt')).hexdigest()
            require(guide == actual['guidance'], 'guidance bytes')
            require(meta['model'] == record['model'] and meta['snapshot'] == record['snapshot'], 'trial model')
            require(meta['training'] is False and meta['cuda_tested'] is False, 'scope')
            if name + '/compiler_recheck.json' in z.namelist():
                replay = json.loads(z.read(name + '/compiler_recheck.json'))
                actual['cargo_rechecks'] = actual['submissions']
                if 'prompt_rechecks' in replay:
                    actual['prompt_rechecks'] = actual['submissions']
                require(replay == actual, 'replay disagreement')
            require(saved == dict(actual, runtime=meta['versions']), 'summary disagreement')
            if guide == guidance and meta['versions'] == versions:
                require(actual['worker'] == image, 'compiler image')
                require(actual.get('prompt_rechecks') == actual['submissions'], 'unverified prompts')
                sources = {'pipeline/v4_' + k + '.py' for k in (
                    'local_smoke', 'host_smoke', 'rust_repair', 'rust_fixture', 'rust_guidance'
                )} | {'rlvr_grpo_v3.py'}
                require(meta['sources'] == {p: fingerprint(ROOT / p) for p in sources}, 'source drift')
                rows = list(map(json.loads, (folder / 'generations.jsonl').read_bytes().splitlines()))
                credit[name] = {}
                for kind in ('build', 'bug_fix'):
                    last = {}
                    for row in sorted(rows, key=lambda item: item['attempt']):
                        if row['kind'] == kind:
                            last[row['index']] = row['grade']
                    credit[name][kind] = sum(grade['passed'] and grade['reward'] == 1.0 for grade in last.values())
                selected.append(name)
    require(sorted(selected) == sorted(record['selected']), 'selected runs')
    trials = [record['trials'][name] for name in selected]
    seeds = {t['seed'] for t in trials}
    require({20261231, int(record['data'][:8], 16)} <= seeds and len(trials) == len(seeds), 'missing or reused seed')
    return {
        'trials_recounted': len(record['trials']),
        'selected': sorted(selected),
        'compiler_rechecks': sum(t['cargo_rechecks'] for t in trials),
        'prompt_rechecks': sum(t['prompt_rechecks'] for t in trials),
        'full_credit': credit,
        'all_full_credit': all(k == 8 for scores in credit.values() for k in scores.values()),
        'guided_behavior_passed': all(t['passed'] for t in trials),
        'full_training_allowed': False,
    }


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('record', type=Path, nargs='?', default=ROOT / 'reports/rust_local_trials.json')
    result = check(cli.parse_args().record)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['guided_behavior_passed'] and result['all_full_credit'] else 1)
