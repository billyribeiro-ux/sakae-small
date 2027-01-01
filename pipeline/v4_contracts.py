"""Replay actual DPO edit arguments, patches, tests and intentional failures."""
import json, re, subprocess, tempfile
from pathlib import Path
from v4_quality import ROOT, fingerprint, verify_inputs, apply_patch
import v4_diversity as v
import v4_apex_compiler_gate as gate
import sakae_bench_200_grader as bench
import sakae_stack_100_grader as stack
from build_v4_apex_corpus import IDE_TOOLS
from v4_studio import studies

DATA=ROOT/'data/sakae_mini_v4_apex'
def replay():
    verify_inputs(DATA,DATA.parent/'rlvr_v3_prompts.jsonl')
    rows=list(map(json.loads,(DATA/'dpo_v4_train.jsonl').read_text().splitlines()))
    from v4_curate import curated,candidates,counts
    published=rows
    rows=list(candidates(IDE_TOOLS))
    if published!=curated(rows):
        raise ValueError('Generated preferences differ from published DPO')
    sft={r['id']:r for r in map(json.loads,(DATA/'sft_train.jsonl').read_text().splitlines())}
    for item in [*v.audit_examples(True),*v.rust_examples(True)]:
        if sft[item['id']]!=item:raise ValueError(item['id'])
    variants={r['key']:r for r in studies()}
    for r in (s for s in sft.values() if s['id'].startswith('v4_replay_')):
        key=r['id'][10:]
        snapshot,question,answer=r['messages']
        call,=answer['tool_calls']
        args=call['function']['arguments']
        fp=variants[key]['path']
        if fp!=args['file_path'] or fp not in question['content'] or call['function']['name']!='edit':
            raise ValueError(key)
        section=snapshot['content'].split('--- '+fp+' ---\n')
        if len(section)!=2:raise ValueError(key)
        src=section[1].split('\n\n--- ')[0].rstrip()
        if src!=variants[key]['bad'] or src.count(args['old_string'])!=1 or src.replace(args['old_string'],args['new_string'])!=variants[key]['good']:
            raise ValueError(key)
    pairs={r['id']:r for r in rows}
    stats={'motion_edits':0,'invalid_xml':0,'missing_test':0,'bad_edit':0,'sft_repairs':0,'dpo_repairs':0,'dpo_clean':0,
           'long_context_edits':sum(k.startswith('v4_replay_') for k in sft)}
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        passed=[]
        rejected=[]
        def write(key,src,test=None,expect=True):
            directory=root/key
            directory.mkdir()
            (directory/'frame.ts').write_text(src)
            if test is not None:(directory/'test.ts').write_text(test)
            (passed if expect else rejected).append('./'+key+('/frame.ts' if test is None else '/test.ts'))
        for i,brief,good,bad,tests in v.motion_cases():
            row=pairs[f'dpo_motion_{i}']
            write(f'original{i}',bad,tests,False)
            for side in ('chosen','rejected'):
                result=row[side]
                if stack.has_malformed_xml_tool_call(result):
                    if side=='chosen':raise ValueError(i)
                    stats['invalid_xml']+=1
                    continue
                calls=bench.parse_xml_tool_calls(result)
                if len(calls)<2 and side=='rejected':
                    stats['missing_test']+=1
                    continue
                edit,add=calls
                args=edit['arguments']
                if (edit['name']!='edit' or add['name']!='write_file' or args['file_path']!='src/lib/frame.ts'
                    or add['arguments']['file_path']!='src/lib/frame.test.ts'
                    or add['arguments']['content']!=tests or args['old_string']!=bad
                    or bad not in row['prompt_messages'][0]['content']):
                    raise ValueError(i)
                src=bad.replace(args['old_string'],args['new_string'])
                if side=='chosen' and src!=good:raise ValueError(i)
                write(f'motion{i}{side}',src,tests,side=='chosen')
                stats['motion_edits' if side=='chosen' else 'bad_edit']+=1
        for i,q,cq,fail,false_positive,good,bad,test in v.audit_cases():
            if i%len(v.OUTPUTS)>=20:
                r=sft[f'v4_review_fail_{i}']
                item=json.loads(r['messages'][-1]['content'])
                if apply_patch(r['messages'][-2]['content'],item)!=good:raise ValueError(i)
                stats['sft_repairs']+=1
            else:
                r=pairs[f'dpo_review_{i}']
                item=json.loads(r['chosen'])
                if item['verdict']=='PASS':
                    if r['prompt_messages'][-1]['content']!=cq or apply_patch(cq,json.loads(r['rejected']))!=bad:
                        raise ValueError(i)
                    stats['dpo_clean']+=1
                else:
                    if apply_patch(r['prompt_messages'][-1]['content'],item)!=good:raise ValueError(i)
                    stats['dpo_repairs']+=1
            write(f'guard{i}good',good+'\n'+test)
            write(f'guard{i}bad',bad+'\n'+test,expect=False)
        (root/'tsconfig.json').write_text(json.dumps({'compilerOptions':{
          'target':'es2023','module':'esnext','moduleResolution':'bundler','strict':True,'types':[],
          'noEmit':True,'skipLibCheck':True,'allowImportingTsExtensions':True}}))
        proc=subprocess.run([bench.find_tsc_bin(),'-p','.','--pretty','false'],cwd=root,capture_output=True,text=True,timeout=100)
        if proc.returncode:
            raise ValueError(proc.stdout[:1000]+proc.stderr[:500])
        (root/'runner.mjs').write_text("""
for (const file of GOOD) await import(file);
for (const file of BAD) {
  let detected=false;
  try {await import(file)} catch(e) {
    if(!/^(frame mismatch|invalid input accepted|valid boundary lost)/.test(e.message))throw e;
    detected=true;
  }
  if (!detected)throw Error('mutant survived '+file)
}""".replace('GOOD',json.dumps(passed)).replace('BAD',json.dumps(rejected)))
        subprocess.run(['node','runner.mjs'],cwd=root,check=True,timeout=120)
        stats.update(passing_ts_cases=len(passed),failing_ts_controls=len(rejected))
    # Compile the negative implementations. Each must fail its own regression test.
    with tempfile.TemporaryDirectory() as td:
        work=Path(td)
        modules=[]
        for i,row in enumerate(p for p in rows if p['id'].startswith('dpo_service_')):
            code=row['rejected'].split(v.F+'rust\n')[1].split(v.F)[0].replace('#![forbid(unsafe_code)]','')
            modules.append('pub mod m'+str(i)+' {\n'+code+'\n}')
        (work/'lib.rs').write_text('#![forbid(unsafe_code)]\n'+'\n'.join(modules))
        subprocess.run(['rustc','--edition=2024','--test','lib.rs','-o','tests'],cwd=work,check=True,timeout=120)
        proc=subprocess.run([work/'tests','--test-threads=3'],cwd=work,capture_output=True,text=True,timeout=90)
        failed=set(re.findall(r'^test m(\d+)::regression \.\.\. FAILED$',proc.stdout,re.M))
        if proc.returncode!=101 or failed!=set(map(str,range(300))):
            raise RuntimeError('Rust negative coverage '+str(len(failed)))
        stats['rust_regressions_detected']=len(failed)
    if stats['motion_edits']!=300 or stats['long_context_edits']!=160:raise ValueError(stats)
    stats.update(published=counts(published),control_pool=counts(rows),passed=True,receipt=fingerprint(DATA/'V4_APEX_CORPUS_RECEIPT.json'))
    print(stats)
    (ROOT/'reports/v4_contracts.json').write_text(json.dumps(stats,indent=2)+'\n')

if __name__=='__main__':
    replay()
