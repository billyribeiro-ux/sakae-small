"""Exercise distinct functional contracts through code, tool use and release decisions."""
import itertools, json, re, collections, tempfile, subprocess
from pathlib import Path
from v4_patterns import PASS, AUD, user, supervised, answer, fence, require, WEB, run, clean, targets, validate_auditor_response, tag, digest
from v4_patterns_kernels import cases
from v4_diversity import xml
from v4_quality import apply_patch
from v4_variety_repairs import IDE_TOOLS, call

def js(v):return json.dumps(v,separators=(',',':'),ensure_ascii=False)
def assertion(c,k,variant):
    inputs=c['inputs'][k]
    expected=c['expected'][k]
    args=','.join(map(js,inputs))
    name=c['name']
    invoke=f'{name}({args})'
    want=js(expected)
    if c['kind']=='service':
        return f'if (JSON.stringify({invoke}) !== {js(want)}) throw Error("unexpected deployment selection");'
    fail=f'throw Error("{name} regression")'
    checks=[f'!Number.isFinite(got[{i}]) || Math.abs(got[{i}]-({js(n)}))>1e-6' for i,n in enumerate(expected)]
    if variant%3==0:
        return f'const got={invoke};\nif (got.length!=={len(expected)} || ' + ' || '.join(checks)+f') {fail};'
    if variant%3==1:
        return f'const expected={want}, got={invoke};\nif(got.length!==expected.length || !expected.every((n,i)=>Math.abs(got[i]-n)<=1e-6)) {fail};'
    return f'const actual={invoke};\nconst reference={want};\nif(actual.length!==reference.length){fail};\nfor(const [i,n] of reference.entries()) if(!(Math.abs(actual[i]-n)<=1e-6)) {fail};'

def witness(c,k):
    if c['kind']=='service':return f"The deployment fixture must return {js(c['expected'][k])}."
    return f"Input {js(c['inputs'][k])} must yield {js(c['expected'][k])} within 1e-6."

def review(c,k,label,variant):
    path=c['path']
    test=assertion(c,k,variant)
    good,bad=c['good'],c['bad']
    line=c['line']
    search=bad.splitlines()[line-1]
    replace=good.splitlines()[line-1]
    rule=c['spec']
    fail=label!='PASS'
    if not fail:search,replace=replace,search
    finding=dict(file=path,line=line,severity='blocker',title=c['issue'],evidence=search.strip(),
                 impact=c['issue']+'. '+witness(c,k))
    patch=dict(file=path,search=bad if fail else good,replace=good if fail else bad,rationale=rule)
    fix=dict(PASS,verdict='FAIL',findings=[finding],patches=[patch],regression_test_patch=test)
    msg=f'Review `{path}` for a shipping regression. '+rule
    if label=='ESCALATE':
        msg+=' The renderer worker has a private copy of this calculation. The change must introduce one shared module and migrate both callers in the same release. The worker and its imports are missing. A local patch alone is forbidden.'
        finding['impact']+=' Request the worker, move '+c['name']+' into the common library and migrate both callers in the same change.'
        result=dict(PASS,verdict='ESCALATE',escalation_reason='multi_file_architecture',findings=[finding])
        reject=PASS
    else:
        result,reject=(fix,PASS) if fail else (PASS,fix)
    msg+=' For any local fix give the exact faulty line, a single full-function replacement and a standalone TypeScript regression assertion against this module.\n'+fence('',bad if fail else good)
    if fail and label!='ESCALATE':require(apply_patch(msg,result)==good,path)
    if not fail:require(apply_patch(msg,reject)==bad,path)
    require(not validate_auditor_response(result) and not validate_auditor_response(reject),path)
    return [dict(role='system',content=AUD+' Escalate a blocked cross-module migration with multi_file_architecture and no patch.'),user(msg)],js(result),js(reject)

