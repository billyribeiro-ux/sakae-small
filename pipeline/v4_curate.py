"""Select executable preference contracts before publication. No random sampling."""
import collections
import json
from v4_diversity import answer, user, xml
from v4_quality import repairs, normalized, ROOT

def local_repair(r,tools):
    # The browser harness owns the exact complete source for each variant.
    # Teach one anchored edit for each isolated regression, without rewarding
    # the model for copying thousands of unchanged tokens.
    _,_,component,i=r['id'].split('_')
    good,bug,issue,check=repairs()[component][int(i)]
    path='src/lib/'+component+'.svelte'
    before=r['rejected'].split('```svelte\n')[1].split('\n```')[0]
    after=r['chosen'].split('```svelte\n')[1].split('\n```')[0]
    assert before.count(bug)==1 and before.replace(bug,good)==after
    q=f'{issue} Apply one exact edit to {path}. Regression check — {check}\n```svelte\n{before}\n```'
    def edit(old,new):
        return answer(xml('edit',file_path=path,old_string=old,new_string=new),check)
    # A reversed search cannot apply cleanly, or would reintroduce the fault.
    return dict(id=r['id'],category='component_edit',tools=tools,prompt_messages=[user(q)],
                chosen=edit(bug,good),rejected=edit(good,bug))

def candidates(tools):
    from v4_diversity import legacy_preferences
    from v4_studio import studies
    graphics={r['key']:r for r in studies()}
    for original in legacy_preferences(tools):
        key=original['id']
        if key.startswith('dpo_ui_'):
            yield local_repair(original,tools)
            continue
        if key.startswith('dpo_print_'):
            # A greenfield commission. Supply the actual rendering requirements,
            # not a complete implementation with one token changed.
            g=graphics[key[10:]]
            q=g['prompt']+' Guard against this regression. '+g['issue']+' Return the full typed Svelte component.'
        else:
            yield original
            continue
        yield dict(original,prompt_messages=[user(q)])
    from v4_capabilities import extra_pairs
    yield from extra_pairs()

def edge_map(rows):
    from v4_similarity import near,targets,question
    # Match exactly the audit definition, including the same neighbor on both axes.
    response={(i,j) for i,j,s in near([targets(r) for r in rows])}
    links=[set() for r in rows]
    for i,j,s in near([question(r) for r in rows]):
        if (i,j) in response:
            links[i].add(j)
            links[j].add(i)
    return links

def curated(rows):
    from v4_diversity_gate import key,question,visible
    # Keep hard cases from sparse neighborhoods first. Same inputs with different
    # answers and identical solutions cannot enter as nominally new tasks.
    links=edge_map(rows)
    taken=set()
    prompts,programs=set(),set()
    ids=[r['id'] for r in rows]
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate candidate ids')
    for i in sorted(range(len(rows)),key=lambda i:(len(links[i]),ids[i])):
        row=rows[i]
        prompt=key(question(row))
        text=normalized(visible(row))
        clean=row['category']=='ship_auditor_contrastive' and json.loads(row['chosen'])['verdict']=='PASS'
        if (links[i]&taken or prompt in prompts or (not clean and text in programs)):continue
        prompts.add(prompt)
        programs.add(text)
        taken.add(i)
    return [r for i,r in enumerate(rows) if i in taken]

def counts(rows):
    return dict(collections.Counter(r['id'].split('_')[1] for r in rows))

def inventory():
    from build_v4_apex_corpus import IDE_TOOLS
    from v4_diversity_gate import stats
    pool=list(candidates(IDE_TOOLS))
    selected=curated(pool)
    print('pool',counts(pool),'selected',counts(selected))
    print(stats(selected))
    print('clean',sum(r['category']=='ship_auditor_contrastive' and json.loads(r['chosen'])['verdict']=='PASS' for r in selected))
if __name__=='__main__':inventory()

def reconstruct(row):
    """Apply the published XML edit and prove the negative cannot correct the file."""
    from v4_quality import preference_repairs
    import sys
    sys.path.insert(0,str(ROOT/'evals'))
    import sakae_bench_200_grader as bench
    import sakae_stack_100_grader as stack
    from build_v4_apex_corpus import IDE_TOOLS
    reference=next(r for r in preference_repairs() if r['id']==row['id'])
    if row!=local_repair(reference,IDE_TOOLS):raise ValueError(row['id'])
    before=row['prompt_messages'][0]['content'].split('```svelte\n')[1].rsplit('\n```',1)[0]
    for side in ('chosen','rejected'):
        if stack.has_malformed_xml_tool_call(row[side]):raise ValueError(row['id'])
        call,=bench.parse_xml_tool_calls(row[side])
        args=call['arguments']
        if call['name']!='edit' or args['file_path']!='src/lib/'+row['id'].split('_')[2]+'.svelte':
            raise ValueError(row['id'])
        old=args['old_string']
        fixed=before.replace(old,args['new_string']) if before.count(old)==1 else before
        expected=reference['chosen'].split('```svelte\n')[1].split('\n```')[0]
        if (side=='chosen')!=(fixed==expected):raise ValueError(row['id'])
    return reference
