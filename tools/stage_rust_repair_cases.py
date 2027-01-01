"""Prepare reviewed Rust patch candidates without touching an active split."""
import hashlib
import json
from pathlib import Path
import re
import sys

from build_rust_repair_replay import parent_bytes, ROOT, TRAIN, CASES, digest, modules, fence

BRIEFS={
    'http_status':'Keep the HTTP assertion meaningful. The test must continue checking the same status.',
    'permit_sync':'Keep the admission check nonblocking. A saturated service must still reject immediately.',
    'request_ownership':'Preserve the second request and the original router state.',
    'counter_mutability':'Restore the counter update while preserving the lifetime of the map guard.',
    'response_body':'Keep the empty-body case. Keep all existing HTTP checks.',
    'api_timestamp':'Use the available jiff API. Preserve the timestamp type expected by the caller.',
    'identifier_type':'Keep the identifier type consistent with the declared interface.',
    'unexpected_option':'Preserve the fallible semaphore operation and its existing error path.',
    'request_builder':'Preserve the test verb, URL and body while repairing request construction.',
    'dashmap_reference':'Correct the map reference access without extending the guard lifetime.',
    'missing_await':'Wait for the existing request to complete before interpreting its outcome.',
    'jwt_fallible_key':'Preserve the fallible constructor and propagate its original error.',
    'path_extractor':'Keep the route and typed path extraction. Use the value expected by the handler.',
    'missing_argument':'Pass the existing request into the service. Do not reconstruct it.',
    'reference_borrow':'Match the library signature without allocating another owned copy.',
    'result_binding':'Match the actual service return type without losing the failure case.',
    'service_trait':'Keep the router call unchanged and bring its extension method into scope.',
    'body_import':'Restore the body type in the relevant module. Preserve the request construction.',
    'request_import':'Keep the HTTP test intact. Resolve the missing request type.',
    'string_field':'Keep the entire formatted string. Do not replace it with a constant.',
    'extra_deref':'Restore the typed response status. Keep all comparisons unchanged.',
    'private_api':'Use the public router interface and preserve the original request.',
}


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def stage(replay, proof, processor_dir, out):
    from transformers import AutoProcessor
    import torch
    sys.path.insert(0,str(ROOT))
    from sft import encode_row,filter_contaminated_rust_rows
    torch.set_num_threads(2)
    processor=AutoProcessor.from_pretrained(processor_dir,local_files_only=True)
    tok=processor.tokenizer
    prefix=tok.encode('<|im_start|>assistant\n',add_special_tokens=False)
    rows=list(map(json.loads,replay.read_text().splitlines()))
    ledger=json.loads(proof.read_bytes())
    if ledger['corpus_sha256']!=hashlib.sha256(parent_bytes(TRAIN.read_bytes())).hexdigest() or ledger['replay_sha256']!=sha(replay):
        raise ValueError('Evidence belongs to a different replay or training split')
    originals={(name,digest(code)) for name,code in modules()}
    if set(BRIEFS)!={case[0] for case in CASES} or set(ledger['results'])!={r['id'] for r in rows}:
        raise ValueError('Unmatched task family or proof')
    if len(rows)!=2*len(BRIEFS) or any(sum(r['kind']==k for r in rows)!=2 for k in BRIEFS):
        raise ValueError('Missing paired cases')
    evidence=json.loads((ROOT/'reports/rust_repair_2026-12-31.json').read_bytes())
    observed={code for run in evidence['guided']['attempts'] for ds in run['diagnostics']
              for error in ds for code in re.findall(r'E[0-9]{4}',error)}
    captured=set()
    candidates=[]
    labels=[]
    lengths=[]
    for row in rows:
        item=ledger['results'][row['id']]
        code=row['defective']
        search=row['patch']['search']
        restored=code.replace(search,row['patch']['replace'],1)
        if (not item['passed_after'] or row['before']!='cargo_test_failed' or row['after']!='cargo_test_ok'
                or code.count(search)!=1 or digest(restored)!=row['corrected_sha256']
                or (row['source'],digest(restored)) not in originals or '/v4rl/' in code):
            raise ValueError(row['id'])
        err=item['diagnostics'][0]
        if (err['code'] not in row['diagnostic'] or f"L{err['line']}:{err['column']}" not in row['diagnostic']
                or not 1<=err['line']<=len(code.splitlines())):
            raise ValueError('Mismatched compiler location '+row['id'])
        captured.add(err['code'])
        prompt=BRIEFS[row['kind']]+'\nRust 2024. Fix src/lib.rs using the smallest edit that resolves this failure. '\
            'Return one JSON object with exact search and replace strings. The search must match once. '\
            'Preserve unrelated behavior. Do not remove or weaken tests.\n' +row['diagnostic']+'\n'+fence(code)
        answer=json.dumps(row['patch'],ensure_ascii=False)
        if answer in prompt:
            raise ValueError('Patch in question')
        candidate=dict(id=row['id'],pillar='rust_2024',mode='instruct',topic=row['kind'],
                       messages=[dict(role='user',content=prompt),dict(role='assistant',content=answer)])
        batch=encode_row(candidate,processor,prefix,tok.eos_token_id,24576,None)
        if batch is None or not (batch['labels']!=-100).any():
            raise ValueError('Unusable labels '+row['id'])
        labels.append(int((batch['labels']!=-100).sum()))
        lengths.append(int(batch['input_ids'].shape[-1]))
        candidates.append(candidate)
    if not observed<=captured:
        raise ValueError('Missing recorded compiler classes '+str(observed-captured))
    for ix in [0,1]:
        if len({row['messages'][ix]['content'] for row in candidates})!=len(candidates):
            raise ValueError('Repeated prompt or target')
    clean,rejected=filter_contaminated_rust_rows(candidates)
    if rejected or len(clean)!=len(rows):
        raise ValueError('Rust filter rejected candidate')
    out.mkdir(exist_ok=False)
    examples=out/'candidate_patches.jsonl'
    examples.write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in candidates))
    import shutil
    for path,name in [(proof,'cargo.json'),(replay,'cases.jsonl')]:
        shutil.copyfile(path,out/name)
    receipt=dict(active=False,held_out=False,source='V4 SFT train only',examples=len(candidates),families=len(BRIEFS),
                 source_sha256=hashlib.sha256(parent_bytes(TRAIN.read_bytes())).hexdigest(),processor_sha256=sha(processor_dir/'tokenizer.json'),
                 min_labels=min(labels),max_tokens=max(lengths),recorded_codes=sorted(observed),
                 exercised_codes=sorted(captured),sha256={p.name:sha(p) for p in sorted(out.iterdir())})
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(receipt)


if __name__=='__main__':
    if len(sys.argv)!=5:
        raise SystemExit('Usage: stage_rust_repair_cases.py CASES PROOF LOCAL_PROCESSOR NEW_DIRECTORY')
    stage(*(Path(x) for x in sys.argv[1:]))

