# V4 Round 5 · Training blocked

**15/38 unaided first passes (39.47/100)** including 13/32 core tasks and 2/6 project-format tasks. All 38 were required. No V4 training, deployment or cloud spend occurred.

The local Apple M3 Ultra ran the unchanged BF16 Qwen/Qwen3.5-9B base at revision `c202236235762e1c871ad0ccb60c8ee5ba337b9a`. The [Qwen model card](https://huggingface.co/Qwen/Qwen3.5-9B) supplied the precise coding sampling settings. The run used a 24,576-token cap, a fixed seed, one completion per public brief, the normal chat template and applicable tool schemas. No system hints, demonstrations, feedback or retries were given on these 38 briefs. Answers were scored after generation. A corpus edit cannot change the base weights.

The pre-run lock covered all 38 tasks and all 76 positive and broken controls. The highest measured five-token overlap was 0.510 in the main screen and 0.116 against the previous panels. This checks local separation, without establishing what the upstream model saw in pretraining. Passing the suite would establish these behaviors only. There is no head-to-head result against a different model.

| Area | Unseen first pass | Old failures replayed | Independent corrections |
| --- | ---: | ---: | ---: |
| Rust builds | 1/4 | 0/4 | 4/4 |
| Rust bug fixes | 2/4 | 0/2 | 2/2 |
| WASM | 1/2 | 1/2 | 2/2 |
| TypeScript bug fixes | 2/2 | 0/1 | 1/1 |
| Agent actions | 2/2 | — | — |
| Shipping | 5/6 | — | — |
| Project review | 2/2 | 0/1 | 1/1 |
| 3D | 0/4 | 0/4 | 4/4 |
| Motion and scroll | 0/4 | 0/4 | 4/4 |
| Layout and dialogs | 0/4 | 0/4 | 4/4 |
| Svelte interactions | 0/4 | 0/4 | 4/4 |

**1/26 model replays.** Metal reached its allocation limit after preserving 23 answers. Only the three unfinished requests were run in a separate batch. The fresh panel used periodic cache cleanup from the start. The replay has no influence on the first-pass score.

**26/26 independently written repairs.** All passed the original grading paths, with 122 observations and 371 checked frames. Those solutions are excluded from training and model scores. [Compare the captured states and inspect all source files](review.html). [Inspect the actual model submissions](submissions.html).

Six fresh completions reached the output cap, five without a final answer. This includes four of the five Rust misses. The other Rust miss failed compilation. All 16 visual tasks failed. These results call for a change to the underlying model or inference strategy before a new blind run. Keep every task from this evaluation out of future training sets.

## Release verification

The versioned [V4 manifest](../../data/sakae_mini_v4_current.json) selects the [Round 5 launcher](../../runpod_v4_round5_pipeline.sh). It preserves the previous release and binds the integrated files to the pre-run benchmark lock. Use `WORKSPACE="$PWD" bash runpod_v4_round5_pipeline.sh --verify-only` from the repository with the pinned Python 3.13 environment. Verification reads files and checks schedules. The training decision is separate and fails closed.

- The merged release has 5,246 supervised rows, 547 validation rows, 1,897 preference pairs, 192 RL prompts and 268 portable images. All 31 additions and 16 pairs match their verified source bytes. The release was independently rebuilt and compared across 275 files.
- The supervised scan found zero flagged pairs in 13,757,635 comparisons. The preference scan found zero in 1,798,356. The batch scheduler separated 47 initial preference conflicts. These checks use specific similarity rules and do not establish semantic uniqueness.
- All three trainer dry runs passed. The longest supervised sequence measured 22,356 tokens. The longest preference pair measured 4,622. The disposable CPU rehearsal exercised 103 supervised rows, the full new preference batch, frozen reference checks and checkpoint reloads using a tiny model with a folded vocabulary. A full CUDA smoke test on this release remains unverified.
- The ten trusted Svelte routes passed strict checks, lint, production build and 50 keyboard interactions across five widths. Five WASM exports passed 1,286 typed-array checks from Node with wasm-bindgen 0.2.132. The project and regression suites passed 300 tests.

## What remains

The existing public-only diagnostic flagged 22 of 23 failed answers in the 36 supported tasks. It missed 1, flagged 0 valid answers and flagged 0 valid controls. It supplied no guidance during inference.

Three new Three.js pages requested remote packages despite the offline requirement. A separate [offline import adapter](../../runtime/v4_round5/offline.py) changed 4 saved files across both panels. 0 passed after that transformation. The results are diagnostic only. Button naming, keyboard behavior, reversal and reduced-motion behavior still need independent testing.

The release contains 3 supervised responses consisting of one standalone HTML fence. Six more [interactive studies](studies.html) are [staged separately](../../data/sakae_mini_v4_round5_studies/verification.json). Each passed the browser checks, failed with an intentional defect and passed tokenization and overlap screening. They were authored after the panel was sealed. A future merge needs a fresh lock, all trainer checks and a new unseen panel.

### Systems follow-up

All failing Rust and WASM briefs received [independent corrections](followup.json) after their original decisions. These additional files have no influence on the score or the active training package. The envelope calculation now uses unsigned magnitude to avoid overflow at −32,768. Its compiled WASM export matched the JavaScript reference for every signed 16-bit input across 12 block sizes, including zero and the maximum unsigned 32-bit length. The queue receiver now distinguishes disconnection from elapsed time and tests reuse after cancellation.

## Unseen failures

- **reserve** · Rust builds · Token cap reached. empty output
- **deadlines** · Rust builds · compile
- **detach** · Rust builds · Token cap reached. empty output
- **headroom** · Rust bug fixes · Token cap reached. empty output
- **requeue** · Rust bug fixes · Token cap reached. empty output
- **trimpeak** · WASM · test
- **cropname** · Shipping · Token cap reached. empty output
- **beacon** · 3D · locator.boundingBox: Timeout 2100ms exceeded.
- **rail** · 3D · locator.boundingBox: Timeout 2100ms exceeded.
- **vault** · 3D · locator.boundingBox: Timeout 2100ms exceeded.
- **gauge** · Motion and scroll · horizontal overflow. locator.click: Timeout 2100ms exceeded.
- **turbine** · Motion and scroll · control missing
- **terrain** · Motion and scroll · accessibility. labels. blocked operation
- **stacks** · Layout and dialogs · named modal. locator.evaluate: Timeout 2100ms exceeded.. endpoint visible initially
- **textile** · Layout and dialogs · named modal. blocked operation. dismiss
- **isles** · Layout and dialogs · dialog focus. dismiss. blocked operation
- **magnify** · Svelte interactions · Token cap reached. one requested code fence required
- **silence** · Svelte interactions · Compiler error — 'return' outside of function
- **sorter** · Svelte interactions · one requested code fence required
- **steps3** · 3D · one requested code fence required
- **zipper** · Motion and scroll · event_directive_deprecated. legacy_mode_deprecated. locator.click: Timeout 2100ms exceeded.
- **watchroom** · Layout and dialogs · Compiler error — Event attribute must be a JavaScript expression, not a string
- **snapline** · Svelte interactions · Compiler error — Valid event modifiers are preventDefault, stopPropagation, stopImmediatePropagation, capture, once, passive, nonpassive, self or trusted
