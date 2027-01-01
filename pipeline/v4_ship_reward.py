"""Ground the 32 shipping rollouts in previously replayed browser fixtures.

Never execute generated tests or edits. A valid alternate solution earns partial
credit for localization and applicability, pending an independent behavior test.
"""
import json
import functools
from v4_quality import apply_patch

@functools.cache
def references():
    from v4_studio import studies
    return {case['scene']+1:case for case in studies() if case['curve']==14 and case['scene']<16}

def case_for(task):
    if task.get('edition')=='paired-interaction':
        from v4_arch_bank import study
        case=study(task)
    else:
        case=references()[int(task['id'].split('_')[-1])]
    source=case['bad' if task['expected_verdict']=='FAIL' else 'good']
    if task['prompt'].count(source)!=1 or task['messages'][-1]['content']!=task['prompt']:
        raise ValueError('Unknown audit input '+task['id'])
    return case

def grade(text,task,grader):
    if task['track']!='ship_auditor':return grader(text,task,dense=True)
    case=case_for(task)
    def miss(reason,score=-1.0):
        return dict(passed=False,reward=score,reason=reason,details={})
    try:
        obj=json.loads(text)
        if not isinstance(obj,dict) or set(obj)!={'verdict','escalation_reason','findings','patches','regression_test_patch'}:
            return miss('expected_strict_review')
        result=grader(text,task,dense=True)
        if task['expected_verdict']=='PASS':return result
        if not result['passed']:
            return miss('unverified_review',min(-.25,result['reward']))
        finding,=obj['findings']
        line=finding['line']
        if (finding.get('severity')!='blocker' or type(line)!=int or
            not all(isinstance(finding.get(field),str) and finding[field].strip() for field in ('title','impact','evidence'))):
            return miss('missing_blocker_evidence')
        after=apply_patch(task['prompt'],obj)
        if case['bad'].splitlines()[line-1]==case['good'].splitlines()[line-1]:
            return miss('wrong_fault_location',-.5)
        if after!=case['good']:
            return miss('localized_unverified_edit',.1)
        if not (isinstance(obj['regression_test_patch'],str) and obj['regression_test_patch'].strip()):
            return miss('correct_edit_without_regression_spec',.6)
        return dict(passed=True,reward=1.0,reason='matches_browser_verified_repair',details={'test_executed':False})
    except (TypeError,ValueError,KeyError,AttributeError,IndexError,RecursionError):
        return miss('invalid_review')

