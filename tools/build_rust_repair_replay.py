"""Build a local repair replay from V4 training sources only. Never publish to a split."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'pipeline'))
import v4_smoke_relay as wire
from v4_repair_integration import parent_bytes
from v4_rust_fixture import fence

TRAIN=ROOT/'data/sakae_mini_v4_ready/sft_train.jsonl'
# Each edit deliberately introduces one defect in an existing tested module.
# Only cases that actually trigger a matching Rust diagnostic may enter the replay.
CASES=[
    ('http_status',r'(\b\w+)\.status\(\), (StatusCode::\w+)',r'\1, \2','E0369|E0308'),
    ('permit_sync',r'\.try_acquire_owned\(\)',r'.try_acquire_owned().await','E0277'),
    ('request_ownership',r'(\b\w+)\.clone\(\)\.oneshot\(',r'\1.oneshot(','E0382'),
    ('counter_mutability',r'let mut (\w+) = ([^;]+\.entry\([^;]+\.or_insert\(0\));',r'let \1 = \2;','E0596'),
    ('response_body',r'\.body\(Body::empty\(\)\)',r'.body(Body::from(7_u32))','E0308|E0277|E0599'),
    ('api_timestamp',r'\bTimestamp::now\(\)',r'Timestamp::now().to_rfc3339()','E0599'),
    ('identifier_type',r'Uuid::now_v7\(\)(?!\.)',r'Uuid::now_v7().to_string()','E0308'),
    ('unexpected_option',r'\.try_acquire_owned\(\)',r'.try_acquire_owned().is_none()','E0599'),
    ('request_builder',r'Request::builder\(\)',r'Request::new()','E0061'),
    ('dashmap_reference',r'\b(\w+)\.value\(\)',r'\1.get_mut()','E0599'),
    ('missing_await',r'(\.oneshot\(\w+\))\.await',r'\1','E0308|E0599'),
    ('jwt_fallible_key',r'(EncodingKey::from_secret\([^;]+\))\?;',r'\1;','E0308'),
    ('path_extractor',r'Path\((\w+)\): Path<String>',r'\1: Path<String>','E0308|E0599|E0277'),
    ('missing_argument',r'\.oneshot\(\w+\)',r'.oneshot()','E0061'),
    ('reference_borrow',r'PasswordHash::new\((\w+)\)',r'PasswordHash::new(\1.to_owned())','E0308'),
    ('result_binding',r'let Ok\((\w+)\) = (\w+)(\.clone\(\))?\.oneshot\(',r'let Some(\1) = \2\3.oneshot(','E0308'),
]
# Additional controls for the exact error classes observed on the GPU. Run
# these last so the first sixteen families keep their source assignments.
EXTRA=[
    ('service_trait',r'use tower::ServiceExt;',r'use tower::Service;','E0599'),
    ('body_import',r'use axum::\{body::Body, http::Request\};',r'use axum::http::Request;','E0433'),
    ('request_import',r'use (?:axum::)?http::Request;',r'use axum::http;','E0433'),
    ('string_field',r'(\b\w+\.to_string\(\))',r'\1.0','E0609'),
    ('extra_deref',r'\b(\w+\.status\(\))',r'(*\1)','E0614'),
    ('private_api',r'\b(\w+(?:\.clone\(\))?)\.oneshot\(',r'\1.into_inner().oneshot(','E0624'),
]
CASES+=EXTRA


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def modules():
    data=[]
    for row in map(json.loads,parent_bytes(TRAIN.read_bytes()).splitlines()):
        content=row['messages'][-1]['content']
        if not isinstance(content,str):
            continue
        for code in re.findall(r'```rust\s+([\s\S]*?)```',content):
            if '#![forbid(unsafe_code)]' in code and '#[cfg(test)]' in code and len(code)<8000:
                data.append((row['id'],code))
    return sorted(data,key=lambda p:(len(p[1]),p[0]))


def build(image,destination):
    if destination.exists():
        raise FileExistsError(destination)
    codebank=modules()
    used=set()
    used_edits=set()
    rows=[]
    def grade(source):
        return wire.evaluate(image,wire.payload({'track':'rust_2024'},fence(source)))
    # Give narrowly applicable edits first pick of each source.
    ordered=sorted(CASES[:-len(EXTRA)],key=lambda case:sum(bool(re.search(case[1],code)) for _,code in codebank))+EXTRA
    for kind,pattern,replacement,errors in ordered:
        added=attempts=0
        for origin,correct in codebank:
            if origin in used or '/v4rl/' in correct or digest(correct) in used:
                continue
            bad=re.sub(pattern,replacement,correct,count=1)
            if bad==correct:
                continue
            edits=[(x,y) for x,y in zip(bad.splitlines(),correct.splitlines(),strict=True) if x!=y]
            if len(edits)!=1:
                continue
            search,replace=edits[0]
            line=next(i for i,(a,b) in enumerate(zip(bad.splitlines(),correct.splitlines())) if a!=b)
            if (kind,pattern,replacement,errors) in EXTRA:
                # The same import is common to many modules. Preserve enough
                # surrounding context to yield one unique exact edit.
                for radius in (2,4,8):
                    window=slice(max(0,line-radius),line+radius+1)
                    search,replace=('\n'.join(body.splitlines()[window]) for body in (bad,correct))
                    if bad.count(search)==1 and (search,replace) not in used_edits:
                        break
            if (search,replace) in used_edits or bad.count(search)!=1 or bad.replace(search,replace,1)!=correct:
                continue
            attempts+=1
            failure=grade(bad)
            if not failure['passed'] and failure['reason']=='cargo_test_failed':
                actual=[x for x in failure['diagnostics'] if re.search(r'error\[(?:'+errors+r')\]',x)]
                if actual:
                    repair=grade(bad.replace(search,replace,1))
                    if repair['passed'] and repair['reason']=='cargo_test_ok':
                        rows.append(dict(id='repair_'+digest(origin+kind)[:16],source=origin,kind=kind,
                                         track='rust_2024',file='src/lib.rs',defective=bad,
                                         diagnostic=actual[0],line=line+1,patch=dict(search=search,replace=replace),
                                         corrected_sha256=digest(correct),before=failure['reason'],after=repair['reason']))
                        used.update((origin,digest(correct)))
                        used_edits.add((search,replace))
                        added+=1
            if added==2 or attempts>=14:
                break
        print(kind,added,'confirmed',attempts,'attempted',flush=True)
    if any(sum(r["kind"]==name for r in rows)!=2 for name,*_ in CASES):
        raise RuntimeError('Insufficient validated repair coverage')
    with destination.open('x') as f:
        for row in rows:
            print(json.dumps(row,ensure_ascii=False),file=f)
    print(len(rows),'distinct sources and exact patches, replay only')


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('image')
    ap.add_argument('destination',type=Path)
    args=ap.parse_args()
    build(args.image,args.destination)

