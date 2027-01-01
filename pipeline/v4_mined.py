"""Derive minimal break/fix pairs from existing supervised targets using real diagnostics.

Discovery executes developer-authored unit tests offline. Inclusion requires a
passing original and an observable regression in the changed implementation.
"""
from pathlib import Path
import re, json, tempfile, shutil, subprocess, hashlib, collections
from v4_quality import ROOT, normalized, fingerprint
from v4_diversity import F, answer, user, fence

SRC=ROOT/'data/sakae_mini_v3_google_clean/sft_train.jsonl'
INDEX=ROOT/'pipeline/v4_mined_index.json'
def sources():
    for row in map(json.loads,SRC.open()):
        text=row['messages'][-1].get('content') or ''
        for lang in ['rust','svelte']:
            blocks=re.findall(F+lang+r'\s*\n(.*?)'+F,text,re.S)
            if len(blocks)!=1:continue
            code=blocks[0].strip()
            if not 180<len(code)<=5400 or F in code or '<think>' in code:continue
            yield row['id'],lang,code

def defects(lang,code):
    if lang=='rust':
        body=re.split(r'#\[(?:cfg\(test\)|tokio::test|test)\]',code,maxsplit=1)[0]
        if (len(body)==len(code) or 'wasm_bindgen' in code or '#![forbid(unsafe_code)]' not in code
            or re.search(r'(std::(?:fs|process|env|net)|tokio::(?:fs|process|net)|include!|include_str!|env!|unsafe\s*\{|ts\(export)',code)):return
        # Only mutate predicates in the implementation, never in tests.
        for a,b in [(' == ',' != '),(' != ',' == '),(' >= ',' < '),(' <= ',' > '),
                    (' < ',' >= '),(' > ',' <= '),('.is_some()', '.is_none()'),('.is_none()', '.is_some()'),
                    (' && ',' || '),(' || ',' && '),('.is_empty()', '.is_empty() == false')]:
            for m in re.finditer(re.escape(a),body):
                line=body[:m.start()].split('\n')[-1]
                if ('//' in line or '"' in line or 'while' in line or 'loop {' in body or 'while ' in body):continue
                yield a.strip()+' → '+b.strip(),code[:m.start()]+b+code[m.end():]
    else:
        # Candidates must fail Svelte diagnostics after a single localized change.
        for label,pat,new in [
          ('snapshot tracking',r'untrack\(\(\)\s*=>\s*([\w.]+)\)',r'\1'),
          ('reactive assignment',r'\$state\(([^)\n]{1,60})\)',r'\1'),
          ('derived value',r'\$derived\(([^)\n]{1,70})\)',r'\1'),
          ('unlabeled control',r'\saria-label="[^"]+"',''),
          ('lost keyboard semantics',r'<button([^>]*?)>([^<]{0,60})</button>',r'<div\1>\2</div>'),
          ('image alternative',r' alt="[^"]*"',''),
          ('focus order',r'tabindex="-1"','tabindex="1"'),
          ('event migration',r' onclick=',r' on:click='),
          ('missing explicit label',r' for=\{[^}]+\}',r''),
          ('motion lifecycle',r'\$effect\(\(\) => \{',r'$: {'),
          ('unbalanced tag',r'</svg>',r'</div>')]:
            changed=re.sub(pat,new,code,count=1)
            if changed!=code:yield label,changed

def sig(text):
    return hashlib.sha256(text.encode()).hexdigest()
def candidates():
    out={}
    reserved={normalized(code.strip()) for row in map(json.loads,(SRC.parent/'sft_valid.jsonl').open())
              for m in row['messages'] if m['role']=='assistant'
              for code in re.findall(F+r'(?:rust|svelte)\s*\n(.*?)'+F,m.get('content') or '',re.S)}
    for rid,lang,code in sources():
        if normalized(code) in reserved:continue
        for label,bad in defects(lang,code):
            out[sig(rid+'\n'+bad)]=(rid,lang,code,bad,label)
    return out

