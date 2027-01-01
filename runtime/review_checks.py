"""Independent, advisory code checks. Never execute a submitted file or infer PASS from silence."""
from pathlib import Path
from functools import lru_cache
import json,re,subprocess
WEB=Path(__file__).resolve().parents[1]/'toolchains/v4/web'
SVELTE="""const {compile}=require('svelte/compiler')
const source=require('fs').readFileSync(0,'utf8')
const item=w=>({code:w.code,line:w.start?.line||1,message:w.message.split('\\n')[0]})
try {
 const {warnings}=compile(source,{generate:'client',runes:true,experimental:{async:true}})
 process.stdout.write(JSON.stringify(warnings.map(item)))
} catch(e) {if(!e.code)throw e;process.stdout.write(JSON.stringify([item(e)]))}"""

@lru_cache(maxsize=512)
def compile_component(src):
    result=subprocess.run(['node','-e',SVELTE],input=src,text=True,capture_output=True,cwd=WEB,timeout=15,check=True)
    return json.loads(result.stdout)

def signals(code):
    notes=[]
    def add(name,line,reason):
        notes.append(dict(code=name,line=line,message=reason))
    def flag(pattern,name,reason,source=None):
        m=re.search(pattern,code if source is None else source,re.M)
        if m:add(name,code.count('\n',0,m.start())+1,reason)
    if re.search(r'<script\b|<svelte:|<style\b|\{#(?:each|if)\b',code):
        notes.extend(compile_component(code))
    # These checks use only local source, without file names or PR titles.
    if re.search(r'(?:\bfn\s+\w+|^use \w+::|impl \w+)',code,re.M):
        prod=re.split(r'#\[\s*(?:cfg\s*\(test\)|(?:tokio::)?test)\s*\]',code)[0]
        flag(r'\.(?:unwrap|expect)\s*\(', 'rust-panic','Check a production panic path and return a typed error.',prod)
        flag(r'\.route\s*\(\s*"/[^"]*(?:/:|/\*|(?<=/):|(?<=/)\*)\w+', 'route-capture','Use Axum 0.8 brace captures and verify router construction.',prod)
        flag(r'(?<![:\w])axum::(?:get|post|put|delete|patch)\s*\(', 'routing-path','Check the method import against axum::routing.',prod)
        flag(r'(?:std::)?env::(?:set_var|remove_var)\s*\(', 'environment-mutation','Avoid process-wide environment mutation in Rust 2024.',prod)
        flag(r'\.danger_accept_invalid_certs\s*\(\s*true', 'tls-check','Review disabled certificate validation.',prod)
        if 'DashMap' in prod or 'Mutex' in prod:
            for guard in re.finditer(r'let\s+(?:mut\s+)?(\w+)\s*=\s*[^;\n]*?\.(?:lock|get_mut|get|entry)\([^;]*?;',prod):
                name=guard.group(1)
                part=prod[guard.end():].split('\n}',1)[0]
                if re.search(r'\.(?:clone|copied|cloned|to_owned)\(',guard.group()):continue
                if '.await' in part:
                    before,after=part.split('.await',1)
                    if (not re.search(r'\bdrop\(\s*'+re.escape(name)+r'\s*\)',before) and
                        re.search(r'\b'+re.escape(name)+r'\b',after)):
                        add('guard-across-await',code.count('\n',0,guard.start())+1,'Check a borrowed entry or lock guard still used after suspension.')
        flag(r'(?:query(?:_as|_scalar)?|execute)\s*\(\s*&?format!\s*\(\s*"(?:SELECT|INSERT|UPDATE|DELETE)', 'formatted-query','Verify bound parameters for dynamic queries.',prod)
    if re.search(r'\b(?:page|browser|locator|context)\.',code):
        flag(r'^\s*expect\([^\n]+\)\.(?:not\.)?to(?:BeVisible|HaveText|HaveCount|HaveURL|ContainText|BeEnabled|HaveValue)\s*\(', 'missing-await','Await the web-first assertion before ending the test.')
        flag(r'\.waitForTimeout\s*\(\s*\d+\s*\)', 'fixed-sleep','Replace a fixed sleep with a retrying condition.')
        flag(r'\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}', 'swallowed-test','An empty catch can convert a failed test into success.')
        flag(r'\.on\(\s*[\'"]pageerror[\'"]\s*,\s*(?:async\s*)?\([^)]*\)\s*=>\s*\{\s*\}', 'ignored-page-error','Collect browser failures and fail the check.')
        flag(r'\.toBeTruthy\(\s*\)', 'non-specific-assertion','Inspect the actual condition and use a retrying locator assertion.' if '.isVisible(' in code else 'Confirm the assertion tests the intended postcondition.',
             code if '.isVisible(' in code else '')
        nav=re.search(r'await\s+\w+\.(?:goto|click)\s*\(',code)
        listener=re.search(r'\.waitFor(?:Response|Request|Event)\s*\(',code)
        if nav and listener and nav.start()<listener.start() and 'Promise.all' not in code and not re.search(r'\.(?:click|goto)\s*\(',code[listener.end():]):
            add('late-wait',code.count('\n',0,listener.start())+1,'Check that the event observer is armed before its trigger.')
    if '$effect(' in code or 'onMount(' in code:
        for token,cleanup in [('setInterval','clearInterval'),('requestAnimationFrame','cancelAnimationFrame'),('addEventListener','removeEventListener')]:
            if cleanup in code or (token=='addEventListener' and 'signal' in code):continue
            flag(r'\b'+token+r'\s*\(', 'lifecycle-'+token, 'Verify disposal on component unmount.')
    if re.search(r'\b(?:db|tx)\.',code):
        flag(r'\b(?:db|tx)\.(?:delete|update)\([^;]+?(?=;|$)' if '.where(' not in code else r'(?!)',
             'unbounded-write','Verify authorization and row scope before a bulk mutation.')
        flag(r'\b(?:db|tx)\.select\s*\(\s*\)\s*\.from\(\w+\)[^;\n]*\.limit\(\s*1\s*\)' if '.where(' not in code else r'(?!)',
             'arbitrary-first-row','Confirm the query scopes the first row to the requested resource.')
    if 'redirect(' in code:
        flag(r'redirect\(\s*30[12378]\s*,\s*(?:url\.searchParams\.get|request\.)','redirect-target','Check the target origin before navigation.')
    return notes

