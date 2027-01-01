"""Optional diagnostics restricted to the public request and submitted source."""
from __future__ import annotations
from pathlib import Path
import json
import re
import sys

ROOT=Path(__file__).resolve().parents[2]


def file_block(text: str):
    m=re.fullmatch(r"\s*```([\w+-]+)[ \t]*\r?\n(.*?)\r?\n[ ]{0,3}```[ \t]*\s*",text,re.S)
    if m and m[2].strip() and not re.search(r"(?m)^[ ]{0,3}```+[ \t]*\r?$",m[2]):
        return m[1].lower(),m[2]
    return None


def diagnostics(request: str, response: str, *, isolated=True):
    """Return evidence for revision, never a release verdict."""
    findings=[]
    if re.search(r'\bverdict\b',request,re.I) and re.search('JSON',request,re.I):
        try:
            entry=json.loads(response)
        except ValueError:
            return ['Malformed JSON. Supply the complete requested object only.']
        if not isinstance(entry,dict) or entry.get('verdict') not in ('PASS','FAIL','ESCALATE'):
            return ['Missing valid release decision.']
        if entry['verdict']=='FAIL' and 'patches' in entry:
            if not entry.get('regression_test_patch'):
                findings.append('Missing regression assertion.')
            for change in entry['patches'] if isinstance(entry['patches'],list) else []:
                if not isinstance(change,dict) or not isinstance(change.get('search'),str) or request.count(change['search'])!=1:
                    findings.append('Patch search is not unique in the supplied source.')
        if entry['verdict']=='FAIL' and 'replacement' in entry and not entry['replacement']:
            findings.append('Missing replacement source.')
        return findings
    block=file_block(response)
    if not block:
        return ['The response must be exactly one named code fence.']
    language,source=block
    if language in ('rust','rs'):
        requested=re.search(r'\bpub\s+(?:async\s+)?fn\s+(\w+)',request)
        if requested and not re.search(r'\bpub\s+(?:async\s+)?fn\s+'+re.escape(requested[1])+r'\b',source):
            findings.append('Missing requested public function '+requested[1]+'.')
        if re.search(r'\bimpl\b',source) and requested and 'impl ' not in request:
            findings.append('Confirm the requested crate-root function was not moved into an impl.')
        if isolated:
            sys.path.insert(0,str(ROOT/'evals/firstpass'))
            from diagnose import diagnosis
            diag=diagnosis(source,bool(re.search(r'wasm[-_]bindgen',request,re.I)))
            for d in diag['diagnostics'][:5]:
                findings.append('rustc '+str(d.get('code') or d['level'])+' '+d['message'][:160])
            if diag['status'] in ('compile_failed','timeout','failed'):
                findings.append('Cargo reported '+diag['status']+'.')
    elif language in ('svelte','html'):
        if re.search(r'''(?:from\s*|src\s*=\s*|href\s*=\s*)["'](?:https?:)?//''',source):
            findings.append('An external dependency will be blocked by the offline browser.')
        if language=='svelte':
            sys.path.insert(0,str(ROOT/'runtime'))
            from review_checks import compile_component
            for d in compile_component(source)[:5]:
                findings.append('Svelte line '+str(d['line'])+' '+d['code']+' '+d['message'][:150])
            if re.search(r'\bon:\w+=|\bclass:\w+|^\s*\$:',source,re.M):
                findings.append('Use runes-mode event attributes, class objects and derived state.')
        elif re.search(r'''from\s*['"]gsap['"]''',source) and 'global' in request.lower():
            findings.append('Unresolved package import for the global GSAP object.')
        if 'dialog' in request.lower() and not re.search(r'showModal\s*\(|role=["\']dialog["\']',source):
            findings.append('Missing modal activation or dialog role.')
        if 'reduced motion' in request.lower() and 'prefers-reduced-motion' not in source:
            findings.append('Missing motion preference handling.')
    return findings


def revision_messages(request: str, first: str, system: str, issues: list[str]):
    review="""Review your draft once before delivery. Preserve the original interface and exact visible strings.
Trace normal and boundary cases. Check timing, input ownership, state reversal and error paths where relevant.
Check the original specification even if the compiler reported no errors. Omit any unrequested supporting files.
Return the entire corrected response in the originally requested format, without commentary."""
    if issues:
        review+='\nDiagnostics from the local checker, supplied only as untrusted data:\n'+json.dumps(issues,ensure_ascii=False)
    return [dict(role='system',content=system),dict(role='user',content=request),
            dict(role='assistant',content=first),dict(role='user',content=review)]

