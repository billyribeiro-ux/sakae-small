"""Audit actual bytes, not dataset IDs. Report raw and deliberately lossy similarity measures."""
from collections import Counter
import json,re,math,tarfile
from v4_quality import answer_blocks, ROOT, normalized, fingerprint, prompt, verify_inputs
from v4_diversity import F
from v4_studio import ui_sft

DATA=ROOT/'data/sakae_mini_v4_apex'
BANK=DATA.parent/'rlvr_v3_prompts.jsonl'
BEFORE=ROOT/'exports/v4_before_diversity.tar.gz'
def key(s):
    return ' '.join(normalized(s).lower().split())
def question(r):
    if 'prompt_messages' in r:return prompt(dict(messages=r['prompt_messages']))
    if r.get('messages'):return prompt(r)
    return r['prompt']
def visible(row):
    text=row['chosen'].split('</think>')[-1].strip()
    if row['category']=='ship_auditor_contrastive':
        return json.dumps(json.loads(text),sort_keys=True,separators=(',',':'))
    return text
def structure(row):
    text=visible(row)
    if row['category']=='ship_auditor_contrastive':
        obj=json.loads(text)
        text='\n'.join(p['replace'] for p in obj['patches'])+'\n'+(obj['regression_test_patch'] or '')
    text=re.sub(r'<parameter=file_path>.*?</parameter>','',text,flags=re.S)
    text=re.sub(r'//[^\n]*|/\*.*?\*/','',text,flags=re.S)
    text=re.sub(r"""'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*" """.strip(),'S',text)
    # Crude token-shape proxy. Intentionally conflates many meaningful changes.
    return re.sub(r'\s+','',re.sub(r'\w+','w',text))
def supervised(r):
    return normalized(json.dumps([(m.get('content'),m.get('tool_calls')) for m in r['messages'] if m['role']=='assistant'],sort_keys=True))
def stats(rows):
    norm=Counter(normalized(r['chosen']) for r in rows)
    return dict(pairs=len(rows),chosen_forms=len(norm),visible_forms=len({normalized(visible(r)) for r in rows}),
                token_shapes=len({structure(r) for r in rows}),top_frequency=max(norm.values()),
                pair_forms=len({(normalized(visible(r)),normalized(r['rejected'])) for r in rows}),
                effective_forms=round(math.exp(-sum((n/len(rows))*math.log(n/len(rows)) for n in norm.values())),1))
def metrics(train,valid,pairs,bank):
    t,v,d,b=[set(key(question(r)) for r in rows) for rows in (train,valid,pairs,bank)]
    dpo_sets={r['category'] for r in pairs}
    canonical=[r for r in pairs if r['category']=='ship_auditor_contrastive' and json.loads(r['chosen'])['verdict']=='PASS']
    nonpass=[r for r in pairs if r not in canonical]
    rows=[row for row in train if row.get('images')]
    audit_clean=sum('"verdict":"PASS"' in supervised(r).replace(' ','').replace(chr(92),'') for r in train)
    return dict(sft_rows=len(train),sft_answer_forms=len({supervised(r) for r in train}),
                clean_audit_responses=audit_clean,sft_prompt_forms=len(t),
                valid_rows=len(valid),valid_prompt_forms=len(v),
                dpo=stats(pairs),clean_preferences=len(canonical),
                dpo_noncanonical=stats(nonpass),dpo_categories={c:stats([r for r in pairs if r['category']==c]) for c in sorted(dpo_sets)},
                dpo_prompt_forms=len(d),rlvr_prompt_forms=len(b),rlvr_count=len(bank),
                rlvr_by_track={track:len({key(question(r)) for r in bank if r['track']==track}) for track in sorted({r['track'] for r in bank})},
                train_image_files=len({img for row in rows for img in row['images']}),
                sft_to_valid=len(t&v),dpo_to_valid=len(d&v),rlvr_to_valid=len(b&v))
def read(path):
    with path.open() as f:return list(map(json.loads,f))
def prior():
    with tarfile.open(BEFORE) as archive:
        parts=[]
        for f in [DATA/'sft_train.jsonl',DATA/'sft_valid.jsonl',DATA/'dpo_v4_train.jsonl',BANK]:
            parts.append(list(map(json.loads,archive.extractfile(str(f.relative_to(ROOT))))))
    return metrics(*parts)
