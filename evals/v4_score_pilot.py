"""Regrade the complete motion and Drizzle panels without training or running submitted code."""
import collections,hashlib,json,sys,gzip
from pathlib import Path
from compare_sakae_exports import ROOT,frozen
import sakae_stack_100_grader as stack
import sakae_bench_200_grader as bench
from v4_replay_mlx import sha
sys.path[:0]=[str(ROOT/'runtime'),str(ROOT/'pipeline')]
from v4_quality import fingerprint
from stack_context import contextualize
from v4_replay_mlx import chat

MOTION='motion_gsap_lenis'
DB='drizzle_sk37'
def historical():
    record=json.loads((ROOT/'reports/v4_live_comparison.json').read_text())
    for f,expected in record['inputs'].items():
        if fingerprint(ROOT/f)!=expected:raise ValueError('Historical grade changed '+f)
    z=gzip.decompress((ROOT/'exports/v4_comparison_generations_20261231.jsonl.gz').read_bytes())
    if sha(z)!=record['output_sha256']:raise ValueError('Raw generation digest')
    return {r['id']:r for r in map(json.loads,z.splitlines()) if r['bits']==6}

def score(group,entries,tasks):
    ids={k for k,v in tasks.items() if v['track']==group}
    if len(entries)!=25 or len(ids)!=25 or {r['id'] for r in entries}!=ids:raise ValueError('Incomplete '+group)
    grades=[]
    for r in entries:
        t=tasks[r['id']]
        g=stack.grade_v4_task(r['text'],t)
        code=bench.extract_code_block(r['text'],('svelte','html') if group==MOTION else ('ts','typescript','js'))
        parses=None
        if group==MOTION and code:
            out=stack.compile_svelte_563(code)
            parses=bool(out['ok'] and not out['warnings'])
        grades.append(dict(id=r['id'],tokens=r['tokens'],cap=r['cap'],passed=g['passed'],source_returned=bool(code),
          warning_free_component=parses,reason=g['reason'][:165],response_sha256=sha(r['text'].encode()),prompt=r['prompt_hash']))
    counts=dict(n=len(grades),passed=sum(r['passed'] for r in grades),complete_blocks=sum(r['source_returned'] for r in grades),
        at_cap=sum(r['tokens']>=r['cap'] for r in grades),total_tokens=sum(r['tokens'] for r in grades),
        reasons=collections.Counter(r['reason'].split(':')[0] for r in grades if not r['passed']))
    if group==MOTION:counts['warning_free_components']=sum(bool(r['warning_free_component']) for r in grades)
    return dict(summary=counts,grades=grades)

def evaluate(src,stages):
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(str(Path.home()/'models/sakae-mini'),local_files_only=True)
    tasks={r['id']:r for r in frozen()}
    old=historical()
    reports={}
    if 'repair' in stages:
        from v4_repair_replay import plan
        retries=json.loads((src/'repair-plan.json').read_text())
        if plan(src)!=retries:raise ValueError('Diagnostic plan changed')
        first={r['id']:r for g in (MOTION,DB) for r in map(json.loads,(src/f'context-{g}.jsonl').read_text().splitlines())}
    for stage in stages:
        for group in (MOTION,DB):
            if stage=='long' and group==DB:continue
            dest=src/('motion.jsonl' if stage=='long' else f'{stage}-{group}.jsonl')
            if stage=='original':entries=[r for k,r in old.items() if tasks[k]['track']==group]
            else:entries=list(map(json.loads,dest.read_text().splitlines()))
            for row in entries:
                t=tasks[row['id']]
                if stage in ('original','long'):
                    if old[t['id']]['prompt_hash']!=row['prompt_hash']:raise ValueError('Different original prompt')
                else:
                    msgs=contextualize(t['track'],chat(t))
                    if stage=='example':
                        from stack_examples import augment
                        _,msgs=augment(t['track'],msgs)
                    if stage=='repair':
                        parent=first[t['id']]
                        retry=retries[t['id']]['retry']
                        if retry:
                            msgs += [dict(role='assistant',content=parent['text']),retry]
                        elif row!=parent:raise ValueError('Successful response was changed')
                    ids=tok.encode(tok.apply_chat_template(msgs,tokenize=False,enable_thinking=False,add_generation_prompt=True),add_special_tokens=False)
                    if sha(json.dumps(ids).encode())!=row['prompt_hash']:raise ValueError('Context mismatch '+t['id'])
                if stage in ('context','repair','adapter','example') and row['think']:raise ValueError('Wrong reasoning mode')
                if row['cap']!=(1024 if stage=='original' else 3072):raise ValueError('Wrong cap')
            data=score(group,entries,tasks)
            reports.setdefault(stage,{})[group]=data
            print(stage,group,data['summary'],flush=True)
    return reports
if __name__=='__main__':
    result=evaluate(Path(sys.argv[1]),sys.argv[2:])
    (Path(sys.argv[1])/'graded.json').write_text(json.dumps(result,indent=2)+'\n')
