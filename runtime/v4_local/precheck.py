"""Advisory pre-delivery checks for local, offline work. No access to test cases or answers."""
import argparse
import json
import re
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent)]
from feedback import file_block
from review_checks import compile_component


def review_errors(text, contract):
    def distinct(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError('duplicate review field')
        return dict(pairs)
    def invalid(x):
        raise ValueError(x)
    try:
        obj=json.loads(text,object_pairs_hook=distinct,parse_constant=invalid)
    except (ValueError,RecursionError):
        return ['Invalid JSON or duplicate key']
    expected={'verdict','replacement'} if contract=='replacement' else {
        'verdict','escalation_reason','findings','patches','regression_test_patch'}
    if not isinstance(obj,dict) or set(obj)!=expected or obj['verdict'] not in ('PASS','FAIL'):
        return ['Unexpected review fields or verdict']
    clean=obj['verdict']=='PASS'
    if contract=='replacement':
        val=obj['replacement']
        return [] if ((clean and val is None) or (not clean and isinstance(val,str) and val.strip())) else ['Inconsistent replacement']
    if obj['escalation_reason'] is not None or not all(isinstance(obj[k],list) for k in ['patches','findings']):
        return ['Invalid review data types']
    test=obj['regression_test_patch']
    if clean:
        return ['Changes attached to PASS'] if obj['patches'] or obj['findings'] or test is not None else []
    errors=[]
    if not obj['findings'] or any(not isinstance(i,dict) or not isinstance(i.get('evidence'),str)
                                    or not i['evidence'].strip() for i in obj['findings']):
        errors.append('Missing evidence on a finding')
    if not obj['patches'] or any(not isinstance(p,dict) or not all(isinstance(p.get(k),str)
            for k in ['file','search','replace']) or not p['file'] or not p['search'] or p['search']==p['replace']
            for p in obj['patches']):
        errors.append('Incomplete patch')
    if not isinstance(test,str) or not test.strip():
        errors.append('Missing regression test')
    elif re.search(r'^\s*(?:import\s+|export\s+|\S+/[\w.-]+\.tsx?\s*$)',test,re.M):
        errors.append('Regression must run in the module scope without a filename or imports')
    return errors


def inspect(text, contract):
    """Check one response for a named local contract. A clear result never authorizes shipping."""
    if contract in ('review','replacement'):
        return review_errors(text,contract)
    if contract not in ('svelte','html','ts','rust','wasm32'):
        raise ValueError('Unknown contract')
    block=file_block(text)
    language='rust' if contract=='wasm32' else contract
    if not block or block[0]!=language and not (language=='ts' and block[0]=='typescript'):
        return ['Expected one '+language+' fence']
    code=block[1]
    if language=='ts':
        import tempfile
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            file=Path(tmp)/'module.ts'
            file.write_text(code)
            compiler=HERE.parents[1]/'toolchains/v4/web/node_modules/.bin/tsc'
            test=subprocess.run([compiler,'--strict','--noEmit','--noResolve','--skipLibCheck','--target','ES2022',
                                 '--module','ESNext',file],cwd=tmp,capture_output=True,text=True,timeout=30)
            return [] if test.returncode==0 else [(test.stdout+test.stderr).replace(tmp,'')[:350] or 'Typecheck failed']
    if language=='rust':

        import diagnose
        result=diagnose.diagnosis(code,contract=='wasm32')
        issues=[f"{x['level']} {x['code'] or ''} {x['message']}" for x in result['diagnostics']]
        if result['status'] not in ('wasm_built','tests_passed','no_tests'):
            issues.append(result['status'])
        return issues
    errors=[]
    if language=='svelte':
        errors.extend(f"Svelte {v['code']} at line {v['line']}" for v in compile_component(code))
    if language in ('html','svelte'):
        # Check executable asset URLs, including inline import maps. Preserve SVG namespaces.
        if re.search(r'''(?:\bfrom\s*|\b(?:src|href)\s*=\s*|\bimport\s*\(?\s*|\burl\(\s*)["'](?:https?:)?//''',code,re.I):
            errors.append('Remote asset in offline document')
        for contents in re.findall(r'''<script[^>]*\btype\s*=\s*["']importmap["'][^>]*>(.*?)</script>''',code,re.S|re.I):
            if re.search(r'''["'](?:https?:)?//''',contents):errors.append('Remote import map')
    return errors


sys.path.insert(0,str(HERE.parents[1]/'evals/firstpass'))
sys.path.insert(0,str(HERE.parents[1]/'pipeline'))
sys.path.insert(0,str(HERE.parents[1]/'evals'))
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('contract',choices=['review','replacement','html','svelte','ts','rust','wasm32'])
    result=inspect(sys.stdin.read(),parser.parse_args().contract)
    print(json.dumps({'issues':result,'advisory_only':True}))
    raise SystemExit(1 if result else 0)

