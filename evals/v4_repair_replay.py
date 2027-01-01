"""One additional turn from local diagnostics. No access to gold requirements or verdicts at generation."""
from pathlib import Path
import sys, json, argparse
from v4_replay_mlx import ROOT, frozen, start, decode, chat, sha
sys.path.insert(0,str(ROOT/"runtime"))
from verified_loop import contextualize, inspect_output, correction

TRACKS = ("drizzle_sk37", "motion_gsap_lenis")

def load(path):
    return list(map(json.loads,path.read_text().splitlines()))

def plan(folder):
    out={}
    for track in TRACKS:
        tasks = {t["id"]:dict(track=track,messages=contextualize(track,chat(t)))
                 for t in frozen() if t["track"]==track}
        first = load(folder/f"context-{track}.jsonl")
        if len(first)!=25 or {r["id"] for r in first}!=set(tasks):
            raise ValueError("Panel mismatch")
        for r in first:
            task=tasks[r["id"]]
            result=inspect_output(r["text"], task)
            retry=None if result["passed"] else correction(result)
            out[r["id"]]=dict(track=track,initial=sha(r["text"].encode()),retry=retry)
            print(r["id"],result["reason"],(retry or {}).get("content","")[106:315],flush=True)
    return out

def run(folder):
    records=json.loads((folder/"repair-plan.json").read_text())
    model,tok=start(6)
    for track in TRACKS:
        out=folder/f"second-{track}.jsonl"
        prompts={t["id"]:contextualize(track,chat(t)) for t in frozen() if t["track"]==track}
        first=load(folder/f"context-{track}.jsonl")
        tests=[]
        for r in first:
            meta=records[r["id"]]
            if meta["initial"]!=sha(r["text"].encode()): raise ValueError("Input changed")
            if meta["retry"]:
                tests.append(dict(id=r["id"],track=track,messages=prompts[r["id"]]+[
                    dict(role="assistant",content=r["text"]),meta["retry"]]))
        if out.exists():raise FileExistsError(out)
        decode(model,tok,tests,out,3072,False,9)
        changes={r["id"]:r for r in load(out)} if tests else {}
        if set(changes)!={r["id"] for r in tests}:raise ValueError("Missing retry")
        with (folder/f"repair-{track}.jsonl").open("x") as f:
            for r in first:
                f.write(json.dumps(changes.get(r["id"],r))+"\n")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("folder",type=Path)
    p.add_argument("--plan",action="store_true")
    a=p.parse_args()
    if a.plan:
        (a.folder/"repair-plan.json").write_text(json.dumps(plan(a.folder),indent=2)+"\n")
    else:
        run(a.folder)
