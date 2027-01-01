"""Opt-in, review-only correction for a scoped reveal without a motion preference check."""
import sys,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'evals'))
import sakae_stack_100_grader as stack

def propose(raw):
    code=stack.b200.extract_code_block(raw,('svelte','html'))
    if not code or raw.count(code)!=1:return raw
    result=subprocess.run(['node','reduced-motion.cjs'],cwd=ROOT/'toolchains/v4/web',
                          input=code,text=True,capture_output=True,check=True,timeout=15)
    changed=json.loads(result.stdout)
    if not changed:return raw
    replacement=raw.replace(code,changed,1)
    if not stack.grade_v4_task(replacement,dict(track='motion_gsap_lenis'))['passed']:return raw
    return replacement
if __name__=='__main__':sys.stdout.write(propose(sys.stdin.read()))