def components(items):
    from v4_exhaustive_e2e_audit import _SVELTE_BATCH_NODE_SCRIPT
    pairs=[[k,value] for k,r in items.items() for k,value in [(k+'g',r[2]),(k+'b',r[3])]]
    diagnostics={}
    for start in range(0,len(pairs),400):
        doc=json.loads(subprocess.check_output(['node','-e',_SVELTE_BATCH_NODE_SCRIPT],cwd=ROOT/'toolchains/v4/web',
              text=True,input=json.dumps(pairs[start:start+400]),timeout=90))
        for w in doc['warnings']:diagnostics[w['id']]=','.join(w['warnings'])
        for e in doc['errors']:diagnostics[e['id']]=e['msg'].splitlines()[0][:110]
    return {k:diagnostics[k+'b'] for k in items if k+'g' not in diagnostics and k+'b' in diagnostics}

def rust(items):
    import v4_apex_compiler_gate as gate
    import sakae_bench_200_grader as bench
    results={}
    def batch(keys):
        if not keys:return
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/'src').mkdir()
            for f in ('Cargo.toml','Cargo.lock'):shutil.copyfile(bench.RUST_CANON/f,root/f)
            with (root/'Cargo.toml').open('a') as f:f.write('\n[lib]\nname="sakae_mined"\n')
            decls=[]
            for i,k in enumerate(keys):
                for prefix,body in zip(['ok','bug'],items[k][2:4]):
                    name=prefix+str(i)
                    decls.append('pub mod '+name+';')
                    (root/'src'/f'{name}.rs').write_text(body)
            (root/'src/lib.rs').write_text('#![forbid(unsafe_code)]\n'+'\n'.join(decls))
            env=bench._rust_env()
            env['CARGO_TARGET_DIR']=str(bench.RUST_CANON/'target')
            p=subprocess.run(['cargo','test','--locked','--offline','--lib','--','--test-threads=3'],
                cwd=root,capture_output=True,text=True,env=env,timeout=240)
            if 'test result:' not in p.stdout:
                indices={int(z) for z in re.findall(r'--> src/(?:ok|bug)(\d+)\.rs:',p.stderr)}
                if not indices:raise RuntimeError(p.stderr[-1200:])
                print('Excluded modules with build diagnostics',len(indices),flush=True)
                return batch([k for i,k in enumerate(keys) if i not in indices])
            for i,k in enumerate(keys):
                gold=re.findall(r'^test ok'+str(i)+r'::(.+?) \.\.\. (\w+)',p.stdout,re.M)
                bad=re.findall(r'^test bug'+str(i)+r'::(.+?) \.\.\. FAILED',p.stdout,re.M)
                if not gold or any(x!='ok' for _,x in gold) or not bad:continue
                if any(n not in dict(gold) for n in bad):continue
                results[k]=sorted(bad)[0]
    keys=[k for k,r in items.items() if not gate.check_rust_static(r[2])]
    for i in range(0,len(keys),75):
        batch(keys[i:i+75])
        print(i,len(keys),len(results),'Rust defects detected',flush=True)
    return results

def harvest():
    pool=candidates()
    keep={}
    for lang,driver in [('svelte',components),('rust',rust)]:
        subset={k:r for k,r in pool.items() if r[1]==lang}
        records=driver(subset)
        # Interleave mutations and original source families. Reject ID-only copies.
        seen=set()
        tally=collections.Counter()
        while records:
            key=min(records,key=lambda k:(tally[pool[k][4]],k))
            diagnostic=records.pop(key)
            rid,_,good,bad,label=pool[key]
            if normalized(good) in seen:continue
            seen.add(normalized(good))
            keep[key]=dict(source=rid,lang=lang,label=label,diagnostic=diagnostic,sha256=sig(good))
            tally[label]+=1
        print(lang,len(seen),tally,flush=True)
    select(keep)

