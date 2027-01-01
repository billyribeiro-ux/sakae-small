"""Run only in the existing no-network, non-root, read-only compiler container."""
from pathlib import Path
import os
import sys
import json
import subprocess
import shutil
import re
import v4_smoke_worker as worker
import sakae_bench_200_grader as bench


def execute(task, raw, oracle=None):
    wasm = task.get('subkind')=='wasm32' or task['track']=='wasm32'
    kind='wasm32_canon' if wasm else 'rust_2024_canon'
    folder=Path('/tmp')/kind
    shutil.copytree(Path('/opt')/kind,folder)
    if oracle is None:
        if wasm:
            return bench.grade_wasm32_task(raw,task,wasm_canon=folder)
        return bench.grade_rust2024_task(raw,task,rust_canon=folder)

    # Only a standalone closing fence ends the library. Rustdoc examples
    # prefixed by /// or //! must reach rustc verbatim.
    match=re.fullmatch(r'\s*```rust[ \t]*\r?\n(.*?)\r?\n[ ]{0,3}```[ \t]*\s*',raw,re.S)
    code=match.group(1) if match else ''
    if not code.strip() or re.search(r'(?m)^[ ]{0,3}```+[ \t]*\r?$',code):
        return dict(passed=False,reason='single_rust_block_required')
    if re.search(r'#\s*!?\s*\[\s*allow\s*\(\s*warnings',code):
        return dict(passed=False,reason='unsafe_or_warning_suppression')
    if wasm and 'wasm_bindgen' not in code:
        return dict(passed=False,reason='missing_binding')
    injected='\n#[cfg(test)] mod firstpass_witness {\n#[allow(unused_imports)] use super::*;\n'+oracle+'\n}\n'
    bench.rust_source(folder,'#![forbid(unsafe_code)]\n'+code+injected)
    env=bench._rust_env()
    def cargo(subcommand):
        p=subprocess.run(['cargo',*subcommand,'--offline','--locked','--lib'],cwd=folder,env=env,
                         capture_output=True,text=True,timeout=50,stdin=subprocess.DEVNULL)
        if re.search(r'No space left|failed to download|failed to get .* as a dependency',p.stderr):
            raise RuntimeError('Isolated compiler environment failed')
        return p
    try:
        run=cargo(['test'])
        if run.returncode!=0:
            return dict(passed=False,reason='compile' if 'error[' in run.stderr or 'could not compile' in run.stderr else 'test',
                        evidence=(run.stderr+'\n'+run.stdout)[-900:])
        if not re.search(r'^test firstpass_witness::witness \.\.\. ok$',run.stdout,re.M):
            return dict(passed=False,reason='missing_external_test')
        if re.search(r'^warning(?:\[.*?\])?:',run.stderr,re.M):
            return dict(passed=False,reason='compiler_warning',evidence=run.stderr[-650:])
        if wasm:
            w=cargo(['build','--target','wasm32-unknown-unknown'])
            if w.returncode or 'warning:' in w.stderr:
                return dict(passed=False,reason='wasm_build',evidence=w.stderr[-650:])
            binary=folder/'target/wasm32-unknown-unknown/debug/sakae_wasm32_canon.wasm'
            from v4_wasm_contracts import bound,exports
            if not bound(exports(binary),{'deltas':'deltas','mono':'mono','premultiply':'tint','peaks':'peaks'}[task['id']]):
                return dict(passed=False,reason='wasm_binding')
        return dict(passed=True,reason='native_test_and_wasm_export' if wasm else 'cargo_test')
    except subprocess.TimeoutExpired:
        return dict(passed=False,reason='execution_timeout')


worker.require_isolation()
data=json.load(sys.stdin)
print(json.dumps(execute(**data)))

