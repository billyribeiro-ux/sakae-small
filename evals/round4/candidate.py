"""Build a separate, unpromoted corpus variant. All mutations must survive compilation and fail behavior."""
from experiment import *
from shipping_examples import CASES, CRITIQUES
from v4_ready import PASS, AUDIT, compact, validate_auditor_response, apply_patch
from checks import grade
from zipfile import ZipFile

PARENT=ROOT/'data/sakae_mini_v4_ready'
SOURCE=ROOT/'data/sakae_mini_v4_round3_candidate'
ADD=ROOT/'data/sakae_mini_v4_round4_candidate'


def exercises():
    require(len(CASES)==len({r[0] for r in CASES})==16,'case coverage')
    for idx,(key,requirement,good,before,after,test) in enumerate(CASES):
        require(good.count(before)==1 and before!=after,key)
        bad=good.replace(before,after)
        clean=idx%2==0
        source=good if clean else bad
        path='src/lib/studio/'+key+'.ts'
        title,impact,condition=CRITIQUES[key]
        # A clean sample has a plausible but wrong review as its rejection.
        search,repl=(before,after) if clean else (after,before)
        require(source.count(search)==1,key+' patch')
        line=1+source[:source.index(search)].count('\n')
        evidence=source.splitlines()[line-1].strip()
        regression='if ('+('' if clean else '!')+'('+condition+')) throw new Error('+json.dumps(title)+')'
        fail=dict(PASS,verdict='FAIL',findings=[dict(file=path,line=line,title=title,severity='blocker',
                  evidence=evidence,impact=impact)],patches=[dict(file=path,search=search,replace=repl)],
                  regression_test_patch=regression)
        prompt=requirement+'\nReview `'+path+'` before release.\n```\n'+source+'\n```'
        row=dict(id='v4_review_'+key,category='ship_auditor_contrastive',
                 prompt_messages=[dict(role='system',content=AUDIT),dict(role='user',content=prompt)],
                 chosen=compact(PASS if clean else fail),rejected=compact(fail if clean else PASS))
        for side,expected in zip(('chosen','rejected'),(good,bad),strict=True):
            verdict=json.loads(row[side])
            require(not validate_auditor_response(verdict),key+' schema')
            require((source if verdict['verdict']=='PASS' else apply_patch(prompt,verdict))==expected,key)

        yield key,row,good,bad,test


def controls(base):
    out=base/'audit-pairs'
    out.mkdir(exist_ok=True)
    for key,row,good,bad,test in exercises():
        path=out/(key+'.json')
        if path.exists():
            if read(path)['row']==digest(row) and read(path)['test']==sha(test.encode()):continue
        results=dict(row=digest(row),test=sha(test.encode()))
        for side,code,expected in [('chosen',good,True),('rejected',bad,False)]:
            task=dict(id='studio4_'+key,track='ts_repair')
            g=grade(task,'```ts\n'+code+'\n```',dict(test=test),out/side)
            print(key,side,g['passed'],g['reason'][:160],flush=True)
            require(g['passed'] is expected and g.get('runs') and (expected or g['reason']=='behavior'),key)
            results[side]=dict(code=sha(code.encode()),grade=g)
        assertion=json.loads(next(row[x] for x in ('chosen','rejected') if json.loads(row[x])['verdict']=='FAIL'))['regression_test_patch']
        clean=json.loads(row['chosen'])['verdict']=='PASS'
        for side,code,expected in [('original',good if clean else bad,False),('patch',bad if clean else good,True)]:
            program=code+'\nexport function regression(){'+assertion+';return true}'
            g=grade(task,'```ts\n'+program+'\n```',dict(test='return m.regression()'),out/side)
            print(key,side,g['passed'],g['reason'][:120],flush=True)
            require(g['passed'] is expected and g.get('runs'),key+' regression')
            results[side]=dict(code=sha(program.encode()),grade=g)
        path.write_text(json.dumps(results,indent=2)+'\n')


if __name__=='__main__' and sys.argv[2]=='controls': controls(Path(sys.argv[1]))


