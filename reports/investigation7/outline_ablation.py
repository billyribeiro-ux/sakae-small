"""Local matched first-draw diagnostic. Remove only the two exercise-specific outlines."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path[:0]=[str(ROOT/'evals/assisted6'),str(ROOT/'evals/round6'),str(ROOT/'evals')]
import rust_prefix as trial
import v4_rust_guidance as guidance
from rust_prefix import require,read,filehash,put,digest
original=ROOT/'reports/candidate7/prospective/initial'
trial.OUT=original
trial.SEED=20270204
trial.ARMS={'existing':''}
trial.measure(False)
reference=trial.plan()
require(read(original/'plan.json')==reference,'original settings')
trial.OUT=HERE/'no-outline'
trial.ARMS={'without_outline':''}
control=trial.plan
saved_build,saved_bug=guidance.BUILD,guidance.BUG
def settings():
    return dict(control(),change='remove BUILD and BUG only',original=digest(reference),
                driver=filehash(Path(__file__)),kept='API, original source, bug brief, Axum syntax hints and acceptance tests')
trial.plan=settings
if __name__=='__main__':
    live=sys.argv[1:]==['--run']
    if live:
        from mlx_lm.tokenizer_utils import load
        tok=load(trial.RAW/'model')
        for key,task in trial.cases().items():
            expected=guidance.guide(task,trial.rl.rust.messages(task))[-1]['content']
            orig,cap=trial.prompts(tok,task,'')
            require(digest(orig)==read(original/(key+'-existing-0.answer.json'))['prompt'],'original prompt binding')
            guidance.BUILD=guidance.BUG=''
            adjusted=guidance.guide(task,trial.rl.rust.messages(task))[-1]['content']
            require(expected==adjusted+'\n\n'+(saved_build if key=='build' else saved_bug),'unexpected prompt change')
            guidance.BUILD,guidance.BUG=saved_build,saved_bug
    guidance.BUILD=guidance.BUG=''
    if live:trial.generate()
    trial.measure(live)
    summary={}
    for name,src,arm in [('with_outline',original,'existing'),('without_outline',trial.OUT,'without_outline')]:
        score=read(src/'scores.json')
        summary[name]={k:{f:a[arm][f] for f in ('passed','total','distinct_texts','reasons')} for k,a in score['results'].items()}
    result=dict(plan=digest(settings()),results=summary)
    target=HERE/'outline.json'
    if live:put(target,result)
    require(result==read(target),'results changed')
    print(summary)
