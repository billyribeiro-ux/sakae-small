#!/usr/bin/env python3
"""Build and exercise generated UI with the V4 lockfile and local Playwright."""
from v4_quality import fingerprint, verify_inputs
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
TRAIN_JSONL = REPO_ROOT / "data" / "sakae_mini_v4_apex" / "sft_train.jsonl"
SVELTE_RE = re.compile(r"```svelte\s*\n(.*?)```", re.DOTALL)
TS_RE = re.compile(r"```ts\s*\n(.*?)```", re.DOTALL)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def main() -> int:
    local_bank=TRAIN_JSONL.parent/"rlvr_v4_prompts.jsonl"
    verify_inputs(TRAIN_JSONL.parent,local_bank if local_bank.exists() else REPO_ROOT/"data/rlvr_v3_prompts.jsonl")
    web=REPO_ROOT/'toolchains/v4/web'
    reports=REPO_ROOT/'reports'
    (reports/'v4_browser').mkdir(parents=True,exist_ok=True)
    vp=str(web/'node_modules/.bin/vp')
    rows = [json.loads(l) for l in TRAIN_JSONL.read_text(encoding="utf-8").splitlines() if l.strip()]

    # Pull real generated components & Drizzle schema directly from the certified V4 corpus!
    motion_gsap = next(SVELTE_RE.search(r["messages"][-1]["content"]).group(1) for r in rows if r.get("id", "").startswith("v4_motion_") and "ScrollTrigger" in r["messages"][-1]["content"])
    motion_lenis = next(SVELTE_RE.search(r["messages"][-1]["content"]).group(1) for r in rows if r.get("id", "").startswith("v4_motion_") and "Lenis" in r["messages"][-1]["content"])
    sv_editor = next(SVELTE_RE.search(r["messages"][-1]["content"]).group(1) for r in rows if r.get("id", "").startswith("v4_sv563_") and "untrack" in r["messages"][-1]["content"])
    drizzle_schema = next(TS_RE.search(r["messages"][-1]["content"]).group(1) for r in rows if r.get("id", "").startswith("v4_gpu_drizzle_") and "pgTable" in r["messages"][-1]["content"])
    vite_cfg = next(TS_RE.search(r["messages"][-1]["content"]).group(1) for r in rows if r.get("id", "").startswith("v4_sk37_") and "defineConfig" in r["messages"][-1]["content"])

    with tempfile.TemporaryDirectory(prefix="sakae_v4_e2e_app_") as td:
        app = pathlib.Path(td)
        (app / "src" / "lib" / "components").mkdir(parents=True)
        (app / "src" / "lib" / "server" / "db").mkdir(parents=True)
        (app / "src" / "routes").mkdir(parents=True)

        (app / ".gitignore").write_text(".svelte-kit/\nbuild/\nnode_modules/\n", encoding="utf-8")
        for name in ("package.json","pnpm-lock.yaml","pnpm-workspace.yaml"):
            shutil.copyfile(web/name,app/name)
        (app/"node_modules").symlink_to(web/"node_modules",target_is_directory=True)
        (app / "vite.config.ts").write_text(vite_cfg + "\n", encoding="utf-8")
        (app / "tsconfig.json").write_text(json.dumps({
            "extends": "$app/tsconfig",
            "contentMappers":[{"package":"@sveltejs/ts-content-mapper"}],
            "compilerOptions": {"strict": True, "skipLibCheck": True},
        }, indent=2) + "\n", encoding="utf-8")
        (app / "src" / "app.html").write_text(
            "<!doctype html>\n<html lang=\"en\">\n  <head>\n    <meta charset=\"utf-8\" />\n    <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n    %sveltekit.head%\n  </head>\n  <body style=\"margin:0;background:#e4e8df\">\n    <div style=\"display: contents\">%sveltekit.body%</div>\n  </body>\n</html>\n",
            encoding="utf-8",
        )
        (app / "src" / "routes" / "+layout.svelte").write_text(
            "<script lang=\"ts\">\n  import type { Snippet } from 'svelte';\n  let { children }: { children: Snippet } = $props();\n</script>\n<main>{@render children()}</main>\n",
            encoding="utf-8",
        )
        (app / "src" / "lib" / "components" / "MotionShowcase.svelte").write_text(motion_gsap + "\n", encoding="utf-8")
        (app / "src" / "lib" / "components" / "SmoothStage.svelte").write_text(motion_lenis + "\n", encoding="utf-8")
        (app / "src" / "lib" / "components" / "DraftEditor.svelte").write_text(sv_editor + "\n", encoding="utf-8")
        (app / "src" / "lib" / "server" / "db" / "schema.ts").write_text(drizzle_schema + "\n", encoding="utf-8")
        components=app/'src/lib/components'
        for key in ("Dispatch","Recovery"):
            row=next(r for r in rows if r["id"]=="v4_ui_"+key)
            (components/(key+'.svelte')).write_text(SVELTE_RE.search(row['messages'][-1]['content'])[1])
        examples=[(r["id"],SVELTE_RE.search(r["messages"][-1]["content"])[1])
                  for r in rows if r["id"].startswith(("v4_motion_","v4_sv563_"))]
        (components/'FlipDeck.svelte').write_text(next(c for _,c in examples if 'Flip.from' in c))
        (app/'src/routes/+page.svelte').write_text("""
<script lang="ts">
  import MotionShowcase from '#lib/components/MotionShowcase.svelte';
  import SmoothStage from '#lib/components/SmoothStage.svelte';
  import DraftEditor from '#lib/components/DraftEditor.svelte';
  import FlipDeck from '#lib/components/FlipDeck.svelte';
  import Dispatch from '#lib/components/Dispatch.svelte';
  import Recovery from '#lib/components/Recovery.svelte';
  let count=$state(0);
  let aborted=$state(false);
  let mounted=$state(true);
  async function submit(name:string, signal:AbortSignal) {
    count++;
    signal.addEventListener('abort',()=>aborted=true);
    await new Promise(resolve=>setTimeout(resolve,250));
    if(count===1) throw new Error(name);
  }
</script>
<svelte:head><title>Interface tests</title></svelte:head>
<h1 style="font:600 1rem system-ui;text-align:center">Sakae interface gallery</h1>
<div class="frame">
  <Dispatch />
  {#if mounted}<Recovery {submit} />{/if}
  <button id="remove" data-count={count} data-aborted={aborted} onclick={()=>mounted=false}>Remove editor</button>
  <MotionShowcase /><SmoothStage /><FlipDeck /><DraftEditor />
</div>
<style>.frame{max-width:68rem;margin:0 auto}</style>
""")
        gallery=app/'src/routes/gallery'
        gallery.mkdir()
        from v4_quality import apply_patch
        sys.path.insert(0,str(REPO_ROOT/'evals'))
        from sakae_bench_200_grader import parse_xml_tool_calls
        for row in rows:
            if row["id"].startswith("v4_aud_fail_"):
                src=apply_patch(row["messages"][-2]["content"],json.loads(row["messages"][-1]["content"]))
                if src.startswith("<script"):
                    examples.append((row["id"],src))
        # Interactive print preferences have a separate exhaustive behavior
        # driver. This gallery mounts the retained legacy Svelte targets.
        if len(examples)!=10:
            raise RuntimeError(f"Missing generated components: {len(examples)}")
        names=[]
        for i,(rid,src) in enumerate(examples):
            (gallery/f'C{i}.svelte').write_text(src)
            names.append(rid)
        imports="".join(f"import C{i} from './C{i}.svelte';\n" for i in range(len(names)))
        renders="".join(f"{{#if index==={i}}}<section data-id=\"{rid}\"><C{i}>" +
                         ("<p>Child</p>" if "children: Snippet" in examples[i][1] else "")+
                         f"</C{i}></section>{{/if}}\n" for i,rid in enumerate(names))
        (gallery/'+page.svelte').write_text('<script lang="ts">\n'+imports+'let index=$state(0);</script>\n<button id="next" onclick={()=>index++}>Next</button>'+renders)
        def run_step(label: str, cmd: list[str], timeout: int = 180) -> None:
            print(f"[v4_e2e] Running {label}: {' '.join(cmd)}", flush=True)
            p = subprocess.run(cmd, cwd=app, capture_output=True, text=True, timeout=timeout)
            if p.returncode != 0:
                raise RuntimeError(f"{label} FAILED (exit {p.returncode}):\nSTDOUT:\n{p.stdout[-1500:]}\nSTDERR:\n{p.stderr[:2000]}")
            print(f"[v4_e2e] PASS: {label}", flush=True)


        run_step("svelte-kit sync", [str(app / "node_modules" / ".bin" / "svelte-kit"), "sync"])
        run_step("tsc --noEmit", [str(app / "node_modules" / ".bin" / "tsc"), "--noEmit", "--runExternalCode"])
        run_step("svelte-check", [str(web/"node_modules/.bin/svelte-check"),"--tsconfig","./tsconfig.json"])
        run_step("vp lint", [vp, "lint"])
        run_step("vp build", [vp, "build"])

        # Start real built server (`vp preview`) & render in headless Playwright Chromium!
        port = free_port()
        srv = subprocess.Popen(
            [vp, "preview", "--host", "127.0.0.1", "--port", str(port), "--strictPort"],
            cwd=app, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            url = f"http://127.0.0.1:{port}/"
            ready = False
            for _ in range(40):
                try:
                    import urllib.request
                    with urllib.request.urlopen(url, timeout=2) as r:
                        if r.status == 200:
                            ready = True
                            break
                except Exception:
                    time.sleep(0.25)
            if not ready:
                raise RuntimeError("vp preview server failed to become ready")

            proc=subprocess.run(["node",str(web/'browser.cjs'),url,str(reports/'v4_browser'),json.dumps(names)],
                                cwd=web,capture_output=True,text=True,timeout=200)
            if proc.returncode:
                raise RuntimeError(proc.stderr[-1600:])
            report={"passed":True,"receipt":fingerprint(TRAIN_JSONL.parent/"V4_APEX_CORPUS_RECEIPT.json"),
                    "lock":fingerprint(web/'pnpm-lock.yaml'),**json.loads(proc.stdout)}
            (reports/'v4_e2e_browser_build_gate.json').write_text(json.dumps(report,indent=2)+'\n')
            print(report)
        finally:
            srv.terminate()
            srv.wait(timeout=10)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
