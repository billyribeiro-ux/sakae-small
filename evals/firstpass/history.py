"""Validate the retired panel against the historical receipt and prove its lineage."""
import json
from contextlib import contextmanager
from pathlib import Path
import seal
from infer import ROOT, HERE, sha

PARENT = ROOT / 'reports/firstpass/parent'
RECEIPT = 'V4_APEX_CORPUS_RECEIPT.json'


@contextmanager
def prior():
    data = seal.DATA
    active = (data/RECEIPT).read_bytes()
    locked = json.loads((ROOT/'toolchains/v4/release.json').read_bytes())
    old = (PARENT/RECEIPT).read_bytes()
    then, now = json.loads(old), json.loads(active)
    raw = (data/'sft_train.jsonl').read_bytes()
    rows = raw.splitlines(keepends=True)
    if not (sha(old) == json.loads((HERE/'lock.json').read_bytes())['release']
            and sha(active) == locked[str((data/RECEIPT).relative_to(ROOT))]
            and sha(raw) == now['train_sha256']
            and len(rows) == now['final_train_rows'] == then['final_train_rows'] + 16
            and sha(b''.join(rows[:-16])) == then['train_sha256'] == now['practice']['parent_train_sha256']
            and [json.loads(row)['id'] for row in rows[-16:]] == now['practice']['accepted']
            and all(sha((data/name).read_bytes()) == now[k] == then[k] for name,k in (
                ('dpo_v4_train.jsonl','dpo_sha256'), ('sft_valid.jsonl','valid_sha256'),
                ('rlvr_v4_prompts.jsonl','rlvr_sha256')))):
        raise ValueError('Prior release lineage mismatch')
    try:
        seal.DATA = PARENT
        yield seal.validate()
    finally:
        seal.DATA = data


if __name__ == '__main__':
    import archive
    with prior() as lock:
        evidence = json.loads((PARENT.parent/'evidence.json').read_bytes())
        record = archive.check(archive.OUT)
        if not all(evidence[k] == v for k,v in record.items()):
            raise ValueError('Changed prior archive')
        print('Verified prior panel', lock['release'], record['sha256'])
