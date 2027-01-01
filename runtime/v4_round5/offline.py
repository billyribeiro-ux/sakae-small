"""Adapt explicit HTML responses to the local Three.js import map and preloaded GSAP.

Run on a single fenced response via stdin with --three-global-gsap only when the
host supplies those dependencies. Unknown scripts and mixed asset maps are left
alone. Always validate the resulting document in an isolated browser before use.
"""
from html.parser import HTMLParser
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys


class Scripts(HTMLParser):
    def __init__(self,source):
        super().__init__(convert_charrefs=False)
        self.source=source
        self.lines=[0]+[m.end() for m in re.finditer('\n',source)]
        self.blocks=[]
        self.opened=None

    def at_position(self):
        line,ch=self.getpos()
        return self.lines[line-1]+ch

    def handle_starttag(self,tag,attrs):
        if tag!='script':return
        if self.opened or len(attrs)!=1 or attrs[0] not in [('type','module'),('type','importmap')]:
            raise ValueError('unrecognized script')
        self.opened=(attrs[0][1],self.at_position(),self.at_position()+len(self.get_starttag_text()))

    def handle_endtag(self,tag):
        if tag!='script':return
        if not self.opened or self.source[self.at_position():self.at_position()+9].lower()!='</script>':
            raise ValueError('ambiguous script')
        self.blocks.append((*self.opened,self.at_position()))
        self.opened=None


def distinct(pairs):
    if len(dict(pairs))!=len(pairs):raise ValueError('ambiguous map')
    return dict(pairs)


def localize(response):
    """Return the original unchanged when a single, unambiguous adaptation is unavailable."""
    if len(response)>1_000_000:return response
    m=re.fullmatch(r'(\s*```html[ \t]*\r?\n)(.*?)(\r?\n```\s*)',response,re.S)
    if not m or '```' in m[2]:return response
    source=m[2]
    scan=Scripts(source)
    try:
        scan.feed(source)
        scan.close()
        if scan.opened or [s[0] for s in scan.blocks]!=['importmap','module']:return response
        (_,start,left,right),(_,_,a,b)=scan.blocks
        mapping=json.loads(source[left:right],object_pairs_hook=distinct)
        if not isinstance(mapping,dict) or set(mapping)!={'imports'}:return response
        libs=mapping['imports']
        if not isinstance(libs,dict) or not libs or not set(libs)<={'three','gsap'}:return response
        if not all(isinstance(v,str) and v.startswith(('https://','http://','//')) for v in libs.values()):return response
        result=subprocess.run(['node',Path(__file__).with_name('imports.cjs')],input=source[a:b],
                              text=True,timeout=6,check=True,capture_output=True)
        script=json.loads(result.stdout)
        if not isinstance(script,str):return response
        return m[1]+source[:start]+source[right+9:a]+script+source[b:]+m[3]
    except (ValueError,RecursionError,subprocess.SubprocessError,OSError):
        return response


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--three-global-gsap',action='store_true',required=True)
    parser.parse_args()
    sys.stdout.write(localize(sys.stdin.read()))
