"""Locations for the successor. The parent launcher and its manifest remain reproducible."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
PREV=HERE.parent/'round5'
sys.path.insert(0,str(PREV))
from shared import ROOT,RECEIPT,read,rows,put,digest,sha,require,filehash,save
from shared import DATA as PARENT,REPORT as OLD
import json
REPORT=ROOT/'reports/round6'
DATA=ROOT/'data/sakae_mini_v4_round6'
ADD=ROOT/'data/sakae_mini_v4_round5_studies'
BANK='rlvr_v4_prompts.jsonl'
sys.path.insert(0,str(HERE))


def panel(name):
    if name=='retry':
        labels=read(OLD/'fresh.json')['decisions']
        failed=[t for t in rows(PREV/'briefs.jsonl') if not labels[t['id']]['passed']]
        require(len(failed)==23,'wrong replay')
        return failed
    require(name=='fresh','unknown panel')
    return rows(HERE/'briefs.jsonl')
