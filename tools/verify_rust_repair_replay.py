"""Validate minimal Rust repairs and capture rustc labels in disposable offline workers."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from build_rust_repair_replay import parent_bytes, CASES, digest, modules, TRAIN, wire

# Sources enter on stdin. Only structured diagnostic codes, positions and labels
# leave a worker. Never execute a submission in the client process.
COMPILE = '''
from v4_smoke_worker import require_isolation
require_isolation()
import sys, shutil, json, re
from pathlib import Path
import sakae_bench_200_grader as b
canon = Path("/tmp/canon")
shutil.copytree(Path("/opt/rust_2024_canon"),canon)
src = Path("/tmp/case")
(src/"src").mkdir(parents=True)
for name in ("Cargo.toml","Cargo.lock"):
    shutil.copyfile(canon/name,src/name)
b.rust_source(src,json.load(sys.stdin))
env=b._rust_env()
env["CARGO_TARGET_DIR"]=str(canon/"target")
res=b.run_cargo(["cargo","test","--lib","--locked","--offline","--message-format=json"],
                env=env,cwd=src,text=True,capture_output=True,timeout=85)
issues=[]
for line in res.stdout.splitlines():
    if not line.startswith("{"):continue
    try:msg=json.loads(line)
    except ValueError:continue
    if msg.get("reason")!="compiler-message":continue
    err=msg["message"]
    if err["level"]!="error" or not err["code"]:continue
    for span in err["spans"]:
        if not span["is_primary"]:continue
        label=span["label"] or err["message"]
        # A failing assertion can originate in core::assert_eq!. Map expansions
        # back to the actual submitted call instead of reporting a toolchain path.
        for depth in range(12):
            if span["file_name"].startswith("src/answer_") or not span.get("expansion"):break
            span=span["expansion"]["span"]
        if not span["file_name"].startswith("src/answer_"):continue
        issues.append(dict(code=err["code"]["code"],line=span["line_start"],
                           column=span["column_start"],label=label[:250]))
m=re.search(r"test result: ok[.] ([0-9]+) passed",res.stdout)
print(json.dumps(dict(status=res.returncode,issues=issues[:12],passed=int(m[1]) if m else 0)))
'''


def examine(image,source):
    if not re.fullmatch(r'sha256:[0-9a-f]{64}',image):
        raise ValueError('Use the tested local image digest')
    with tempfile.TemporaryDirectory() as tmp:
        cid=Path(tmp)/'cid'
        try:
            p=subprocess.run([*wire.ARGS,'--pull=never','--cidfile',str(cid),image,'python3','-B','-c',COMPILE],
                             input=json.dumps(source),timeout=106,text=True,capture_output=True,check=True)
        except BaseException:
            if cid.exists() and re.fullmatch('[0-9a-f]{64}',cid.read_text().strip()):
                subprocess.run(['docker','rm','-f',cid.read_text().strip()],timeout=12,capture_output=True)
            raise
    return json.loads(p.stdout)


def verify(image,source,report):
    available={(key,digest(code)) for key,code in modules()}
    rows=list(map(json.loads,source.read_text().splitlines()))
    if (len(rows)!=2*len(CASES)
            or any(sum(r['kind']==name for r in rows)!=2 for name,*_ in CASES)
            or any(len({r[k] for r in rows})!=len(rows) for k in ['id','source','corrected_sha256'])
            or len({(r['patch']['search'],r['patch']['replace']) for r in rows})!=len(rows)):
        raise ValueError('Incomplete coverage or repeated sources, IDs, patches or corrected files')
    outcomes={}
    for row in rows:
        bad=row['defective']
        part=row['patch']['search']
        if bad.count(part)!=1:
            raise ValueError(row['id'])
        good=bad.replace(part,row['patch']['replace'],1)
        changed=[i for i,(a,b) in enumerate(zip(bad.splitlines(),good.splitlines(),strict=True),1) if a!=b]
        if changed!=[row['line']]:
            raise ValueError('Expected one exact changed line')
        if digest(good)!=row['corrected_sha256'] or (row['source'],digest(good)) not in available:
            raise ValueError('Repair must recover the exact training source')
        refused=examine(image,bad)
        accepted=examine(image,good)
        matching=[e for e in refused['issues'] if '['+e['code']+']' in row['diagnostic']]
        if (not matching or not refused['status'] or refused['passed']
                or accepted['status'] or accepted['issues'] or not accepted['passed']):
            raise ValueError((row['id'],refused,accepted))
        outcomes[row['id']]=dict(diagnostics=matching,passed_after=accepted['passed'])
        print(row['kind'],row['id'],matching[0]['code'],accepted['passed'],flush=True)
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    with report.open('x') as f:
        json.dump(dict(image=image,corpus_sha256=hashlib.sha256(parent_bytes(TRAIN.read_bytes())).hexdigest(),replay_sha256=sha(source),results=outcomes),
                  f,indent=2,sort_keys=True)
        f.write('\n')


if __name__=='__main__':
    if len(sys.argv)!=4:
        raise SystemExit('Usage: verify_rust_repair_replay.py IMAGE_DIGEST REPLAY NEW_REPORT')
    verify(sys.argv[1],Path(sys.argv[2]),Path(sys.argv[3]))
