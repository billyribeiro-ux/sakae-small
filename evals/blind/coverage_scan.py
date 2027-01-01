"""Literal answer-format inventory. Counts are evidence about text, not model ability."""
from collections import Counter
import json
from pathlib import Path
import re
from run import DATA, ROOT, sha

def signature(s):
    result=[]
    for name,pat in (
        ('rust_block',r'```(?:rust|rs)\s'),
        ('svelte_block',r'```svelte\s'),
        ('html_block',r'```html\s'),
        ('three_import',r'''(?:from\s*|import\s*\(\s*)['"]three['"]'''),
        ('gsap_calls',r'\bgsap\s*\.\s*(?:fromTo|from|to|timeline|set)\s*\('),
        ('dialog_showModal',r'\.showModal\s*\('),
        ('reduced_motion',r'prefers-reduced-motion'),
        ('external_js',r'''(?:from\s*|import\s*\(\s*|<script[^>]*?src\s*=\s*)['"]https?://'''),
        ('svelte_legacy_click',r'\bon:click='),
        ('svelte_current_click',r'\bonclick='),
        ('wasm_bindgen',r'wasm_bindgen'),
        ('dashmap',r'\bDashMap\b'),
        ('semaphore',r'\bSemaphore\b'),
    ):
        if re.search(pat,s):
            result.append(name)
    try:
        answer=json.loads(s.strip())
    except ValueError:
        answer=None
    if isinstance(answer,dict) and 'verdict' in answer:
        result.append('json_verdict_'+str(answer['verdict']))
        if set(answer)=={'verdict','replacement'}:
            result.append('two_key_review')
    if 'html_block' in result and 'three_import' in result:
        result.append('three_in_html')
    if 'html_block' in result and 'gsap_calls' in result:
        result.append('gsap_in_html')
    return result


def count(rows):
    markers=Counter()
    for row in rows:
        s='\n'.join(m['content'] for m in row['messages'] if m['role']=='assistant' and isinstance(m.get('content'),str))
        markers.update(signature(s))
    return dict(rows=len(rows),markers=dict(sorted(markers.items())))


if __name__=='__main__':
    blob=(DATA/'sft_train.jsonl').read_bytes()
    rows=list(map(json.loads,blob.splitlines()))
    doc=dict(source=sha(blob), sft=count(rows),added=count(rows[-16:]))
    (ROOT/'reports/blind/coverage.json').write_text(json.dumps(doc,indent=2)+'\n')
    print(doc)
