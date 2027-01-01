# V4 first-response evaluation

**Decision — hold training.** The requested perfect unaided score was missed. The tested weights were the pinned BF16 Qwen3.5-9B base on Apple M3 Ultra. No V4 weights were trained. Neither production export was used. The evaluation was local and no cloud instance was started.

## What was fixed

The four failed submissions from the previous guided experiment were reproduced on the original isolated compiler image. Each corrected file matches the historical correction byte for byte. All four changed from failure to full reward when replayed. The original first-attempt record remains unchanged.

| Original issue | Verified change |
| --- | --- |
| Moved shared semaphore | [Clone the handle for the router](repairs/shared_handle.diff) |
| Permit released before asynchronous work | [Hold the guard for the full operation](repairs/scope_guard.diff) |
| Callback returned unit on success | [Complete the result](repairs/async_output.diff) |
| Map key consumed before reuse | [Mutate through a single entry](repairs/single_entry.diff) |

[Source hashes, diagnostics and isolated replay outcomes](repairs/checks.json) document these repairs. They establish correctness for those four files. They cannot change a future generation from an unchanged model.

## Fresh tasks

The 32 project holdouts use one greedy completion each. All 32 encoded requests are distinct. Each task has a positive and negative control. The finalized grader accepted all 32 functional controls and rejected all 32 faulty controls. The initial harness blocked an import emitted by the installed Svelte compiler. This was corrected and all affected controls retested before locking and running the panel.

| Area | Passed | Main finding |
| --- | ---: | --- |
| Rust builds | 0/4 | All four failed Cargo. Some answers introduced different public APIs. |
| Rust bug fixes | 0/4 | Three failed to compile against the requested interface. One passed the tests but produced four warnings. |
| WASM | 0/2 | Both built for WASM separately. Both failed the behavioral tests, including tests supplied in their own answers. |
| TypeScript bug fixes | 1/2 | The failed response reached the 6,144-token cap without closing its code block. |
| Shipping | 2/6 | Two false alarms on clean changes, a boundary regression and a patch with a syntax error. |
| Agent actions | 2/2 | Exact tool and argument matches. Tool requests were never executed. |
| 3D | 0/3 | External imports prevented initial rendering on all three tasks. |
| Motion and scroll | 0/3 | Horizontal overflow, malformed file delivery and missing interaction. |
| Layout and dialogs | 0/3 | Failures included modal naming, focus and dismissal. |
| Svelte interactions | 0/3 | One component passed all nine interaction scenarios but used deprecated syntax. Two had additional failures. |
| **Total** | **5/32** | **15.625/100** |

The grader recorded 85 browser observations including TypeScript behavior and 174 original screenshots. [The render review](renders.html) separates original frames, diagnostic copies and practice examples. Missing submissions and compiler failures still count. Zero-warning grading for Svelte is a strict project criterion. The original text visibility heuristic can see strings with zero opacity. Follow-up probes checked opacity and viewport bounds, retaining the original results. The selected accessibility rules cover only part of accessibility. Artistic merit and device frame rates remain unmeasured.

When external imports were redirected locally in separate copies, all three 3D submissions drew frames. The clasp still failed to reverse and interfered with its button. The orbital scene tried to assign to a read-only rotation. The screen missed the perspective projection check. The scroll story raised a scene API error. Those substitutions never reached the input prompts or the score.

## Established benchmarks

| Suite | Result | By area |
| --- | ---: | --- |
| Bench 200 | 65/200 | Rust 0/40, WASM 6/10, Svelte 4/35, SvelteKit TS 0/15, agent 47/50, auditor 8/50 |
| Stack 100 | 25/100 | Motion 0/25, Drizzle 5/25, graphics and WASM 5/25, IDE 15/25 |

These 300 original tasks retain their existing messages and rubrics. They yielded 296 distinct tokenized requests. Five identical truth-stop prompts were each counted as a pass by the official metric. All 25 IDE requests were distinct and measured 12,955 to 13,137 tokens despite the 20k suite label. Six frozen answers reached their output limit. These results do not establish performance on unseen real-world work.

