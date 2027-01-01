"""Check the new training boundary independently of the builder."""
from pathlib import Path
import json
import shutil
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
import v4_practice as practice
import v4_ready as ready


def test_added_once_in_order_and_in_core():
    rows,proof=practice.verified()
    data=ready.OUT
    live=(data/'sft_train.jsonl').read_bytes()
    prefix=b''.join(live.splitlines(keepends=True)[:-16])
    assert len(prefix.splitlines())==5199
    assert practice.append(prefix)==live
    assert ready.load(data/ready.RECEIPT)['practice']==proof
    keep=ready.load(data/'core.json')['keep']
    assert [r['id'] for r in rows]==keep[-16:]
    assert len(keep)==len(set(keep))==5215
    for name in ('sft_valid','rlvr_v4_prompts','dpo_v4_train'):
        assert set(proof['accepted']).isdisjoint(r['id'] for r in ready.read(data/(name+'.jsonl')))
    with pytest.raises(ValueError,match='parent'):
        practice.append(live)


@pytest.mark.parametrize('name',['verification.json','visual-verification.json','shipping-verification.json',
                                 'practice.jsonl','visual.jsonl','shipping.jsonl'])
def test_evidence_tamper(name,tmp_path):
    base=tmp_path/'case'
    shutil.copytree(practice.STAGED,base)
    item=base/name
    item.write_bytes(item.read_bytes()+b' ')
    with pytest.raises(ValueError):
        practice.verified(base)



def test_only_unguided_perfect_first_pass_can_train():
    import v4_firstpass_gate as gate
    base = dict(repo='fixture',snapshot='version')
    tasks = [track for track, size in gate.TRACKS.items() for _ in range(size)]
    rows = [dict(track=track, passed=True, prompt=f'{i:064x}', submission=f'{i+100:064x}')
            for i,track in enumerate(tasks)]
    record = dict(receipt='fixture',model=base['repo'],revision='version',attempts=1,controls=64,
                  guided=False, decisions=rows)
    gate.verify(record,'fixture',base)
    for change in [dict(guided=True),dict(attempts=2),dict(receipt='old'),dict(controls=63),
                   dict(revision='other'),dict(decisions=rows[:-1]),
                   *[dict(decisions=[rows[0]|bad,*rows[1:]]) for bad in (
                       dict(passed=False),dict(passed=1),dict(track='agent'),
                       dict(prompt=rows[1]['prompt']),dict(submission=rows[1]['submission']))]]:
        with pytest.raises(ValueError):
            gate.verify(record|change,'fixture',base)
    script = (gate.ROOT/'runpod_v4_apex_pipeline.sh').read_text()
    assert script.index('python3 pipeline/v4_preflight.py') < script.index(
        'if [[ "$1" == "--train" ]]; then\n  python3 pipeline/v4_firstpass_gate.py') < script.index('nvidia-smi')