def previous_checks():
    receipt=read(ROOT/'reports/round3/evidence.json')
    path=ROOT/'exports'/receipt['file']
    verification=read(SOURCE/'verification.json')
    practice=SOURCE/'practice.jsonl'
    require(sha(practice.read_bytes())==verification['sha256'] and
            sha((PREVIOUS/'stage.py').read_bytes())==verification['builder'] and
            sha(path.read_bytes())==receipt['sha256'],'previous candidate lineage')
    staged=rows(practice)
    checks=verification['checks']
    require(len(checks)==len(staged)==18,'SFT coverage')
    with ZipFile(path) as bundle:
        for row in staged:
            key=row['topic']
            raw=bundle.read('studio/'+key+'.json')
            rec=json.loads(raw)
            require(sha(raw)==checks[key]['sha256'] and rec['item']==row and
                    rec['positive']['passed'] is True and rec['negative']['passed'] is False,key)
    return staged,checks


def pair_checks(base):
    out={}
    for k,row,good,bad,test in exercises():
        path=base/'audit-pairs'/(k+'.json')
        info=read(path)
        require(info['row']==digest(row) and info['test']==sha(test.encode()),k+' row drift')
        clean=json.loads(row['chosen'])['verdict']=='PASS'
        review=json.loads(row['rejected' if clean else 'chosen'])
        def program(code):
            return code+'\nexport function regression(){'+review['regression_test_patch']+';return true}'
        for side,source,ok in [('chosen',good,True),('rejected',bad,False),
                               ('original',program(good if clean else bad),False),
                               ('patch',program(bad if clean else good),True)]:
            grade=info[side]['grade']
            run,=grade['runs']
            require(info[side]['code']==sha(source.encode()) and grade['passed'] is ok and
                    not grade.get('warnings') and not run['network'] and
                    run['name']=='chromium' and (not ok or not (run['errors'] or run['issues'])),k+' '+side)
        require(info['rejected']['grade']['reason']=='behavior' and
                review['findings'][0]['title'] in info['original']['grade']['reason'],k+' assertion')
        out[k]=dict(sha256=sha(path.read_bytes()),accept='PASS' if clean else 'FAIL',verified=True)
    require(sum(item['accept']=='PASS' for item in out.values())==8,'imbalanced')
    return out


def screen_examples(sft):
    from screen import audit,question,targets,grams
    new=[dict(id=r['id'],prompt=question(r)) for r in sft]
    bodies=[dict(id=r['id'],prompt=targets(r)) for r in sft]
    for k,r,good,bad,test in exercises():
        new.append(dict(id=r['id'],prompt=question(r)))
        bodies.append(dict(id=r['id'],prompt=good))
    results=dict(prompts=audit(new),implementations=audit(bodies))
    candidates=[grams(x['prompt']) for x in new+bodies]
    candidates.extend(grams(r[3]) for r in exercises())
    groups={}
    for study in ('firstpass','blind','stackprobe','round3','round4'):
        groups[study]=[r['prompt'] for r in rows(HERE.parent/study/'briefs.jsonl')]
    for folder in ('blind/fixes','round3/repairs'):
        groups[folder]=[p.read_text() for p in (ROOT/'reports'/folder).iterdir() if p.is_file()]
    for study in ('round3','round4'):
        groups[study+'-oracles']=[v[key] for v in read(HERE.parent/study/'private.json').values()
                                for key in ('good','bad','test','source') if isinstance(v.get(key),str)]
    results['evaluation']={}
    for group,other in groups.items():
        peak=max(len(a&b)/len(a|b) for b in map(grams,other) for a in candidates)
        require(peak<.8,group+' overlap')
        results['evaluation'][group]=dict(count=len(other),highest=peak)
    return results


def chunks(base):
    from extra import supplement
    new=supplement(base)[0]
    return {'sft_train.jsonl':(SOURCE/'practice.jsonl').read_bytes()+''.join(compact(r)+'\n' for r in new).encode(),
            'dpo_v4_train.jsonl':''.join(compact(r[1])+'\n' for r in exercises()).encode()}


