"""Optional checks driven by the requested public interface. Diagnostics alone cannot certify behavior."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from precheck import inspect,file_block


def additional(text,contract,brief):
    block=file_block(text)
    if not block:return []
    language,code=block
    if contract=='html' and language=='html':
        def quoted(label):
            match=re.search(r'["“]([^"”\n]{1,128})["”]\s+as\s+(?:the\s+)?'+label+r'\b',brief,re.I)
            return match[1] if match else None
        data=dict(source=code,title=quoted(r'h1'),button=quoted(r'(?:native\s+)?button'))
        result=subprocess.run(['node',Path(__file__).with_name('offline.cjs')],input=json.dumps(data),
                              capture_output=True,text=True,timeout=22,check=True)
        return json.loads(result.stdout)
    if contract=='rust' and language=='rust':
        # Assert crate-root visibility at compile time. Never splice user code from the brief.
        names=sorted(set(re.findall(r'\bpub\s+(?:async\s+)?fn\s+([A-Za-z_]\w*)\s*[(<]',brief,re.ASCII)))
        if names and len(names)<=24:
            from diagnose import diagnosis
            exports='\n'.join(f'#[allow(unused_imports)] pub use crate::{n};' for n in names)
            witness='\nmod checked_public_exports {\n'+exports+'\n}\n'
            result=diagnosis(code+witness,False)
            if result['status']=='compile_failed':return ['Could not import the requested public functions from the crate root']
    if contract=='ts' and language in ('ts','typescript'):
        if (re.search(r'\b(?:invalid|fractional|noninteger)\s+(?:indices|indexes|index)\b',brief,re.I)
                and re.search(r'\bMath\.(?:floor|ceil|trunc|round)\s*\(',code)
                and not re.search(r'\bNumber\.is(?:Safe)?Integer\s*\(',code)):
            return ['Review index coercion. Test fractions and out-of-range destinations before rounding or splicing.']
    return []


def check(text,contract,brief):
    return inspect(text,contract) or additional(text,contract,brief)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('contract',choices=['review','replacement','html','svelte','ts','rust','wasm32'])
    parser.add_argument('--brief',type=Path,required=True)
    args=parser.parse_args()
    issues=check(sys.stdin.read(),args.contract,args.brief.read_text())
    print(json.dumps(dict(advisory_only=True,issues=issues)))
    raise SystemExit(1 if issues else 0)

