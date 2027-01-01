"""Durable checks on evidence kept in the project. Offline, no weights required."""
import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from run import ROOT, DIR, state, sha
from coverage_scan import count
from replay import failures
from v4_firstpass_gate import REPORT, RECEIPT, verify, TRACKS
from collections import Counter


def read(path):
    return json.loads(path.read_bytes())


def test_new_panel_bound_and_disjoint():
    current = state()
    seal = read(DIR/'lock.json')
    assert {k:seal[k] for k in current} == current
    assert seal['overlap']['highest'] < .80
    assert seal['overlap']['prior_max'] < .80
    tasks = list(map(json.loads,(DIR/'briefs.jsonl').read_bytes().splitlines()))
    assert Counter(t['track'] for t in tasks) == TRACKS
    assert len({t['id'] for t in tasks}) == len({t['prompt'] for t in tasks}) == 32
    assert not {t['id'] for t in tasks} & failures().keys()


def test_every_correction_matches_exactly_one_original_failure():
    fixes = ROOT/'reports/blind/fixes'
    old = failures()
    data = read(fixes.parent/'repairs.json')
    assert set(fixes.iterdir()) == {v[-1] for v in old.values()}
    assert {r['id'] for r in data['rows']} == set(old)
    assert len(data['rows']) == data['reproduced'] == data['repaired'] == 27
    for row in data['rows']:
        _,attempt,_,_,file = old[row['id']]
        assert row['reproduced'] and row['repaired']
        assert row['original'] == attempt['response']
        assert sha(file.read_bytes()) == row['sha256'] != row['original']


def test_no_credit_for_repairs():
    doc = read(REPORT)
    scores = read(ROOT/'reports/blind/scores.json')
    assert doc['panel'] == sha((DIR/'lock.json').read_bytes())
    assert doc['results'] == scores['results'] and doc['responses'] == scores['responses']
    assert scores['passed'] == sum(row['passed'] for row in doc['decisions'])
    assert scores['passed'] + len(scores['failures']) == scores['total'] == 32
    pin = read(ROOT/'reports/v4_gpu_cache.json')[0]
    with pytest.raises(ValueError,match='All are required'):
        verify(doc,sha(RECEIPT.read_bytes()),pin)


def test_format_counts_are_row_counts():
    data = read(ROOT/'reports/blind/coverage.json')
    blob = (RECEIPT.parent/'sft_train.jsonl').read_bytes()
    rows = list(map(json.loads,blob.splitlines()))
    assert data['source'] == sha(blob)
    assert count(rows) == data['sft']
    assert count(rows[-16:]) == data['added']