def variant(base):
    from dpo_train_v4 import validate_dpo_dataset
    from v4_quality import verify_inputs
    from v4_similarity import profile
    verify_inputs(PARENT,PARENT/'rlvr_v4_prompts.jsonl')
    dest=base/'variant'
    dest.mkdir(exist_ok=True)
    counts={}
    data=[]
    additions=chunks(base)
    for name in ('sft_train.jsonl','sft_valid.jsonl','dpo_v4_train.jsonl','rlvr_v4_prompts.jsonl'):
        raw=(PARENT/name).read_bytes()
        require(raw.endswith(b'\n'),name)
        combined=raw+additions.get(name,b'')
        path=dest/name
        path.write_bytes(combined)
        items=rows(path)
        require(len({x['id'] for x in items})==len(items),name+' IDs')
        counts[name]=dict(parent=sha(raw),candidate=sha(combined),rows=len(items))
        data.append(items)
    require([len(x) for x in data]==[5246,547,1897,192],'counts')
    validation=validate_dpo_dataset(dest/'dpo_v4_train.jsonl')
    require(validation['dry_run_ok'] and validation['num_pairs']==1897,'merged DPO validation')
    print('merged candidate validated',flush=True)
    stats=profile(*data)
    for split in ('sft','dpo'):
        g=stats['training'][split]
        require(not any(k.startswith(('studio_','v4_review_','atelier_')) for k in g['neighbors']),'similar prompt AND response')
        g['adjacency_sha256']=digest(g.pop('separate'))
        g.pop('neighbors')
    return dict(counts=counts,dpo=validation,similarity=stats)


def build(base):
    from transformers import AutoProcessor
    from sft import encode_row
    from dpo_train_v4 import encode_pair
    staged,checks=previous_checks()
    from extra import supplement
    new,proof=supplement(base)
    staged+=new
    checks.update(proof)
    require(len(checks)==len(staged)==31,'combined lessons')
    pairs=pair_checks(base)
    print('Previous receipts and 64 new browser decisions verified',flush=True)
    proc=AutoProcessor.from_pretrained(str(base/'model'),local_files_only=True)
    tok=proc.tokenizer
    prefix=tok.encode('<|im_start|>assistant\n',add_special_tokens=False)
    eos=tok.convert_tokens_to_ids('<|im_end|>')
    for r in staged:
        batch=encode_row(r,proc,prefix,eos,24576,None)
        require(batch is not None,'invalid SFT '+r['topic'])
        labels=[n for n in batch['labels'][0].tolist() if n!=-100]
        check=checks[r['topic']]
        if 'supervised_tokens' not in check:
            check.update(supervised_tokens=len(labels),sequence_length=int(batch['labels'].shape[-1]))
        require(0<len(labels)<int(batch['labels'].shape[-1])<=24576 and len(labels)==check['supervised_tokens'] and labels[-1]==eos and
                int(batch['labels'].shape[-1])==check['sequence_length'] and
                r['messages'][-1]['content'] in tok.decode(labels),r['topic'])
    for k,r,_,_,_ in exercises():
        prompt,chosen,rejected=encode_pair(tok,r,24576)
        pairs[k].update(token_counts=list(map(len,(prompt,chosen,rejected))),
                        encoded=digest([prompt,chosen,rejected]))
    print('Training encoders preserved all 31 answers and 32 alternatives',flush=True)
    screens=screen_examples(staged)
    print('Similarity screening passed',flush=True)
    merged=variant(base)
    proof=dict(eligible_for_training=False,integrated=False,model_updated=False,parent=str(PARENT.relative_to(ROOT)),
               inputs={str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in (
                   Path(__file__),HERE/'systems.py',HERE/'showcase.py',HERE/'preview.py',HERE/'preview.cjs',HERE/'extra.py',
                   HERE/'shipping_examples.py',ROOT/'dpo_train_v4.py',ROOT/'sft.py',
                   SOURCE/'verification.json',PARENT/'V4_APEX_CORPUS_RECEIPT.json')},
               revision=read(ROOT/'reports/v4_gpu_cache.json')[0]['snapshot'],
               sft_checks=checks,dpo_checks=pairs,canonical_pass_count=8,overlap=screens,variant=merged)
    ADD.mkdir(exist_ok=True)
    for k,v in chunks(base).items():
        (ADD/('dpo_additions.jsonl' if k.startswith('dpo') else 'sft_additions.jsonl')).write_bytes(v)
    (ADD/'verification.json').write_text(json.dumps(proof,indent=2)+'\n')
    print('Prepared 31 SFT and 16 DPO additions separately from the active corpus')


if __name__=='__main__' and sys.argv[2]=='stage': build(Path(sys.argv[1]))

