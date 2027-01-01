"""Shared helpers. The decoder reads public requests only."""
from pathlib import Path
import hashlib
import json
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PREV=HERE.parent/'round4'
REPORT=ROOT/'reports/round5'
PARENT=ROOT/'data/sakae_mini_v4_ready'
DATA=ROOT/'data/sakae_mini_v4_round5'
ADD=ROOT/'data/sakae_mini_v4_round4_candidate'
RECEIPT='V4_APEX_CORPUS_RECEIPT.json'
sys.path[:0]=[str(PREV),str(ROOT/'pipeline'),str(ROOT)]
from experiment import read,rows,put,digest,sha,require


def filehash(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def save(p,d):
    p.write_text(json.dumps(d,ensure_ascii=False,indent=2,sort_keys=True)+'\n')


def panel(name):
    if name=='retry':
        prior=rows(PREV/'briefs.jsonl')
        labels=read(ROOT/'reports/round4/scores.json')['decisions']
        subset=[r for r in prior if not labels[r['id']]['passed']]
        require(len(subset)==26,'prior failures')
        return subset
    require(name=='fresh','unknown panel')
    return rows(HERE/'briefs.jsonl')

