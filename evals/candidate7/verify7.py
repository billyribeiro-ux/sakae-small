"""Recalculate retained scores and check candidate files without network, training or inference."""
import sys,subprocess,json
from pathlib import Path
from integrate7 import ROOT,OUT,NEW,DATA,RECEIPT,read,save,filehash,require
from estimate7 import prices
import results6
HERE=Path(__file__).resolve().parent

def aggregate():
    first=read(OUT/'fresh/retries/scores.json')
    paired=read(OUT/'paired/scores.json')
    previous=read(OUT/'confirm/retries/scores.json')
    future=read(OUT/'prospective/retries/scores.json')
    final=read(OUT/'ownership-paired/scores.json')
    stress=read(OUT/'ownership-stress/scores.json')
    def totals(raw):
        return {k:{name:sum(x[name] for j,x in raw.items() if k in j) for name in ('first','after')}
                for k in ('build','bug_fix')}
    def count(raw):
        return {k:[r['first'],r['after']] for k,r in raw.items()}
    require(set(paired)==set(previous) and len(paired)==8 and all(len(r['decisions'])==8 for r in paired.values()),'cohort')
    screen=read(OUT/'verification.json')['browser']
    visual={s:{f:sum(d['tests'][s][f] for d in screen.values()) for f in ('frames','runs')} for s in ('good','bad')}
    old=results6.DATA
    try:
        results6.DATA=NEW
        after=results6.markers()
    finally:results6.DATA=old
    return dict(corpus=filehash(NEW/RECEIPT),parent=filehash(DATA/RECEIPT),device='MLX on Apple M3 Ultra',
                known_rust_task=True,trained=False,cuda_candidate_tested=False,
                rust=dict(pilot=count(first),prior=totals(previous),paired=totals(paired),paired_groups=count(paired),
                          prospective=count(future),final_paired=count(final),final_totals=totals(final),final_stress=count(stress)),browser=visual,
                markers=dict(before=results6.markers(),after=after),
                planning=prices(),scripts={p.name:filehash(p) for p in sorted(HERE.glob('*.py'))},
                launcher=filehash(ROOT/'runpod_candidate7_smoke.sh'))

def verify():
    subprocess.run(['bash','runpod_candidate7_smoke.sh','--verify-only'],cwd=ROOT,check=True)
    for script in ['local7','fresh7','confirm7','replay7','prospective7']:
        subprocess.run([sys.executable,HERE/(script+'.py')],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable,HERE/'compare7.py','paired'],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    subprocess.run([sys.executable,HERE/'ablation7.py','stress'],cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    from gallery7 import document
    require((OUT/'gallery.html').read_text()==document(),'stale gallery')
    doc=aggregate()
    require(doc['planning']==read(OUT/'estimate.json'),'estimate')
    path=OUT/'summary.json'
    if sys.argv[1:]==['--record'] and not path.exists():save(path,doc)
    require(read(path)==doc,'unbound summary')
    print('Candidate verification passed',doc['rust']['final_totals'],doc['rust']['final_stress'],doc['browser'],flush=True)

if __name__=='__main__':verify()
