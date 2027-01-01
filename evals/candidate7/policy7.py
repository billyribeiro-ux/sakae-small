"""Candidate for the second generation on the Axum upload smoke test only."""
import retry7
from v4_rust_repair import UPLOAD

def revision_task(task,raw,grade):
    if task.get('id')!=UPLOAD:
        return retry7.parent(task,raw,grade)
    retry=retry7.revision_task(task,raw,grade)
    if task.get('bug_fix') or not any('Unit test failed' in d for d in grade.get('diagnostics',[])):
        return retry
    reminder=('Trace the resource count before each request, inside the writer, and after the response. '
              'A capacity of zero tests rejection and cannot reach a failing writer. '
              'Use an available slot to exercise a storage error and retry. '
              'After each completed request, even on error, the available count returns to its initial value. '
              'Check every assertion against the correct point in time. Keep both requests and verify the count is unchanged on a failed write.')
    return dict(retry,repair_input=reminder+'\n\n'+retry['repair_input'])

def public_failure(task,answer,grade):
    return revision_task(task,answer,{k:grade[k] for k in ('passed','reason','diagnostics')})
