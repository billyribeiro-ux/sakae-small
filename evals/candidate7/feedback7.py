"""Apply public ownership diagnostics at the end of the corrective request."""
import policy7,re
from v4_rust_repair import UPLOAD

def revision_task(task,raw,grade):
    trial=policy7.revision_task(task,raw,grade)
    if task.get('id')!=UPLOAD or 'Failed draft:' not in trial['repair_input']:return trial
    diagnostics='\n'.join(grade.get('diagnostics',[]))
    notes=[]
    if re.search(r'let\s+Ok\s*\(\s*_\s*\)\s*=\s*[^;]{1,240}\.try_acquire(?:_owned)?\s*\(',raw):
        notes.append('Review the production try_acquire pattern last. In Rust a lone underscore is a wildcard and drops the returned permit right away. A leading underscore followed by a name is a real binding. Hold the permit in that binding for the entire handler scope. Changing only the test does not repair the handler.')
    if not task.get('bug_fix') and ('Unit test failed' in diagnostics or 'E0382' in diagnostics):
        notes.append('Audit the test setup for ownership. Each Arc moved into the router is consumed. Pass a clone of any handle needed for assertions after the request. A failed storage write still returns the slot before the response. Check that both attempts reach the writer.')
    if not notes:return trial
    return dict(trial,repair_input=trial['repair_input']+'\n\n'+'\n'.join(notes))

def public_failure(task,answer,grade):
    return revision_task(task,answer,{k:grade[k] for k in ('passed','reason','diagnostics')})