def select(records):
    published={}
    valid=candidates()
    for lang,count in [('rust',160),('svelte',320)]:
        options={k:r for k,r in records.items() if k in valid and r['lang']==lang and not r['diagnostic'].startswith(
            ("'return' outside", 'Unexpected token', chr(96)+'</div>', 'Expected a valid', 'css_unused_selector'))}
        # Prefer distinct families before taking a second mutation from the same series.
        def family(record):
            return re.sub(r'(_[0-9]+)+.*$', '', record['source'].split('_v1_2_')[-1].split('_v1_rs24_')[-1])
        groups,labels=collections.Counter(),collections.Counter()
        for _ in range(count):
            key=min(options,key=lambda k:(groups[family(options[k])],labels[options[k]['label']],k))
            entry=options.pop(key)
            groups[family(entry)]+=1
            labels[entry['label']]+=1
            published[key]=entry
    INDEX.write_text(json.dumps(published,indent=2)+chr(10))

def verify():
    from v4_quality import fingerprint
    index=json.loads(INDEX.read_text())
    pool=candidates()
    measured={}
    for lang,runner in [('svelte',components),('rust',rust)]:
        tasks={k:pool[k] for k,v in index.items() if v['lang']==lang}
        found=runner(tasks)
        if found!={k:index[k]['diagnostic'] for k in tasks}:
            raise ValueError('Mined diagnostics changed '+lang+' '+str(len(found)))
        measured[lang]=len(found)
    measured.update(passed=True,source=fingerprint(SRC),index=fingerprint(INDEX))
    (ROOT/'reports/v4_mined.json').write_text(json.dumps(measured,indent=2)+chr(10))

REPRO=INDEX.with_name('v4_mined_sources.json')

def replay_sources():
    # The training bundle contains only the indexed V4 examples. Recreate
    # each failing variant from the original mutation rule and source digest.
    index=json.loads(INDEX.read_text())
    selected=json.loads(REPRO.read_text())
    if set(selected)!=set(index):raise ValueError('Incomplete set of V4 diagnostic cases')
    pool={}
    for key,record in index.items():
        rid,lang,good=record['source'],record['lang'],selected[key]
        if sig(good)!=record['sha256']:raise ValueError('Changed V4 diagnostic source')
        matches=[(label,bad) for label,bad in defects(lang,good)
                 if label==record['label'] and sig(rid+'\n'+bad)==key]
        if len(matches)!=1:raise ValueError('Invalid diagnostic mutation '+key)
        label,bad=matches[0]
        pool[key]=(rid,lang,good,bad,label)
    return pool

def export_sources():
    pool=candidates()
    index=json.loads(INDEX.read_text())
    selected={k:pool[k][2] for k in index}
    if any(sig(code)!=index[k]['sha256'] for k,code in selected.items()):
        raise ValueError('Indexed source changed')
    REPRO.write_text(json.dumps(selected,sort_keys=True,ensure_ascii=False,indent=2)+'\n')
    if replay_sources()!={k:pool[k] for k in index}:raise ValueError('Diagnostic replay differs')

def pairs():
    pool=replay_sources() if REPRO.is_file() else candidates()
    for k,record in json.loads(INDEX.read_text()).items():
        rid,lang,good,bad,label=pool[k]
        if (sig(good)!=record['sha256'] or rid!=record['source'] or label!=record['label'] or lang!=record['lang']):
            raise ValueError('Source drift '+rid)
        note=record['diagnostic']
        issue=f'The Rust test {note} fails. Keep every test unchanged.' if lang=='rust' else f'Svelte 5.64 reports {note}. Preserve the component interface.'
        q=issue+' Fix the implementation and return the complete file. Avoid unrelated edits.\n'+fence(lang,bad)
        why='Reproduce the diagnostic and make a local correction without changing the public contract.'
        yield dict(id='dpo_mined_'+k[:16],category='rust_2024_canon' if lang=='rust' else 'svelte5_sk37_canon',
                   prompt_messages=[user(q)],chosen=answer(fence(lang,good),why),rejected=answer(fence(lang,bad),why))
if __name__=='__main__':
    import sys
    if '--export-sources' in sys.argv:export_sources()
    elif '--harvest' in sys.argv:harvest()
    else:verify()
