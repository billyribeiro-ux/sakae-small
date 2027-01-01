"""Apply each generated auditor fix and run focused regression checks."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from v4_quality import ROOT, apply_patch, fingerprint, verify_inputs
import v4_apex_compiler_gate as gate
from v4_exhaustive_e2e_audit import _SVELTE_BATCH_NODE_SCRIPT
import sakae_bench_200_grader as b


def code(msg):
    return msg.split('```\n',1)[1].rsplit('\n```',1)[0]


def rust_check(items):
    with tempfile.TemporaryDirectory() as td:
        dest=Path(td)
        for f in ('Cargo.toml','Cargo.lock'):
            shutil.copyfile(b.RUST_CANON/f,dest/f)
        with (dest/'Cargo.toml').open('a') as f:
            f.write('\n[lib]\nname="sakae_repairs"\n')
        (dest/'src').mkdir()
        modules=[]
        for i,(rid,src,broken) in enumerate(items):
            fn=re.search(r'pub fn (\w+)',src)[1]
            if fn.startswith('build_router_'):
                check=f'let _ = {fn}(axum::Router::new());'
            elif fn.startswith('mount_'):
                src+='\nasync fn show_'+fn[6:]+'() {}'
                check=f'let _ = {fn}(axum::Router::new());'
            elif broken:
                check=f'let _ = {fn}("bad");'
            else:
                check=f'assert_eq!({fn}("7"),Ok(7)); assert!({fn}("bad").is_err());'
            attr='#[should_panic]' if broken else ''
            modules.append(f'mod case_{i} {{ {src}\n#[test] {attr} fn regression() {{ {check} }} }}')
        (dest/'src/lib.rs').write_text('\n'.join(modules))
        env=b._rust_env()
        env['CARGO_TARGET_DIR']=str(b.RUST_CANON/'target')
        p=subprocess.run(['cargo','test','--offline','--locked','--lib'],cwd=dest,env=env,capture_output=True,text=True,timeout=240)
        if p.returncode or not all(f'test case_{i}::regression ' in p.stdout for i in range(len(items))):
            raise RuntimeError(p.stderr[-800:]+p.stdout[-500:])


def auth_check(items):
    with tempfile.TemporaryDirectory() as td:
        root=Path(td)
        (root/'node_modules').symlink_to(b.SVELTE_VERIFIER/'node_modules',target_is_directory=True)
        for i,(_,src) in enumerate(items):
            (root/f'{i}.mts').write_text(src+'''
let deleted:string[]=[];
async function deleteRecord(id:string){deleted.push(id)}
let status=0;
try {await DELETE({params:{id:'1'},locals:{}})} catch(e){status=e.status}
if(status!==401 || deleted.length) throw Error('anonymous delete');
await DELETE({params:{id:'2'},locals:{user:{id:'u'}}});
if(deleted.join()!=='2') throw Error('authenticated delete');
''')
        subprocess.run(['node','--input-type=module','-e',f"for(let i=0;i<{len(items)};i++) await import('./'+i+'.mts')"],
                       cwd=root,check=True,timeout=30)


def main():
    data=ROOT/'data/sakae_mini_v4_apex'
    bank=data.parent/'rlvr_v3_prompts.jsonl'
    verify_inputs(data,bank)
    rows={r['id']:r for r in map(json.loads,(data/'sft_train.jsonl').read_text().splitlines())}
    patches={}
    for rid,r in rows.items():
        if rid.startswith('v4_aud_fail_'):
            fixed=apply_patch(r['messages'][-2]['content'],json.loads(r['messages'][-1]['content']))
            if fixed!=code(rows[rid.replace('_fail_','_pass_')]['messages'][-2]['content']):
                raise ValueError(rid)
            patches[rid]=fixed
    # The new review pairs are checked by v4_contracts.py. These are
    # the independent Rust, Kit and Svelte legacy examples kept after compaction.
    if len(patches)!=6:raise ValueError(len(patches))
    sv=[(k,v) for k,v in patches.items() if v.startswith('<script')]
    ts=[(k,v) for k,v in patches.items() if 'function DELETE' in v]
    rust=[(k,v,False) for k,v in patches.items() if v.startswith('pub fn')]
    if len(sv)+len(ts)+len(rust)!=len(patches):
        raise ValueError("unknown patch")
    for rid,value,_ in list(rust):
        if rid.startswith('v4_aud_fail_'):
            rust.append((rid,code(rows[rid]['messages'][-2]['content']),True))
    for r in map(json.loads,bank.read_text().splitlines()):
        if r['track']=='ship_auditor' and '.rs`' in r['prompt']:
            rust.append((r['id'],code(r['prompt']),r['expected_verdict']=='FAIL'))
    check=json.loads(subprocess.check_output(['node','-e',_SVELTE_BATCH_NODE_SCRIPT],input=json.dumps(sv),
                                            cwd=b.SVELTE_VERIFIER,text=True))
    if check['warnings'] or check['errors']:
        raise ValueError(str(check)[:600])
    scripts=[(k,v.split('>',1)[1].split('</script>')[0]) for k,v in sv]
    gate.check_typescript(scripts+ts,semantic=True,globals_dts='/// <reference types="svelte" />\ndeclare function deleteRecord(id:string): Promise<void>;')
    auth_check(ts)
    rust_check(rust)
    report=dict(receipt=fingerprint(data/'V4_APEX_CORPUS_RECEIPT.json'),applied=len(patches),svelte=len(sv),
                delete_handlers=len(ts),rust_patches=len(patches)-len(ts)-len(sv),rust_tests=len(rust),
                expected_panics=sum(bad for _,_,bad in rust),passed=True)
    (ROOT/'reports/v4_repairs.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)


if __name__=='__main__':
    main()