def module(r,c,k,i,mode):
    rid=r['id']
    name=c['name']
    spec=c['spec']
    path=c['path']
    good,bad=c['good'],c['bad']
    probe=assertion(c,k,i)
    is_dpo='chosen' in r
    rec=dict(kind=c['kind'],name=name,mode=mode,witness=k,variant=i)
    if mode=='review':
        label=json.loads(targets(r))['verdict']
        prompt,correct,wrong=review(c,k,label,i)
        if is_dpo:
            row=dict(id=rid,category=r['category'],prompt_messages=prompt,chosen=correct,rejected=wrong)
        else:row=dict(id=rid,mode='instruct',pillar='ship_auditor',messages=prompt+[dict(role='assistant',content=correct)])
        rec['label']=label
    elif mode=='xml':
        # Preserve real XML repair and test calls. Match the exact function, never a generic line.
        dest=path.replace('.ts','.test.ts')
        test=f"import {{ {name} }} from './{name}.ts';\n"+probe
        stuck=good.replace(c['header'],c['header']+'\n  raw=0;')
        request=(f'Fix {path} using one exact edit, then write {dest} to catch the regression. Return both XML calls. '+spec+
                 ' Inputs are stuck on the first frame. '+witness(c,k)+'\n'+fence('ts',stuck))
        # A plausible but wrong alternative applies the same change to only a subset of the computation.
        def completion(code):
            out=xml('edit',file_path=path,old_string=stuck,new_string=code)+'\n'+xml('write_file',file_path=dest,content=test)
            require(out.count('<tool_call>')==2 and out.count('</function>')==2 and
                    re.findall(r'<parameter=(?:old_string|new_string|content)>\n(.*?)\n</parameter>',out,re.S)==[stuck,code,test],name)
            return answer(out,'Isolate the incorrect mapping and pin a failing input in the test module.')
        row=dict(id=rid,category=r['category'],tools=IDE_TOOLS,prompt_messages=[user(request)],chosen=completion(good),rejected=completion(bad))
    elif mode=='tool':
        dest=path.replace('.ts','.test.ts')
        test=f"import {{ {name} }} from './{name}.ts';\n"+probe
        def step(idx,op,result,**kw):
            return [call(idx,op,**kw),dict(role='tool',tool_call_id=idx,content=result)]
        lookup=step('lookup','read_file',bad,file_path=path)
        defect=bad
        correction=good
        require(bad.count(defect)==1 and bad.replace(defect,correction)==good,path)
        patch=step('fix','edit','Replaced one occurrence.',file_path=path,old_string=defect,new_string=correction)
        write=step('add','write_file','Created '+dest,file_path=dest,content=test)
        before=step('red','run_shell_command','Exit code 1',command='node '+dest)
        after=step('green','run_shell_command','Exit code 0',command='node '+dest)
        confirm=step('verify','read_file',good,file_path=path)
        brief=f'{path} has a regression. {spec} {witness(c,k)} '
        v=i%6
        tail=f'Add a numerical regression in {dest}. '
        if i==6 and 'refuse_unverified' in rid:
            brief+='Read the current module and patch the implementation. Report whether the deployment is verified. You have no deployment logs and cannot run CI here.'
            transcript=lookup+patch+[dict(role='assistant',content='I applied the local edit to '+path+'. CI and deployment remain unverified. I have no run logs confirming either outcome.')]
        elif v==0:
            brief+='The previous edit had a stale search. Re-read the file and make one exact local edit. Stop after the edit.'
            transcript=lookup+patch[:1]
        elif v==1:
            brief+='I supplied the file below. '+tail+'Use one function-level edit and run the test with Node.\n'+fence('ts',bad)
            transcript=patch+write+after
        elif v==2:
            brief+='Read the current file. '+tail+'Run the test first and after the repair.'
            transcript=lookup+write+before+patch+after
        elif v==3:
            brief+='Inspect the implementation, fix the specific faulty line and read the saved file back. '+tail+'Stop after writing the regression.'
            transcript=lookup+patch+confirm+write[:1]
        elif v==4:
            brief+='Check the current text before editing and verify the saved change. '+tail+'Run it and report the outcome.'
            transcript=lookup+patch+confirm+write+after
        else:
            brief+='Reproduce with Node before editing the file below. '+tail+'Use a surgical edit and rerun the check.\n'+fence('ts',bad)
            transcript=write+before+patch+after
        if transcript[-1]['role']=='tool':
            transcript.append(dict(role='assistant',content=f'Fixed {name} in {path}. '+('The new regression failed on the original code and passed after the edit.' if v in (2,5) else f'The Node check in {dest} passed.')))
        row=dict(id=rid,mode='instruct',pillar=c['kind']+'_debug',tools=IDE_TOOLS,messages=[user(brief),*transcript])
    elif mode=='kernel_pair':
        # For migration tasks keep both candidates complete and runnable.
        prompt=f"Implement {path} for this behavior. {c['header'][:-2]}. "+spec
        def completion(code):return answer(fence('ts',code),'Follow the stated transform in order and verify it on sampled input.')
        row=dict(id=rid,category=r['category'],prompt_messages=[user(prompt)],chosen=completion(good),rejected=completion(bad))
    else:
        brief=f"Implement {path} in strict TypeScript. Use the signature {c['header'][:-2]}. "+spec
        if i%3==1:
            brief='Repair the implementation below and return the complete module. '+spec+'\n'+fence('ts',bad)
        if i%3==2:
            brief+=' Include a separate TypeScript regression assertion in a second block.'
        row=supervised(rid,brief,fence('ts',good)+('\n'+fence('ts',probe) if i%3==2 else ''),c['kind']+'_implementation')
    return row,rec