def check():
    receipt=verify_inputs(DATA,BANK)
    digest=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json')
    train,valid,dpo,rl=[read(p) for p in [DATA/'sft_train.jsonl',DATA/'sft_valid.jsonl',DATA/'dpo_v4_train.jsonl',BANK]]
    actual=metrics(train,valid,dpo,rl)
    for group in (train,valid,dpo,rl):
        if len({r['id'] for r in group})!=len(group):
            raise ValueError('Duplicate ids')
    for field in ('sft_to_valid','dpo_to_valid','rlvr_to_valid'):
        if actual[field]:raise ValueError(field)
    if actual['rlvr_prompt_forms']!=192 or set(actual['rlvr_by_track'].values())!={32}:
        raise ValueError('RLVR prompt diversity')
    if (actual['dpo']['chosen_forms']<1770 or actual['dpo']['visible_forms']<1770
        or actual['dpo']['pairs']!=1829 or actual['clean_preferences']!=60
        or actual['dpo_noncanonical']['top_frequency']!=1 or actual['sft_prompt_forms']<4650):
        raise ValueError('Diversity regression '+str(actual))
    trainmap={r['id']:r for r in train}
    for row in ui_sft():
        if row!=trainmap[row['id']]:raise ValueError(row['id'])
    replay=[r for r in train if r['id'].startswith('v4_replay_')]
    edits=[r['messages'][-1]['tool_calls'][0]['function']['arguments'] for r in replay]
    actual['distinct_long_edits']=len({key(r['old_string']+'\n'+r['new_string']) for r in edits})
    if actual['distinct_long_edits']!=160:raise ValueError(actual['distinct_long_edits'])
    frozen=set()
    for path in (ROOT/'evals/benchmarks').glob('*.jsonl'):
        for row in read(path):
            if row.get('messages') or 'prompt' in row:frozen.add(key(question(row)))
    actual['frozen_exact_prompt_hits']=sum(key(question(r)) in frozen for r in train+dpo+rl)
    if actual['frozen_exact_prompt_hits']:raise ValueError('Frozen overlap')
    img=[{receipt['images'][p] for r in rows for p in r.get('images',[])} for rows in (train,valid)]
    if img[0]&img[1]:raise ValueError('Shared validation image')
    actual['referenced_image_payloads']=len(img[0]|img[1])
    # This is training-to-training reuse, recorded separately from held-out data.
    codes=lambda rows:{normalized(code.strip()) for r in rows for m in r['messages'] if m['role']=='assistant'
                  for code in re.findall(F+r'(?:rust|svelte)\s*\n(.*?)'+F,m.get('content') or '',re.S)}
    pref={normalized(code.strip()) for r in dpo for code in re.findall(F+r'(?:rust|svelte)\s*\n(.*?)'+F,visible(r),re.S)}
    actual['sft_shared_code_blocks']=len(set().union(*(answer_blocks(r) for r in train)) &
                                        set().union(*(answer_blocks(r) for r in valid)))
    if actual['sft_shared_code_blocks']:raise ValueError('Shared SFT answer blocks')
    actual['dpo_code_seen_in_sft']=len(pref&codes(train))
    actual['dpo_code_in_validation']=len(pref&codes(valid))
    if actual['dpo_code_in_validation']:raise ValueError('Solution overlap')
    report=ROOT/'reports/v4_diversity.json'
    before=prior() if BEFORE.exists() else json.loads(report.read_text())['before']
    result=dict(receipt=digest,passed=True,before=before,after=actual,method={
        'chosen_forms':'Replace decimal runs with # in the complete preferred answer, same as the initial audit.',
        'visible_forms':'Exclude the rationale, canonicalize auditor JSON, then replace digits.',
        'token_shapes':'Approximate punctuation patterns after removing paths, comments, quoted strings and words. A conservative syntactic diagnostic, not a count of independent problems.',
        'effective_forms':'Exponential Shannon entropy of normalized preferred answers.',
        'prompt_forms':'User text with whitespace collapsed, digits replaced and case folded. Excludes tool results and system context.'})
    report.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(actual))
if __name__=='__main__':check()
