"""Require submitted Rust tests to reach the public operations named in each RL brief.

The upload task also uses its stricter external HTTP oracle. The remaining tasks have
open signatures. Collect execution evidence without guessing their argument types.
"""
import re
import secrets


def executable(source):
    """Blank comments and literals while preserving offsets, including nested block comments."""
    masked = list(source)
    start_token = re.compile(r'//|/\*|(?:br|cr|r)(?P<hash>#{0,255})"|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\\\'])\'',re.S)
    index = 0
    while (m := start_token.search(source,index)) is not None:
        index = m.end()
        if m[0] == '//':
            index = source.find('\n',index)
            if index == -1:
                index = len(source)
        elif m[0] == '/*':
            depth = 1
            for delim in re.finditer(r'/\*|\*/',source[index:]):
                depth += 1 if delim[0]=='/*' else -1
                if not depth:
                    index += delim.end()
                    break
            else:
                index = len(source)
        elif m['hash'] is not None:
            end = '"'+m['hash']
            at = source.find(end,index)
            index = len(source) if at<0 else at+len(end)
        masked[m.start():index] = ' ' * (index-m.start())
    return ''.join(masked)


def instrument(code, task):
    """Return source, expected runtime markers and a public diagnostic if the task is incomplete."""
    match = re.fullmatch(r'rlvr3_rs_([0-9]{2})_(axum_sem|jwt12|argon2_garde|tokio_tsrs)',task.get('id',''))
    if not match:
        return code,{},None
    kind = match[2]
    clean = executable(code)
    boundary = re.search(r'#\s*\[\s*(?:cfg\s*\(\s*test\s*\)|(?:tokio\s*::\s*)?test\b)',clean)
    if not boundary or not re.search(r'\b(?:assert|assert_eq|assert_ne)\s*!',clean[boundary.start():]):
        return code,{},'Include a test of the requested production behavior with an assertion.'
    prod = clean[:boundary.start()]
    for req in task['required_substrings']:
        if req.startswith('/'):
            if not re.search(r'\.\s*route\s*\(',prod):
                return code,{},'Register the requested Axum route in production.'
            continue
        scope = clean if req=='Config::default' else prod
        if not re.search(r'\b'+re.escape(req).replace('::',r'\s*::\s*')+r'\b',scope):
            return code,{},'Use the required API in executable code: '+req
    functions = list(re.finditer(r'\bfn\s+(\w+)\b[^;{}]*\{',prod))
    if kind=='axum_sem':
        points = []
        for fn in functions:
            depth = 1
            for symbol in re.finditer(r'[{}]|\btry_acquire_owned\s*\(',prod[fn.end():]):
                if symbol[0].startswith('try_acquire_owned'):
                    points.append(fn.end())
                    break
                depth += 1 if symbol[0]=='{' else -1
                if depth == 0:
                    break
        targets = {'upload permit acquisition':points}
    else:
        names = re.findall(r'\b\w+_v4r_[0-9]{2}\b',task['prompt'])
        if len(names)!=(2 if kind=='jwt12' else 1):
            raise ValueError('Unrecognized public Rust contract')
        targets = {name:[fn.end() for fn in functions if fn[1]==name] for name in names}
    markers = {}
    edits = []
    for name, offsets in targets.items():
        if not offsets:
            return code,{},'Missing requested production function: '+name
        marker = 'V4_EXEC_'+secrets.token_hex(16)
        markers[marker] = name
        for offset in offsets:
            edits.append((offset,'::std::eprintln!("'+marker+'");'))
    for offset, statement in sorted(edits,reverse=True):
        code = code[:offset]+statement+code[offset:]
    return code,markers,None



def missing_operations(markers,output,external):
    """Count hits in the candidate's passing tests only, excluding the injected oracle."""
    passed=set(re.findall(r'^test ([^ \n]+) \.\.\. ok$',output,re.M))
    sections=re.split(r'^---- ([^ \n]+) stdout ----$',output,flags=re.M)
    observed='\n'.join(body for name,body in zip(sections[1::2],sections[2::2],strict=True)
                       if name!=external and name in passed)
    return [name for marker,name in markers.items() if marker not in observed]