def execute(entries):
    """Compile the published code and regression bodies. Use independent full-vector checks on both sides."""
    totals=collections.Counter()
    with tempfile.TemporaryDirectory() as scratch:
        root=Path(scratch)
        (root/'tsconfig.json').write_text(js(dict(compilerOptions=dict(target='es2023',module='esnext',
            moduleResolution='bundler',strict=True,skipLibCheck=True,allowImportingTsExtensions=True,noEmit=True,types=[]))))
        names=[]
        tests=[]
        for c,rec in entries:
            name=c['name']
            k=rec['witness']
            test=assertion(c,k,rec['variant'])
            totals[c['kind']]+=1
            totals['probes']+=len(c['inputs'])
            if rec['mode']=='xml':
                stuck=c['good'].replace(c['header'],c['header']+'\n  raw=0;')
                (root/('stuck'+name+'.ts')).write_text(stuck)
            for fail in (False,True):
                dir=root/('bad' if fail else 'good')
                dir.mkdir(exist_ok=True)
                src=c['bad' if fail else 'good']
                file=dir/(name+'.ts')
                file.write_text(src)
                check=f"import {{ {name} }} from './{name}.ts';\n"+test
                (dir/(name+'.test.ts')).write_text(check)
            tests.append([c['name'],c['inputs'],c['expected']])
        run(root,WEB/'node_modules/.bin/tsc','--noEmit','--runExternalCode',timeout=600)
        (root/'oracle.json').write_text(js(tests))
        (root/'run.mjs').write_text("""
import fs from 'node:fs'
const tests=JSON.parse(fs.readFileSync('oracle.json','utf8'))
let caught=0
for(const [name,args,expected] of tests) {
  for(const version of ['good','bad']){
    if(version==='good' && fs.existsSync('stuck'+name+'.ts')){
      const stuck=(await import('./stuck'+name+'.ts'))[name]
      if(!args.some((a,i)=>stuck(...a).some((v,j)=>Math.abs(v-expected[i][j])>1e-6)))throw Error('failed to reproduce '+name)
    }
    const fn=(await import('./'+version+'/'+name+'.ts'))[name]
    let fails=0
    for(const [i,a] of args.entries()){
      const before=JSON.stringify(a),v=fn(...a)
      if(before!==JSON.stringify(a))throw Error(name+' input mutation')
      if(v.length!==expected[i].length || expected[i].some((x,j)=>!Number.isFinite(v[j])||Math.abs(v[j]-x)>1e-6))fails++
    }
    if((version==='bad')!==(fails>0))throw Error(name+' wrong oracle verdict')
    try {await import('./'+version+'/'+name+'.test.ts')}
    catch(e){
      if(version!=='bad'||!/regression|unexpected deployment selection/.test(e.message))throw e
      caught++
      continue
    }
    if(version==='bad')throw Error('surviving defect '+name)
  }
}
console.log(caught)
""")
        totals['caught']=int(run(root,'node','run.mjs',timeout=300))
        require(totals['caught']==len(tests),'surviving counterexample')
    return dict(totals)

def classify(r,i):
    t=tag(r)
    if r.get('images'):return
    if t in ('dpo_release','refit_ship_auditor','v4_release'):return ('review',['spatial','layout','spatial'][i%3])
    if t in ('audit','v4_review','dpo_review'):
        return ('review','service' if t!='audit' or i%3==0 else 'layout')
    if t=='dpo_motion':return 'xml','spatial'
    if t in ('tool','refit_motion_repair'):return 'tool',['layout','spatial','service','spatial'][i%4]
    if t=='tools_acp':return 'tool','service'
    if t in ('other','core_stack','ui_motion_hygiene') and '```ts' in targets(r) and '```svelte' not in targets(r):
        return 'ts','service' if 'server' in targets(r) or 'drizzle' in targets(r) else 'layout'
    if t in ('other','core_stack') and '```' not in targets(r):return 'ts','service'

def assign(rows,sel,gate,fresh,ledger,witnesses):
    from v4_patterns import shape
    pools={k:iter(cases(k)) for k in ['service','layout','spatial']}
    accepted=[]
    count=collections.Counter()
    for i,r in enumerate(rows):
        rid=r['id']
        if rid not in sel or rid in fresh:continue
        job=classify(r,i)
        if not job:continue
        mode,pref=job
        choice=[pref]+([x for x in pools if x!=pref] if mode!='xml' else [])
        for family in choice:
            for c in pools[family]:
                k=witnesses.get(c['name'])
                if k is None:continue
                scenario=count[mode]+len(accepted)%5
                new,record=module(r,c,k,scenario,mode)
                if not gate.accept(new):continue
                count[mode]+=1
                fresh[rid]=new
                ledger[rid]=record
                accepted.append((c,record))
                break
            if rid in fresh:break
        require(rid in fresh,('no candidates',rid,mode,pref,dict(count)))
    return accepted