The independent Cargo pass found 39 failing Rust builds and one missing complete source block. Repeated failures involved unsupported library APIs, type mismatches and absent serialization or TypeScript traits. Of 15 WASM files across both benchmarks, 11 compiled independently. Compilation alone cannot verify behavior. The motion rubric recorded 22 Svelte compile errors, two missing blocks and one warning failure. Of 50 auditor outputs, 10 failed JSON parsing, 25 failed the response contract, and seven incorrectly approved defective changes. Eight clean approvals passed.

## Stress replay and open work

The separate stress replay scored 1/3 on inputs of 20,399 to 20,492 tokens. The attachment read matched. The Drizzle project and post-plan continuation failed because required files or configuration were absent. Like the established benchmarks, the stress replay retains its original system messages. Requested tool calls were evaluated as data.

The 12 existing open briefs are retained for review without turning subjective design judgments into scores. The museum preview showed literal spacing tokens in the headline. The chair guide requested remote modules and rendered controls around an empty stage. One component requested an unavailable charting package, a fourth failed Svelte event syntax, and the ocean scene reached its output cap without closing the code block.

Thirteen complete HTML or Svelte blocks were passed through the component probe. Nine compiled and seven bundled. Standalone Chromium probes recorded errors in six of 21 viewport runs. Only three of nine JS or TS blocks passed the isolated TypeScript check. The Axum and streaming WASM sources both failed the pinned compiler environment, including unsupported imports for the configured crates. The chair HTML separately failed to resolve the simplex-noise module. The WebGPU component declared onMount twice. These are block-level checks. They do not establish a complete PostgreSQL transaction, deployed release, or hardware GPU test.

For the open file-import task all three browsers observed zero file reads after two selections. The handler never invoked the preview function. A [separate repaired component](importer/Preview.svelte) invalidates obsolete reads, restores same-file selection and discards results after navigation. [All 15 checks](importer/replay.json) passed across Chromium, Firefox and WebKit. This post-score repair is excluded from training.

## Controls and reproducibility

- The active local suite passed 227/227 including 11 new integrity checks. The locked release preflight verified 529 files and the receipt for 5,199 SFT training rows, 547 validation rows, 1,881 preferences and 192 RL prompts.
- A broader historical sweep returned 228 passes, one failure and one skip. The replay for old live failures had no source sessions under `~/.forge-acp/sessions`. The 44-case external sibling bundle was also absent. The two suites overlap. Do not sum these test counts.
- Exact model input hashes are checked against the local tokenizer. A separate forward pass compared up to the first 48 tokens on the 31 fresh outputs whose full text re-encoded to the recorded token hash. Of 1,435 positions, five were a second choice by 0.125 logit under single-input scoring. The remaining positions tied or matched the maximum. One output had a different token segmentation. This is a limited numerical check, with no regenerated completion or reassigned credit.
- Near-copy screening used normalized five-token Jaccard at 0.80. The maximum observed similarity for the fresh prompts was 0.627, between two new briefs. The screen cannot prove semantic novelty or rule out exposure during external pretraining.

## Practice material and decision

[Sixteen candidate examples](../../data/sakae_mini_v4_firstpass_candidate) are staged outside the locked release. Eight Rust examples passed nine tests with all eight mutations caught. Two Svelte and TypeScript visual examples passed 13 browser scenarios with no compiler errors or warnings. Six TypeScript review and repair examples each distinguish a defective implementation from a working one. The training encoder retained each complete target. The maximum observed five-token similarity across the candidate comparison groups was 0.272. These are authored controls and practice data. They receive no model credit.

First priority is faithful implementation of the requested public interfaces with the pinned crate features. Next priorities are offline package resolution, motion lifecycle and reversal, keyboard focus, and release decisions tested against executable regressions. Keep this evaluation bank outside all training sources. Reassess any future candidate on a new independent panel. No evidence here supports promoting the current base, awarding 100/100, or declaring parity with another model.

See [machine-readable scores](scores.json), [evaluation procedure](../../evals/firstpass/README.md), and [archive checksums](evidence.json).

