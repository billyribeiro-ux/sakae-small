"""Review public contracts before handoff. Hints are advisory and never authorize release."""
import argparse
import json
from pathlib import Path
import re
import sys
from edge_checks import check as compile_checks
from precheck import file_block


def early_commit(source):
    """A mutable byte slice can be advanced before a later checked operation returns None."""
    code=re.sub(r'//[^\n]*|/\*.*?\*/|"(?:[^"\\]|\\.)*"',' ',source,flags=re.S)
    for fn in re.split(r'\bfn\s+',code)[1:]:
        declaration,_,body=fn.partition('{')
        if not re.search(r'->\s*(?:Option|Result)\s*<',declaration):continue
        refs=re.findall(r"\b([A-Za-z_]\w*)\s*:\s*&\s*mut\s*&\s*(?:'\w+\s*)?\[\s*u8\s*\]",declaration)
        for name in refs:
            write=re.search(r'(?m)(?:^|[;{}])\s*\*'+re.escape(name)+r'\s*=(?!=)[^;]*;',body)
            if write and re.search(r'\?\s*[;,)}]',body[write.end():]):
                return ['The cursor changes before a fallible read. Check that a truncated frame leaves it unchanged.']
    return []


def edits(obj):
    if isinstance(obj.get('replacement'),str):yield obj['replacement']
    if isinstance(obj.get('patches'),list):
        for patch in obj['patches']:
            if isinstance(patch,dict) and isinstance(patch.get('replace'),str):yield patch['replace']


def review(brief,text):
    try:obj=json.loads(text)
    except (ValueError,RecursionError):return []
    if not isinstance(obj,dict) or obj.get('verdict')!='FAIL':return []
    original=re.search(r'```(?:ts|typescript)\s*\n(.*?)```',brief,re.S)
    if not original:return []
    domain=brief[:original.start()].lower()
    old=re.sub(r'\s+','',original[1])
    notes=[]
    for change in edits(obj):
        expr=re.sub(r'\s+','',change)
        if ('Math.floor(' in old and 'Math.floor(' in expr and
            re.search(r'[\+\-](?:[0-9]+(?:\.\d+)?[eE]-[1-9]\d*|Number\.EPSILON|0\.0{4,}[1-9]\d*)',expr)
            and not re.search(r'epsilon|tolerance|approximately',domain)):
            notes.append('An epsilon before flooring can change the bucket just below a boundary. Test nearby representable values.')
        if not re.search(r'\b(?:finite|positive)\b',domain):continue
        if re.search(r'\b(?:throw|if)\b',original[1]):continue
        before=old.split('=>')[-1].rstrip(';')
        if not before or ('return'+before) not in expr:continue
        if (('finite' in domain and 'isFinite(' in expr) or
                ('positive' in domain and re.search(r'\bif\(\w+<=0\)',expr))):
            notes.append('The calculation is unchanged. Verify the blocker with an example inside the stated input domain.')
    return list(dict.fromkeys(notes))


def extra(brief,text,kind):
    if kind in ('rust','wasm32'):
        block=file_block(text)
        return early_commit(block[1]) if block and block[0]=='rust' else []
    if kind in ('review','replacement'):return review(brief,text)
    return []


def inspect(brief,text,kind):
    return compile_checks(text,kind,brief)+extra(brief,text,kind)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=['review','replacement','html','svelte','ts','rust','wasm32'])
    p.add_argument('--brief',type=Path,required=True)
    args=p.parse_args()
    issues=inspect(args.brief.read_text(),sys.stdin.read(),args.kind)
    print(json.dumps(dict(advisory_only=True,issues=issues)))
    raise SystemExit(1 if issues else 0)
