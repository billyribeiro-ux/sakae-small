# Sakae Mini V4 · Round 6

**Training blocked.** The unmodified BF16 base passed 12/38 first attempts (31.58/100). It passed 12/32 primary tasks and 0/6 project tasks. The threshold remains 38/38.

## What the model produced

The run used Qwen/Qwen3.5-9B revision `c202236235762e1c871ad0ccb60c8ee5ba337b9a` on NVIDIA H100 NVL. Each brief received one answer with only the user request and applicable tool definitions. No system instructions, examples, runtime hints, compilation feedback or second attempts were provided. Generation used a fixed seed, a 24,576-token limit and a repetition penalty of 1.04 over the last 256 generated tokens. Scoring took place locally after each answer was captured.

The [sealed protocol](../../evals/round6/lock.json) fixes the 38 tasks, 76 accepted and rejected controls, grader, model inputs and corpus. Maximum five-token Jaccard overlaps were 0.493 in the corpus and benchmark screen and 0.521 against previous prompt panels. The cutoff was 0.80. This checks separation from local data. Upstream pretraining exposure is unknown.

| Area | Unseen first pass | Earlier failures on H100 |
| --- | ---: | ---: |
| Rust builds | 2/4 | 0/1 |
| Rust bug fixes | 1/4 | 0/2 |
| WASM | 1/2 | 0/1 |
| TypeScript bug fixes | 2/2 | — |
| Agent actions | 2/2 | — |
| Shipping | 4/6 | 1/1 |
| Project review | 0/2 | — |
| 3D | 0/4 | 0/4 |
| Motion and scroll | 0/4 | 0/4 |
| Layout and dialogs | 0/4 | 0/4 |
| Svelte interactions | 0/4 | 0/4 |

The [H100 replay](retry.json) passed 1 of 21 completed briefs. The time limit interrupted deadlines, detach before an answer arrived. A [separate run](local-replay.json) on Apple M3 Ultra with MLX completed those two tasks and passed 0/2. It used the same pinned BF16 weights, public prompt IDs, nominal sampling parameters and token cap with a different runtime and batch. Neither replay contributes to the fresh score. The [archived responses](submissions.html) include each final answer and verdict as inert text. No V4 weight update, training job or deployment occurred. This experiment cannot establish V4 performance after training or superiority to another model.

## Interrupted session and recovery

The original Mac replay saved `detach` and logged progress through step 9,728. It left no final answer for `deadlines` and no completion receipt. A separate rerun used the original two-item batch, seed, tokenizer, weights and sampler. The request packet, run metadata and entire `detach` answer file matched byte for byte, including its token sequence hash. The original answer was retained. Only the missing answer and completion receipt were copied from the rerun. Run time and peak memory in the local receipt describe that rerun. The [archive verifier](../../evals/round6/evidence6.py) checks both logs and the copied files.

| Local replay | Generated tokens | Finish | Isolated grade |
| --- | ---: | --- | --- |
| deadlines | 14207 | stop | compile |
| detach | 6564 | stop | compile |

## Training decision

The [current gate](../../evals/round6/release6.py) requires all 38 unaided first attempts to pass before training. The [launcher](../../runpod_v4_round6_pipeline.sh) also requires a disposable CUDA rehearsal with successful Rust build and repair groups and a verified policy update. The [dry runs](runs.json) and CPU checks test the training software. Changing the dataset cannot change the responses of the unmodified base.

The base failed all 16 visual tasks in [Round 5](../round5/fresh.json) and all 16 in [Round 6](fresh.json). The panels and runtimes differ. All 38 fresh Round 6 generations reached a stop token. Raising the token limit alone would leave these completed answers unchanged. Prioritize an independently evaluated candidate that can deliver offline interactive code. Keep these known failures as regression cases and freeze new prompts and controls before another first-pass claim.

## What was fixed and verified

The [23 prior repairs](review.html) passed 121 browser observations where applicable, plus Rust and WASM checks. All 26 [fresh failures](followup.json) have separate authored corrections verified by the original tests. The original submissions remain unchanged. Neither repair set appears in training or contributes to the score.

The [visual index](index.html) links to a tested [offline viewer](preview.html) that includes all six activated lessons, four prospective examples, 16 prior visual fixes and 16 fresh visual fixes. Two independent SvelteKit builds covered 14 routes and 70 keyboard interactions at 320, 390, 768, 1280 and 1920 pixels. All 355 regression and inference tests passed. The viewer passed 208 interactions offline at two widths with Chromium, WebKit and Firefox. WebGL scenes used Chromium with software rendering. These checks exercise functional behavior and do not establish aesthetic quality on real devices.

The WASM audio envelope repair handled the signed minimum and avoided overflow during chunking. Its real JavaScript export passed 1,104 typed-array cases. The new zero-crossing repair also passed 9,841 JavaScript calls covering all combinations of the signed minimum, silence and signed maximum through length eight. The Cargo and browser checks are bound to each source file and retained test record.

Initial diagnostics identified 22 of the 26 new failures. Review after scoring added checks for premature slice advancement, unjustified changes to rounding boundaries and input validation outside stated preconditions. The rebuilt diagnostics were tested against retained submissions and accepted controls. They cannot be used as a new first-pass score.

* Fresh diagnostics flagged 26/26 failures. Alerts on accepted submissions numbered 0, with 0 alerts on clean controls.
* Previous diagnostics flagged 23/23 failures. Alerts on accepted submissions numbered 0, with 0 alerts on clean controls.

The optional offline module adapter changed two of nine new HTML submissions. Both still failed behavior checks. Fixing imports alone was insufficient.

## Training material

