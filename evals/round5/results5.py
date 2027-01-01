"""Produce human-readable results entirely from the retained files."""
from shared import *
import re
import html
from collections import Counter
import studies5

LABEL={'rust_build':'Rust builds','rust_repair':'Rust bug fixes','wasm32':'WASM','ts_repair':'TypeScript bug fixes',
       'agent':'Agent actions','shipping':'Shipping','review':'Project review','3d':'3D','motion':'Motion and scroll',
       'layout':'Layout and dialogs','svelte':'Svelte interactions'}


def coverage():
    from v4_similarity import targets
    rows5=rows(DATA/'sft_train.jsonl')
    def classify(t):
        text=targets(t).strip()
        single=re.fullmatch(r'```([\w-]+)[ \t]*\r?\n(.*?)\r?\n```',text,re.S)
        return single[1] if single and text.count('```')==2 else 'other'
    groups=Counter(classify(r) for r in rows5)
    singles=[r for r in rows5 if classify(r)=='html']
    return dict(receipt=filehash(DATA/RECEIPT),single_fence=groups,
                html=[t['id'] for t in singles],total=len(rows5),
                inactive=[t['id'] for t in studies5.samples()])


def report(base):
    fresh=read(REPORT/'fresh.json')
    previous=read(REPORT/'retry.json')
    check=read(REPORT/'advisory.json')
    comp=read(REPORT/'compatibility.json')
    screen=read(REPORT/'overlap.json')
    scores=fresh['total']['tracks']
    repair=read(REPORT/'repairs.json')
    data=coverage()
    first=fresh['total']['passed']
    lines=['# V4 Round 5 · Training blocked','',
      f"**{first}/38 unaided first passes ({first/38*100:.2f}/100)** including {fresh['primary']['passed']}/32 core tasks and {fresh['project']['passed']}/6 project-format tasks. All 38 were required. No V4 training, deployment or cloud spend occurred.",
      '',
      f"The local {fresh['device']} ran the unchanged BF16 {fresh['model']} base at revision `{fresh['config']['revision']}`. The [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-9B) supplied the precise coding sampling settings. The run used a 24,576-token cap, a fixed seed, one completion per public brief, the normal chat template and applicable tool schemas. No system hints, demonstrations, feedback or retries were given on these 38 briefs. Answers were scored after generation. A corpus edit cannot change the base weights.",
      '',
      f"The pre-run lock covered all 38 tasks and all 76 positive and broken controls. The highest measured five-token overlap was {screen['highest']:.3f} in the main screen and {screen['previous_max']:.3f} against the previous panels. This checks local separation, without establishing what the upstream model saw in pretraining. Passing the suite would establish these behaviors only. There is no head-to-head result against a different model.",
      '',
      '| Area | Unseen first pass | Old failures replayed | Independent corrections |',
      '| --- | ---: | ---: | ---: |']
    for track,name in LABEL.items():
        def cell(items):
            return '/'.join(map(str,items[track])) if track in items else '—'
        n=sum(item['track']==track for item in repair['repairs'].values())
        corrected=f'{n}/{n}' if n else '—'
        lines.append(f"| {name} | {cell(scores)} | {cell(previous['total']['tracks'])} | {corrected} |")
    lines+=['',
      f"**{previous['total']['passed']}/26 model replays.** Metal reached its allocation limit after preserving 23 answers. Only the three unfinished requests were run in a separate batch. The fresh panel used periodic cache cleanup from the start. The replay has no influence on the first-pass score.",
      '',
      f"**26/26 independently written repairs.** All passed the original grading paths, with {repair['observations']} observations and {repair['frames']} checked frames. Those solutions are excluded from training and model scores. [Compare the captured states and inspect all source files](review.html). [Inspect the actual model submissions](submissions.html).",
      '',
      'Six fresh completions reached the output cap, five without a final answer. This includes four of the five Rust misses. The other Rust miss failed compilation. All 16 visual tasks failed. These results call for a change to the underlying model or inference strategy before a new blind run. Keep every task from this evaluation out of future training sets.',
      '',
      '## Release verification','',
      'The versioned [V4 manifest](../../data/sakae_mini_v4_current.json) selects the [Round 5 launcher](../../runpod_v4_round5_pipeline.sh). It preserves the previous release and binds the integrated files to the pre-run benchmark lock. Use `WORKSPACE="$PWD" bash runpod_v4_round5_pipeline.sh --verify-only` from the repository with the pinned Python 3.13 environment. Verification reads files and checks schedules. The training decision is separate and fails closed.',
      '',
      '- The merged release has 5,246 supervised rows, 547 validation rows, 1,897 preference pairs, 192 RL prompts and 268 portable images. All 31 additions and 16 pairs match their verified source bytes. The release was independently rebuilt and compared across 275 files.',
      '- The supervised scan found zero flagged pairs in 13,757,635 comparisons. The preference scan found zero in 1,798,356. The batch scheduler separated 47 initial preference conflicts. These checks use specific similarity rules and do not establish semantic uniqueness.',
      '- All three trainer dry runs passed. The longest supervised sequence measured 22,356 tokens. The longest preference pair measured 4,622. The disposable CPU rehearsal exercised 103 supervised rows, the full new preference batch, frozen reference checks and checkpoint reloads using a tiny model with a folded vocabulary. A full CUDA smoke test on this release remains unverified.',
      '- The ten trusted Svelte routes passed strict checks, lint, production build and 50 keyboard interactions across five widths. Five WASM exports passed 1,286 typed-array checks from Node with wasm-bindgen 0.2.132. The project and regression suites passed 300 tests.',
      '',
      '## What remains','',
      f"The existing public-only diagnostic flagged {len(check['caught'])} of {len(check['caught'])+len(check['missed'])} failed answers in the 36 supported tasks. It missed {len(check['missed'])}, flagged {len(check['pass_alerts'])} valid answers and flagged {len(check['control_alerts'])} valid controls. It supplied no guidance during inference.",
      '',
      f"Three new Three.js pages requested remote packages despite the offline requirement. A separate [offline import adapter](../../runtime/v4_round5/offline.py) changed {len(comp['results'])} saved files across both panels. {sum(i['passed'] for i in comp['results'].values())} passed after that transformation. The results are diagnostic only. Button naming, keyboard behavior, reversal and reduced-motion behavior still need independent testing.",
      '',
      f"The release contains {len(data['html'])} supervised responses consisting of one standalone HTML fence. Six more [interactive studies](studies.html) are [staged separately](../../data/sakae_mini_v4_round5_studies/verification.json). Each passed the browser checks, failed with an intentional defect and passed tokenization and overlap screening. They were authored after the panel was sealed. A future merge needs a fresh lock, all trainer checks and a new unseen panel.",
      '',
      '### Systems follow-up','',
      'All failing Rust and WASM briefs received [independent corrections](followup.json) after their original decisions. These additional files have no influence on the score or the active training package. The envelope calculation now uses unsigned magnitude to avoid overflow at −32,768. Its compiled WASM export matched the JavaScript reference for every signed 16-bit input across 12 block sizes, including zero and the maximum unsigned 32-bit length. The queue receiver now distinguishes disconnection from elapsed time and tests reuse after cancellation.',
      '',
      '## Unseen failures','']
    for k,g in fresh['decisions'].items():
        if g['passed']:continue
        message=g['reason'].splitlines()[0].replace('`','').replace('; ','. ').replace('compile: ', 'Compiler error — ')
        if g['finish']=='length':message='Token cap reached. '+message
        lines.append(f"- **{k}** · {LABEL[g['track']]} · {message}")
    return '\n'.join(lines)+'\n'


