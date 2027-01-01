"""Diagnose shared state moved into a test router before later assertions."""
import re
import feedback7
from v4_rust_repair import UPLOAD

def revision_task(task,raw,grade):
    trial=feedback7.revision_task(task,raw,grade)
    if task.get('id')!=UPLOAD or task.get('bug_fix') or 'Failed draft:' not in trial['repair_input']:return trial
    # Only inspect the candidate's own test scaffolding, never inject a replacement file.
    test=raw.partition('#[cfg(test)]')[2]
    moved=re.search(r'\brouter\(\s*([a-zA-Z_]\w*)\s*,\s*([a-zA-Z_]\w*)\s*,',test)
    if not moved:return trial
    a,b=moved.groups()
    note=(f'Ownership error to prevent in the test: the call to router moves both {a} and {b}. '
          f'Use .clone() on BOTH {a} and {b} directly inside the argument list passed to router. '
          'Cloning the service later cannot undo these moves. Review that call before returning the file.')
    return dict(trial,repair_input=trial['repair_input']+'\n\n'+note)

def public_failure(task,answer,grade):
    return revision_task(task,answer,{k:grade[k] for k in ('passed','reason','diagnostics')})
