"""Resolve offline Three.js and GSAP in a single trusted host configuration.

Apply only when the viewer injects the pinned three module and global gsap.
Never fetch an asset. This is an opt-in source transformation, not a sandbox.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'v4_round5'))
from offline import Scripts, distinct


def localize(response):
    if len(response)>1_000_000:return response
    match=re.fullmatch(r'(\s*```html[ \t]*\r?\n)(.*?)(\r?\n```\s*)',response,re.S)
    if not match or '```' in match[2]:return response
    source=match[2]
    parser=Scripts(source)
    try:
        parser.feed(source)
        parser.close()
        shape=[part[0] for part in parser.blocks]
        if parser.opened or shape not in (['module'],['importmap','module']):return response
        _,_,left,right=parser.blocks[-1]
        imports={}
        before=source[:left]
        if len(shape)==2:
            _,start,a,b=parser.blocks[0]
            doc=json.loads(source[a:b],object_pairs_hook=distinct)
            if not isinstance(doc,dict) or set(doc)!={'imports'} or not isinstance(doc['imports'],dict):return response
            imports=doc['imports']
            before=source[:start]+source[b+9:left]
        result=subprocess.run(['node',Path(__file__).with_name('modules.cjs')],
                              input=json.dumps(dict(source=source[left:right],imports=imports)),
                              timeout=6,text=True,capture_output=True,check=True)
        script=json.loads(result.stdout)
        if not isinstance(script,str):return response
        return match[1]+before+script+source[right:]+match[3]
    except (ValueError,RecursionError,subprocess.SubprocessError,OSError):
        return response


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--three-global-gsap',required=True,action='store_true')
    cli.parse_args()
    sys.stdout.write(localize(sys.stdin.read()))