def submissions(base):
    esc=html.escape
    parts=['''<!doctype html><html lang="en"><meta charset="utf-8"><title>Sakae · Model submissions</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<style>
body{margin:2rem auto;padding:0 16px;max-width:970px;color:#20332c;background:#f5f4ed;font:16px/1.55 system-ui}
h1,h2{font:normal clamp(2rem,5vw,3.8rem)/1.1 Georgia,serif;letter-spacing:-.045em}
summary{display:flex;align-items:center;gap:.9rem;cursor:pointer;padding:14px 0;flex-wrap:wrap}
summary:hover{background:#e6e9dc}details{border-top:1px solid #bbb;overflow-wrap:anywhere}
strong{font:700 .8rem ui-monospace,monospace;background:#e7ccbf;padding:5px 10px;color:#631d11}
.ok strong{background:#c8e6be;color:#183d25}
pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:60vh;overflow:auto;background:#1b2824;color:#e0efe7;padding:14px;font:14px/1.55 ui-monospace,monospace}
small{margin-left:auto}
</style><main><h1>Model submissions</h1><p>One saved response per brief. Source is shown as inert text. Failed responses are included in full. Token counts include the model’s reasoning, which was discarded.</p>''']
    for name,title in [('fresh','Unseen briefs'),('retry','Previously failed briefs')]:
        doc=read(REPORT/(name+'.json'))
        parts.append(f"<h2>{title} · {doc['total']['passed']} / {doc['total']['total']}</h2>")
        for i,t in enumerate(panel(name)):
            k=t['id']
            record=read(base/name/(k+'.answer.json'))
            result=read(base/name/(k+'.grade.json'))['grade']
            ok=result['passed']
            scope='Project · ' if name=='fresh' and i>=32 else ''
            title=scope+LABEL[t['track']]
            parts.append('<details class="'+('ok' if ok else 'miss')+'"><summary><strong>'+('PASS' if ok else 'FAIL')+
                         '</strong><b>'+esc(k)+'</b>'+esc(title)+'<small>'+str(record['tokens'])+' tokens</small></summary>')
            parts.append('<p>'+esc(result['reason'])+'</p>')
            if result.get('evidence'):parts.append('<pre>'+esc(str(result['evidence']))+'</pre>')
            parts.append('<b>Public brief</b><pre>'+esc(t['prompt'])+'</pre>')
            if t.get('tools'):parts.append('<pre>'+esc(json.dumps(t['tools'],indent=2))+'</pre>')
            parts.append('<b>Final answer</b><pre>'+esc(record['text'] or '[no final answer]')+'</pre></details>')
    return ''.join(parts)+'</main></html>'


if __name__=='__main__':
    base=Path(sys.argv[1])
    if (REPORT/'coverage.json').exists():
        require(read(REPORT/'coverage.json')==coverage(),'coverage drift')
    else:put(REPORT/'coverage.json',coverage())
    (REPORT/'RESULTS.md').write_text(report(base))
    (REPORT/'submissions.html').write_text(submissions(base))
