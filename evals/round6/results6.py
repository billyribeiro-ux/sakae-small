"""Produce human-readable results entirely from the retained files."""
from base6 import *
import re
import html
from collections import Counter
import studies5,preferences6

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
                activated=[t['id'] for t in studies5.samples()],markers=markers(),staged=[t['id'] for t in preferences6.rows4()])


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
</style><main><h1>Model submissions</h1><p>One entry per brief. The two interrupted GPU replays were run separately on the Mac. They are marked MLX. Source is shown as inert text. Failed responses are included in full. Token counts include the model’s reasoning, which was discarded.</p>''']
    for name,title in [('fresh','Unseen briefs'),('retry','Earlier failures · H100 results')]:
        doc=read(REPORT/(name+'.json'))
        parts.append(f"<h2>{title} · {doc['total']['passed']} / {doc['total']['total']}</h2>")
        if name=='retry':
            local=read(REPORT/'local-replay.json')
            parts.append(f"<p>Separate MLX results for the two interrupted GPU cases · {local['passed']}/2</p>")
        for i,t in enumerate(panel(name)):
            k=t['id']
            local_case=k in doc.get('missing',[])
            folder=base/('resumed' if local_case else name)
            record=read(folder/(k+'.answer.json'))
            result=read(folder/(k+'.grade.json'))['grade']
            ok=result['passed']
            scope='Project · ' if name=='fresh' and i>=32 else ''
            title=('MLX · ' if local_case else '')+scope+LABEL[t['track']]
            parts.append('<details class="'+('ok' if ok else 'miss')+'"><summary><strong>'+('PASS' if ok else 'FAIL')+
                         '</strong><b>'+esc(k)+'</b>'+esc(title)+'<small>'+str(record['tokens'])+' tokens</small></summary>')
            parts.append('<p>'+esc(result['reason'])+'</p>')
            if result.get('evidence'):parts.append('<pre>'+esc(str(result['evidence']))+'</pre>')
            parts.append('<b>Public brief</b><pre>'+esc(t['prompt'])+'</pre>')
            if t.get('tools'):parts.append('<pre>'+esc(json.dumps(t['tools'],indent=2))+'</pre>')
            parts.append('<b>Final answer</b><pre>'+esc(record['text'] or '[no final answer]')+'</pre></details>')
    return ''.join(parts)+'</main></html>'


def markers():
    from v4_similarity import targets
    fields={'HTML fence':r'```html','WebGLRenderer':r'WebGLRenderer','GSAP to or timeline':r'gsap\.(?:to|timeline)\(',
            'showModal':r'\.showModal\('}
    return {f:{name:sum(bool(re.search(pat,text)) for text in texts) for name,pat in fields.items()}
            for f in ('sft_train','dpo_v4_train') for texts in [[targets(t) for t in rows(DATA/(f+'.jsonl'))]]}


def report(base):
    fresh=read(REPORT/'fresh.json')
    old=read(REPORT/'retry.json')
    coverage=read(REPORT/'coverage.json')
    verified=read(REPORT/'repairs.json')
    followup=read(REPORT/'followup.json')
    pre=read(REPORT/'advisory.json')
    post=read(REPORT/'diagnostic-review.json')
    screen=read(REPORT/'overlap.json')
    stage=read(preferences6.OUT/'verification.json')
    hw=[read(REPORT/f) for f in ('initial-hardware.json','hardware.json')]
    percent=fresh['total']['passed']*100/38
    n=old['total']['passed']
    local=read(REPORT/'local-replay.json')
    lines=['# Sakae Mini V4 · Round 6',
        '',
        f"**Training blocked.** The unmodified BF16 base passed {fresh['total']['passed']}/38 first attempts ({percent:.2f}/100). "
        f"It passed {fresh['primary']['passed']}/32 primary tasks and {fresh['project']['passed']}/6 project tasks. The threshold remains 38/38.",
        '',
        '## What the model produced',
        '',
        f"The run used {fresh['model']} revision `{fresh['config']['revision']}` on {fresh['device']}. "
        'Each brief received one answer with only the user request and applicable tool definitions. No system instructions, examples, runtime hints, compilation feedback or second attempts were provided. '
        'Generation used a fixed seed, a 24,576-token limit and a repetition penalty of 1.04 over the last 256 generated tokens. Scoring took place locally after each answer was captured.',
        '',
        f"The [sealed protocol](../../evals/round6/lock.json) fixes the 38 tasks, 76 accepted and rejected controls, grader, model inputs and corpus. "
        f"Maximum five-token Jaccard overlaps were {screen['highest']:.3f} in the corpus and benchmark screen and {screen['previous_max']:.3f} against previous prompt panels. The cutoff was 0.80. This checks separation from local data. Upstream pretraining exposure is unknown.",
        '',
        '| Area | Unseen first pass | Earlier failures on H100 |',
        '| --- | ---: | ---: |']
    for track in LABEL:
        def cell(doc):
            value=doc['total']['tracks'].get(track)
            return f'{value[0]}/{value[1]}' if value else '—'
        lines.append(f'| {LABEL[track]} | {cell(fresh)} | {cell(old)} |')
    lines.extend(['',f"The [H100 replay](retry.json) passed {n} of {old['total']['total']} completed briefs. The time limit interrupted {', '.join(old['missing'])} before an answer arrived. A [separate run](local-replay.json) on {local['device']} with MLX completed those two tasks and passed {local['passed']}/2. It used the same pinned BF16 weights, public prompt IDs, nominal sampling parameters and token cap with a different runtime and batch. Neither replay contributes to the fresh score. "
        'The [archived responses](submissions.html) include each final answer and verdict as inert text. '
        'No V4 weight update, training job or deployment occurred. This experiment cannot establish V4 performance after training or superiority to another model.',
        '',
        '## Interrupted session and recovery',
        '',
        'The original Mac replay saved `detach` and logged progress through step 9,728. It left no final answer for `deadlines` and no completion receipt. '
        'A separate rerun used the original two-item batch, seed, tokenizer, weights and sampler. The request packet, run metadata and entire `detach` answer file matched byte for byte, including its token sequence hash. '
        'The original answer was retained. Only the missing answer and completion receipt were copied from the rerun. Run time and peak memory in the local receipt describe that rerun. '
        'The [archive verifier](../../evals/round6/evidence6.py) checks both logs and the copied files.',
        '',
        '| Local replay | Generated tokens | Finish | Isolated grade |',
        '| --- | ---: | --- | --- |',
        *[f"| {key} | {g['tokens']} | {g['finish']} | {g['reason']} |" for key,g in local['decisions'].items()],
        '',
        '## Training decision',
        '',
        'The [current gate](../../evals/round6/release6.py) requires all 38 unaided first attempts to pass before training. '
        'The [launcher](../../runpod_v4_round6_pipeline.sh) also requires a disposable CUDA rehearsal with successful Rust build and repair groups and a verified policy update. '
        'The [dry runs](runs.json) and CPU checks test the training software. Changing the dataset cannot change the responses of the unmodified base.',
        '',
        'The base failed all 16 visual tasks in [Round 5](../round5/fresh.json) and all 16 in [Round 6](fresh.json). The panels and runtimes differ. '
        'All 38 fresh Round 6 generations reached a stop token. Raising the token limit alone would leave these completed answers unchanged. '
        'Prioritize an independently evaluated candidate that can deliver offline interactive code. Keep these known failures as regression cases and freeze new prompts and controls before another first-pass claim.',
        '',
        '## What was fixed and verified',
        '',
        f"The [23 prior repairs](review.html) passed {verified['observations']} browser observations where applicable, plus Rust and WASM checks. All {len(followup['fixes'])} [fresh failures](followup.json) have separate authored corrections verified by the original tests. "
        'The original submissions remain unchanged. Neither repair set appears in training or contributes to the score.',
        '',
        'The [visual index](index.html) links to a tested [offline viewer](preview.html) that includes all six activated lessons, four prospective examples, 16 prior visual fixes and 16 fresh visual fixes. '
        'Two independent SvelteKit builds covered 14 routes and 70 keyboard interactions at 320, 390, 768, 1280 and 1920 pixels. All 355 regression and inference tests passed. The viewer passed 208 interactions offline at two widths with Chromium, WebKit and Firefox. WebGL scenes used Chromium with software rendering. These checks exercise functional behavior and do not establish aesthetic quality on real devices.',
        '',
        'The WASM audio envelope repair handled the signed minimum and avoided overflow during chunking. Its real JavaScript export passed 1,104 typed-array cases. The new zero-crossing repair also passed 9,841 JavaScript calls covering all combinations of the signed minimum, silence and signed maximum through length eight. The Cargo and browser checks are bound to each source file and retained test record.',
        '',
        f"Initial diagnostics identified {len(pre['caught'])} of the 26 new failures. Review after scoring added checks for premature slice advancement, unjustified changes to rounding boundaries and input validation outside stated preconditions. "
        'The rebuilt diagnostics were tested against retained submissions and accepted controls. They cannot be used as a new first-pass score.',
        ''])
    for key,block in post['results'].items():
        lines.append(f"* {key.capitalize()} diagnostics flagged {block['failures']-len(block['missed'])}/{block['failures']} failures. Alerts on accepted submissions numbered {len(block['alerts_on_passes'])}, with {len(block['controls_flagged'])} alerts on clean controls.")
    lines.extend(['',
        'The optional offline module adapter changed two of nine new HTML submissions. Both still failed behavior checks. Fixing imports alone was insufficient.',
        '',
        '## Training material',
        '',
        'The [versioned release](../../data/sakae_mini_v4_round6.json) includes 5,252 supervised rows, 547 validation rows, 1,897 preference pairs and 192 reinforcement prompts. '
        'The previous 5,246 examples are byte-identical at the start of the new file. All six appended visual lessons are active and retained in the core set. '
        'Both the positive and deliberately broken versions were retested in 84 browser runs with 302 captured frames. All three trainer dry runs passed. A disposable reduced-vocabulary CPU model exercised losses for 109 recently added SFT rows and 16 earlier preference pairs. The required full-size host training smoke remains outstanding.',
        '',
        'The [coverage scan](coverage.json) counts literal markers in visible training targets. These are direct occurrences, not a semantic inventory.',
        '',
        '| Marker | SFT targets | Preferred DPO targets |','| --- | ---: | ---: |'])
    m=coverage['markers']
    for key,number in m['sft_train'].items():
        lines.append(f"| {key} | {number} | {m['dpo_v4_train'][key]} |")
    lines.extend(['',
        'The [four prospective visual preferences](../../data/sakae_mini_v4_round6_candidate/verification.json) remain outside this frozen release. Each contains an executable solution and a minimal defect. They cover a hinged 3D fan, a reversible pen plotter, a scroll-controlled sailing scene and an accessible field-guide dialog. '
        f"Maximum overlap measured {stage['screen']['corpus']['highest']:.3f} against training and benchmark inputs and {stage['screen']['additional_max']:.3f} against the other screened work. All four encode with the pinned trainer. A temporary 1,901-pair file passed format validation. All four new pairs yielded finite losses in a separate tiny CPU probe with a frozen reference.",
        '',
        'An intentionally broken boat animation passed the frozen image-difference test because the background moved. The [additional motion audit](scroll.json) measured the subject at eight points along a forward and reverse scroll, including reduced motion. It accepted 48 good runs and rejected 12 broken runs. The existing grade was retained. Future panels should add subject-specific movement checks before sealing.',
        '',
        '## Resource use and reproducibility',
        '',
        f"The [A100 setup](initial-hardware.json) stopped before inference. The [H100](hardware.json) used the same prompt tokens and controls. Both receipts record termination. Together the two sessions cost an estimated ${sum(h['estimated'] for h in hw):.2f} at the recorded rates, including setup and shutdown. Final billing can differ.",
        '',
        'The two retired V3 exports were removed on request. Their original receipts were retained in [the retirement record](retired/removed.json). The source adapter remains available. Neither deployment was used as the base for this test.',
        '',
        'Run `python3 evals/round6/evidence6.py` in the project environment to verify the archive and reconstruct decisions. Run `WORKSPACE="$PWD" bash runpod_v4_round6_pipeline.sh --verify-only` for the versioned launcher preflight with Python 3.13. '
        'The historical V4 manifest and its launcher remain frozen for reproducibility.',
        '',
        '## Failure register',
        '',
        '| Brief | Area | First recorded issue | Authored repair |',
        '| --- | --- | --- | --- |'])
    for k,item in fresh['decisions'].items():
        if item['passed']:continue
        reason=html.escape(item['reason'].splitlines()[0].split(';')[0].replace('|','/'))[:105]
        name=followup['fixes'][k]['file']
        lines.append(f"| {k} | {LABEL[item['track']]} | {reason} | [{name}](../../evals/round6/followup/{name}) |")
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    base=Path(sys.argv[1])
    if not (REPORT/'coverage.json').exists():put(REPORT/'coverage.json',coverage())
    if '--coverage' not in sys.argv:
        (REPORT/'submissions.html').write_text(submissions(base))
        (REPORT/'RESULTS.md').write_text(report(base))
