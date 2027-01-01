"""Reproduce the sixteen reviewed additions from the prior evidence ZIP.
The staging receipts describe their historical state. Admission is recorded in
the new training receipt, and never by changing the archived staging files.
"""
import hashlib
import json
from pathlib import Path

STAGED=Path(__file__).resolve().parents[1]/'data/sakae_mini_v4_firstpass_candidate'
PARENT='debd98a7662c2869ca729eac5de6340d38fd8ec7b09f0827cb01c1478102699b'
SOURCE='8e325cba527aaa9511197d34ac96211a50a9ee33c7afee14447b6c329a48e158'
BATCHES=(16,16,12,12,16)
PINS=(
    ('practice','verification',8,'54f45291786e8cb0716a4fc51e3e5e8fea37bdd1fa337372b93f2eed65c8715f'),
    ('visual','visual-verification',2,'e7487723c86e5bb6c91548007f9598981db1568738d4643713ec07467f59ea55'),
    ('shipping','shipping-verification',6,'1aca1aeb1551b43d71e766928b1f7b47eecf0d8b85e8b3b5fd9553250dab31d1'),
)


def check(ok,field):
    if not ok:
        raise ValueError('First-pass practice evidence mismatch: '+field)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def verified(folder=STAGED):
    result=[]
    hashes={}
    for stem,report,n,pin in PINS:
        src=folder/(stem+'.jsonl')
        proof=folder/(report+'.json')
        check(not src.is_symlink() and not proof.is_symlink() and not folder.is_symlink(),stem)
        stamp=proof.read_bytes()
        check(digest(stamp)==pin,proof.name)
        doc=json.loads(stamp)
        data=src.read_bytes()
        check(digest(data)==doc['sha256'],src.name)
        rows=list(map(json.loads,data.splitlines()))
        check(len(rows)==len(doc['checks'])==n,stem)
        for row in rows:
            key=row['id']
            check(key.startswith('practice_') and row['mode']=='instruct' and not row.get('images')
                  and row['messages'][-1]['role']=='assistant',key)
            label=key if stem=='shipping' else row['topic'] if stem=='practice' else (
                'Volute' if key=='practice_volute' else 'NightRun')
            info=doc['checks'][label]
            check(info['supervised_tokens']>0,key)
            if stem=='practice':
                check(info['good']['status']=='tests_passed' and not info['good']['diagnostics']
                      and info['good']['tests']>=1 and info['bad']['status'] in ('compile_failed','failed'),key)
            elif stem=='visual':
                check(info['compiled'] and info['bundled'] and not info['warnings'] and
                      len(info['tests'])==(4 if label=='Volute' else 9)
                      and all(not t['errors'] and t['change']>.008 for t in info['tests']),key)
            else:
                check(info['correct']['execution']==info['correct']['typecheck']==info['broken']['typecheck']==0
                      and info['broken']['execution']!=0,key)
            hashes[proof.name]=pin
            hashes[src.name]=doc['sha256']
        result.extend(rows)
    check(len(set(r['id'] for r in result))==len(result)==16,'ids')
    return result,dict(origin=SOURCE,parent_train_sha256=PARENT,sha256=hashes,integrated=True,
                       accepted=[r['id'] for r in result])


def append(train):
    items,_=verified()
    check(digest(train)==PARENT and train.endswith(b'\n'),'parent')
    # Keep the exact audited bytes. A parsed reserialization changes the lock.
    data=b''.join((STAGED/(stem+'.jsonl')).read_bytes() for stem,*_ in PINS)
    check(list(map(json.loads,data.splitlines()))==items,'staging changed')
    return train+data
