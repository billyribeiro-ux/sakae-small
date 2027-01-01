"""Validate candidate edits in memory only. A clean result still requires behavioral verification."""
import copy,json,re,sys,subprocess,tempfile
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'evals'))
import sakae_stack_100_grader as stack
from sakae_bench_200_grader import gsa
if __package__:
    from .review_checks import compile_component
else:
    from review_checks import compile_component

def canonical(obj):
    result=copy.deepcopy(obj)
    if not isinstance(result,dict) or not isinstance(result.get('patches'),list):
        raise ValueError('malformed_response')
    for p in result['patches']:
        if not isinstance(p,dict): raise ValueError('malformed_patch')
        if 'replacement' in p:
            if 'replace' in p:raise ValueError('ambiguous_replacement')
            p['replace']=p.pop('replacement')
    try:
        errors=gsa.validate_auditor_response(result)
    except (TypeError,ValueError):
        raise ValueError('invalid_schema') from None
    if errors or set(result)!=set(gsa.REQUIRED_KEYS):
        raise ValueError('invalid_schema')
    return result

def typescript_issues(source):
    # Compare full compiler diagnostics, including missing modules, without loading project scripts.
    with tempfile.TemporaryDirectory(prefix='sakae_review_') as td:
        fp=Path(td)/'answer.ts'
        fp.write_text(source+'\nexport {};\n')
        args=[stack.b200.find_tsc_bin(None),'--noEmit','--target','ES2022','--module','ESNext',
              '--moduleResolution','bundler','--skipLibCheck',*stack.b200.ts_fixture(fp)]
        result=subprocess.run(args,cwd=td,capture_output=True,text=True,timeout=20)
    errors=re.findall(r'error (TS\d+:[^\n]+)',result.stdout+result.stderr)
    if result.returncode and not errors:raise RuntimeError('TypeScript did not return diagnostics')
    return Counter(errors)

def inspect_edits(obj,prompt):
    if obj['verdict']!='FAIL':return []
    documents={}
    for path,src in re.findall(r'(?m)^File:\s*\x60([^\x60\n]+)\x60\s*\x60{3}[^\n]*\n(.*?)\x60{3}',prompt,re.S):
        if path in documents:return ['ambiguous_source']
        documents[path]=src
    changes={}
    for patch in obj['patches']:
        path,old,new=[patch[k] for k in ('file','search','replace')]
        if path not in documents:return ['missing_named_source']
        src=documents[path]
        if not old.strip() or src.count(old)!=1:return ['ambiguous_search']
        if not new.strip() or old.strip()==new.strip():return ['no_change']
        start=src.index(old)
        changes.setdefault(path,[]).append((start,start+len(old),new))
    errors=[]
    for path,edits in changes.items():
        before=after=documents[path]
        bound=len(before)
        for start,end,new in sorted(edits,reverse=True):
            if end>bound:return ['overlapping_edits']
            bound=start
            after=after[:start]+new+after[end:]
        if path.endswith('.ts'):
            errors.extend((typescript_issues(after)-typescript_issues(before)).elements())
        elif path.endswith('.svelte'):
            errors.extend(d['code'] for d in compile_component(after))
        else:
            errors.append('language_requires_independent_check')
    return errors

def check(text,prompt):
    try:
        parsed=json.loads(text)
        obj=canonical(parsed)
        errors=inspect_edits(obj,prompt)
        return dict(verdict=obj['verdict'],converted=parsed!=obj,issues=errors,requires_review=True)
    except (ValueError,TypeError,RecursionError) as e:
        return dict(verdict=None,converted=False,issues=[str(e)[:120]],requires_review=True)
