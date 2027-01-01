"""Do not reuse these prompts for any held-out score."""
from decode import *
sys.path.insert(0,str(HERE.parent/'blind'))
import checks
from zipfile import ZipFile

base=Path(sys.argv[1])
folder=base/('direct' if '--direct' in sys.argv else 'limited' if '--limited' in sys.argv else 'calibration')
tasks,ref=checks.load()
jobs={t['id']:t for t in tasks if t['id'] in CALIBRATION}
with ZipFile(ROOT/'exports/v4-blind-local-evidence.zip') as z:
    old={g['id']:g['grade'] for g in map(json.loads,z.read('blind/scored.jsonl').splitlines())}
rows=[]
for r in map(json.loads,(folder/'answers.jsonl').read_bytes().splitlines()):
    key=r['id']
    require(digest(jobs[key])==r['task'] and sha(r['text'].encode())==r['response'],'binding')
    result=checks.grade(jobs[key],r['text'],ref[key],folder)
    rows.append(dict(id=key,prior=old[key]['passed'],submission=digest(r),grade=result))
    print(key,result['passed'],result['reason'][:75],flush=True)
require(len(rows)==len(set(r['id'] for r in rows))==8,'pilot')
(folder/'grades.json').write_text(json.dumps(rows,indent=2)+'\n')
