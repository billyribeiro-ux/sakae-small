"""Compiler feedback for the second attempt only. No fixture solutions or hidden tests."""
import re
from v4_host_smoke import revision_task as parent


def revision_task(task,raw,grade):
    retry=parent(task,raw,grade)
    if not task.get('bug_fix'):return retry
    original=task['repair_input']
    source=retry['repair_input']
    if 'Failed draft:' not in source or not source.startswith(original+'\n\n'):return retry
    # The previous version presented two complete files, the broken input first.
    # Keep its issue description, then the most recent draft as the only editable file.
    brief=original.partition(chr(96)*3)[0].strip()
    recent=source[len(original)+2:]
    note='\n'.join(grade.get('diagnostics',[]))
    steps=['Use the failed draft below as your single working copy. Keep all correct changes and the original public interface.',
           'There are two separate obligations. Preserve the acquired guard through the write await, and exercise that lifetime in the async test.',
           'Do not reintroduce a discarded guard while editing a test. Review each acquisition and the final expression of each async callback.']
    if re.search(r'let\s+Ok\s*\(\s*_\s*\)\s*=\s*[^;]{1,240}\.try_acquire(?:_owned)?\s*\(',raw):
        steps.append('Your draft still discards the acquired resource in a wildcard. Bind it to a named local that remains in scope until the awaited work completes.')
    if 'E0271' in note and 'Result' in note:
        steps.append('The async test callback must return the requested Result. Its last expression must return success, without a semicolon. If the handler already holds its permit, preserve the handler verbatim.')
    return dict(retry,repair_input='\n\n'.join((brief,*steps,recent)))


def public_failure(task,answer,grade):
    """Only fields already transmitted to the isolated worker and returned over its protocol."""
    return revision_task(task,answer,{k:grade[k] for k in ['passed','reason','diagnostics']})