The [versioned release](../../data/sakae_mini_v4_round6.json) includes 5,252 supervised rows, 547 validation rows, 1,897 preference pairs and 192 reinforcement prompts. The previous 5,246 examples are byte-identical at the start of the new file. All six appended visual lessons are active and retained in the core set. Both the positive and deliberately broken versions were retested in 84 browser runs with 302 captured frames. All three trainer dry runs passed. A disposable reduced-vocabulary CPU model exercised losses for 109 recently added SFT rows and 16 earlier preference pairs. The required full-size host training smoke remains outstanding.

The [coverage scan](coverage.json) counts literal markers in visible training targets. These are direct occurrences, not a semantic inventory.

| Marker | SFT targets | Preferred DPO targets |
| --- | ---: | ---: |
| HTML fence | 9 | 0 |
| WebGLRenderer | 62 | 0 |
| GSAP to or timeline | 10 | 0 |
| showModal | 11 | 1 |

The [four prospective visual preferences](../../data/sakae_mini_v4_round6_candidate/verification.json) remain outside this frozen release. Each contains an executable solution and a minimal defect. They cover a hinged 3D fan, a reversible pen plotter, a scroll-controlled sailing scene and an accessible field-guide dialog. Maximum overlap measured 0.246 against training and benchmark inputs and 0.274 against the other screened work. All four encode with the pinned trainer. A temporary 1,901-pair file passed format validation. All four new pairs yielded finite losses in a separate tiny CPU probe with a frozen reference.

An intentionally broken boat animation passed the frozen image-difference test because the background moved. The [additional motion audit](scroll.json) measured the subject at eight points along a forward and reverse scroll, including reduced motion. It accepted 48 good runs and rejected 12 broken runs. The existing grade was retained. Future panels should add subject-specific movement checks before sealing.

## Resource use and reproducibility

The [A100 setup](initial-hardware.json) stopped before inference. The [H100](hardware.json) used the same prompt tokens and controls. Both receipts record termination. Together the two sessions cost an estimated $2.65 at the recorded rates, including setup and shutdown. Final billing can differ.

The two retired V3 exports were removed on request. Their original receipts were retained in [the retirement record](retired/removed.json). The source adapter remains available. Neither deployment was used as the base for this test.

Run `python3 evals/round6/evidence6.py` in the project environment to verify the archive and reconstruct decisions. Run `WORKSPACE="$PWD" bash runpod_v4_round6_pipeline.sh --verify-only` for the versioned launcher preflight with Python 3.13. The historical V4 manifest and its launcher remain frozen for reproducibility.

## Failure register

| Brief | Area | First recorded issue | Authored repair |
| --- | --- | --- | --- |
| flight | Rust builds | compile | [flight.rs](../../evals/round6/followup/flight.rs) |
| foldclip | Rust builds | compile | [foldclip.rs](../../evals/round6/followup/foldclip.rs) |
| readchunk | Rust bug fixes | test | [readchunk.rs](../../evals/round6/followup/readchunk.rs) |
| lane | Rust bug fixes | compiler_warning | [lane.rs](../../evals/round6/followup/lane.rs) |
| handles | Rust bug fixes | compile | [handles.rs](../../evals/round6/followup/handles.rs) |
| polarity | WASM | compile | [polarity.rs](../../evals/round6/followup/polarity.rs) |
| buckets | Shipping | wrong release decision or missing replacement | [buckets.json](../../evals/round6/followup/buckets.json) |
| baseline | Shipping | wrong release decision or missing replacement | [baseline.json](../../evals/round6/followup/baseline.json) |
| cargo | 3D | locator.boundingBox: Timeout 2100ms exceeded. | [cargo.html](../../evals/round6/followup/cargo.html) |
| scope | 3D | locator.boundingBox: Timeout 2100ms exceeded. | [scope.html](../../evals/round6/followup/scope.html) |
| pages | 3D | locator.boundingBox: Timeout 2100ms exceeded. | [pages.html](../../evals/round6/followup/pages.html) |
| plunger | Motion and scroll | live GSAP tween | [plunger.html](../../evals/round6/followup/plunger.html) |
| radar | Motion and scroll | activation | [radar.html](../../evals/round6/followup/radar.html) |
| shaft | Motion and scroll | ScrollTrigger is not defined | [shaft.html](../../evals/round6/followup/shaft.html) |
| clayroom | Layout and dialogs | external request | [clayroom.html](../../evals/round6/followup/clayroom.html) |
| hangar | Layout and dialogs | named modal | [hangar.html](../../evals/round6/followup/hangar.html) |
| plum | Layout and dialogs | accessibility | [plum.html](../../evals/round6/followup/plum.html) |
| onion | Svelte interactions | compile: Attribute shorthand cannot be empty | [onion.svelte](../../evals/round6/followup/onion.svelte) |
| freeze | Svelte interactions | event_directive_deprecated | [freeze.svelte](../../evals/round6/followup/freeze.svelte) |
| spacing | Svelte interactions | a11y_role_has_required_aria_props | [spacing.svelte](../../evals/round6/followup/spacing.svelte) |
| glasshouse | 3D | one requested code fence required | [glasshouse.svelte](../../evals/round6/followup/glasshouse.svelte) |
| sliderule | Motion and scroll | compile: A component can have a single top-level `&lt;script&gt;` element and/or a single top-level `&lt; | [sliderule.svelte](../../evals/round6/followup/sliderule.svelte) |
| tailor | Layout and dialogs | a11y_accesskey | [tailor.svelte](../../evals/round6/followup/tailor.svelte) |
| filltool | Svelte interactions | compile: Expected token if | [filltool.svelte](../../evals/round6/followup/filltool.svelte) |
| mscheck | Project review | verdict or review protocol | [mscheck.json](../../evals/round6/followup/mscheck.json) |
| bands | Project review | missing evidence, patch or regression | [bands.json](../../evals/round6/followup/bands.json) |
