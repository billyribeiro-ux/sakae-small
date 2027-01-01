"""Optional offline diagnostics. Only the public request and proposed file are inputs."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v4_local'))
from contract import check as original
from precheck import file_block


def integer_edges(source):
    # These are review hints. Static text alone cannot prove a panic is reachable.
    source=re.sub(r'//[^\n]*|/\*.*?\*/|"(?:[^"\\]|\\.)*"',' ',source,flags=re.S)
    hints=[]
    if re.search(r'\.\s*abs\s*\(\s*\)\s*as\s+u(?:8|16|32|64|128|size)\b',source):
        hints.append('Check the signed minimum before taking abs. Use unsigned_abs for an unsigned magnitude.')
    if re.search(r'\.len\s*\(\s*\)\s*\+\s*[\w.]+(?:\s+as\s+usize)?\s*-\s*1\s*\)\s*/',source):
        hints.append('The ceiling division numerator can overflow usize on wasm32. Check zero, huge divisors and div_ceil.')
    return hints


def check(text,contract,brief):
    issues=original(text,contract,brief)
    block=file_block(text)
    if contract in ('rust','wasm32') and block and block[0]=='rust':
        issues.extend(integer_edges(block[1]))
    return issues


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('contract',choices=['review','replacement','html','svelte','ts','rust','wasm32'])
    p.add_argument('--brief',type=Path,required=True)
    a=p.parse_args()
    issues=check(sys.stdin.read(),a.contract,a.brief.read_text())
    print(json.dumps(dict(advisory_only=True,issues=issues)))
    raise SystemExit(1 if issues else 0)
