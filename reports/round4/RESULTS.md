# V4 local first-pass audit

**Training remains blocked.** The pinned BF16 Qwen3.5-9B base passed 12 of 38 new requests (31.58%). It passed 11/32 on the primary panel and 1/6 on the separate project-format panel. The required result is 32/32 plus 6/6. The strict command exited with status 2 as intended. There is no trained V4 checkpoint in this experiment. No training, weight update, deployment, RunPod job or external corpus transfer took place.

[Open the offline review book](review.html) to inspect each brief, original final answer, grader evidence and passing control. The book also contains mobile and desktop captures of the three independent Svelte lessons.

| Track | Primary | Project format | Combined |
|---|---:|---:|---:|
| Rust implementation | 0/4 | — | 0/4 |
| Rust repair | 2/4 | — | 2/4 |
| WASM32 | 0/2 | — | 0/2 |
| TypeScript repair | 1/2 | — | 1/2 |
| Two-field shipping decisions | 6/6 | — | 6/6 |
| Tool invocation | 2/2 | — | 2/2 |
| Three.js | 0/3 | 0/1 | 0/4 |
| Motion and scrolling | 0/3 | 0/1 | 0/4 |
| Layout and dialogs | 0/3 | 0/1 | 0/4 |
| Svelte interaction | 0/3 | 0/1 | 0/4 |
| Five-field release review | — | 1/2 | 1/2 |

## What failed

- **Visual work.** Two Three.js documents referenced external assets in offline jobs. One tried to measure a missing element. Three Svelte deliveries used HTML fences. Other responses used invalid Svelte identifiers and options, duplicate scripts, undefined variables, or a nonexistent GSAP method. Missing modal focus, labels, dismissal, scroll range and activation also caused failures. No visual submission passed all functional requirements. This run cannot establish a design-quality ranking.
- **Systems work.** Four Rust submissions failed compilation. Examples include a public function hidden in a module, an incorrect nested option, misplaced documentation comments and conflicting borrows. Two more exhausted 12,288 tokens without a final answer. Both WASM submissions failed native compilation on numeric conversion or dereference errors. Neither earned export credit.
- **Repairs and release reviews.** One array operation rounded fractional indices and accepted invalid destinations. The strict review identified the bug and suggested the correct arithmetic, but supplied string findings and a non-runnable regression body that swallowed exceptions. The six simpler shipping passes cannot establish readiness for a full review.

## What changed

1. Compared four decoding profiles on the same 18 previously used development briefs. The native profile scored 4/18, the earlier capped profile 3/18 and both direct profiles 1/18. A stack context and a compiler-informed revision each scored 1/18 on separate assisted passes over those briefs. The one-case lead is weak evidence. Only the selected native profile was used on fresh briefs. See [selection](selection.json), [assisted results](assisted.json) and [revision results](revision.json).
2. Corrected the local Rust grader so fenced Rustdoc examples reach the compiler. Five parser controls passed. This changed one historical native result from failure to pass. All profiles were compared under the corrected policy before locking the new run.
3. Added optional [offline diagnostics](../../runtime/v4_local/contract.py). The [initial checker](diagnostics.json) flagged 21/26 observed failures. After examining the misses, I added checks for crate-root exports, offline page execution, heading and button contracts, and a warning about index coercion. The [extended checker](public_contracts.json) flagged 26/26 saved failures. There were no alerts on the 10 passing file submissions, 36 positive controls or 13 additional lessons. It skips the two tool requests. This is post-hoc regression coverage. The checker supplies no repairs, and the index warning is a heuristic. It was never fed to the unseen run.
4. Prepared a [separate candidate](../../data/sakae_mini_v4_round4_candidate/verification.json) with 31 supervised additions and 16 preference pairs. Active training files and release locks remain unchanged. The candidate has no promotion or training authorization.

## Candidate evidence

- Verified 18 previously staged exercises against their original archive. Added four original Rust builds, four Rust fixes, two WASM exports and three Svelte components. All 13 additions passed, and all 13 mutations failed. Rust ran in the isolated offline compiler. The two WASM positives passed native tests and an export check. This does not measure JavaScript execution of the WASM bindings.
- The [optics](../../evals/round4/showcase/optic.svelte), [river](../../evals/round4/showcase/basin.svelte) and [print](../../evals/round4/showcase/folio.svelte) lessons cover an interruptible 3D inspection, pinned scroll artwork and keyboard dialog restoration. Their final versions passed Svelte checking with warnings treated as errors, lint, production build, server rendering, hydration and 15 interactions at widths 320, 390, 768, 1280 and 1920. Positives and mutations produced another 42 browser observations. The 3D checks use Chromium software WebGL. Motion and layout also run in Firefox and WebKit. These are machine checks and a limited visual review.
- The 16 new preference pairs use the project’s strict five-field review format. Eight reviews accept clean files and eight supply a fix. The prescribed clean JSON answer repeats. All 32 alternatives passed schema checks. All 16 chosen programs passed behavior and all 16 rejected programs failed behavior. Every proposed regression assertion was also run before and after patching, including deliberately incorrect assertions in rejected reviews. Those 64 browser decisions are recorded separately.
- On the frozen model, [teacher-forced verdict likelihood](likelihood.json) favored PASS for 1/8 clean reviews and FAIL for 7/8 defective ones. Whole-answer total and mean likelihood favored the short PASS response throughout. Neither measure is a generated-answer score.
- Actual SFT and DPO encoding preserved every new target and terminal token. The SFT additions supply 16,740 supervised tokens. A temporary merged copy contained 5,246 train, 547 validation, 1,897 preference and 192 RL rows. The temporary DPO file passed validation with zero invalid pairs. The five-token Jaccard audit found no joint prompt-and-answer neighbors at 0.80 or above in either training split. The same 114 validation rows as before remain excluded from independent evaluation, leaving 433. Lexical screening cannot establish semantic uniqueness or rule out pretraining exposure.

## Measurement boundary

The [sealed runner](../../evals/round4/lock.json) used revision `c202236235762e1c871ad0ccb60c8ee5ba337b9a` on an Apple M3 Ultra. The profile used the [published Qwen3.5-9B configuration](https://huggingface.co/Qwen/Qwen3.5-9B) for general reasoning, with temperature 1.0, top-p 0.95, top-k 20 and presence penalty 1.5. The local cap was 12,288 tokens per request. Generation took 764.6 seconds. There was one attempt per brief, no system context, example, hints, compiler feedback, repair or routing. Tool definitions were supplied only for tool requests. The [screen](overlap.json) covers active data, earlier prompts, prior practice and frozen evaluations. The new panel now belongs to regression testing.

The [runtime comparison](parity.json) matched the top token at 172/172 positions across six historical inputs for CPU Transformers BF16 and streamed MLX BF16. Mean KL was 0.000463 and maximum KL was 0.01314. Three of four greedy 32-token probes matched exactly between batched and individual runs. One diverged after five tokens. This limited check establishes neither exact numerical equivalence nor a GPU speed comparison.

The 76 grader controls produced 706 verified frames. The [first-pass decisions](scores.json) include 72 browser observations and 165 frames. Capture counts vary because malformed files and compile failures stop early. The [prior panel](../round3/RESULTS.md) used different tasks. Changes across panels cannot establish a model improvement. There is no matched Astra comparison.

## Reproduction and release decision

203 active project tests, 46 existing evaluator tests and 16 new tests passed. The active preflight checked 539 files. The existing release gate still rejects its independent sealed 6/32 record. The [version ledger](../v4_registry_versions.json) matched 98 pins at the December 31, 2026 cutoff, including its Node LTS policy. This comparison uses the saved registry evidence. It does not establish that every transitive dependency is the newest release. The [file inventory](evaluated-files.json) distinguishes syntax, data, image, tensor and hash-only checks. It excludes dependency and temporary build directories, hidden files and skills. Legacy model tests were outside the active run.

From the repository root in the project environment, the first command verifies the archive offline. It checks the workspace, earlier evidence, file digests, scores, controls, frames, examples and reports. The final command is expected to block training.

```sh
python evals/round4/evidence.py
python -m pytest -q evals/round4/test_round4.py
python pipeline/v4_preflight.py
python pipeline/v4_firstpass_gate.py
```

For a separate advisory review, pass a public request and the original response. The Rust mode requires the local compiler image. HTML mode requires the project Playwright browser. Empty findings never grant release approval.

```sh
python runtime/v4_local/contract.py html --brief request.txt < response.txt
```

Keep the 38 answers and grader controls out of training. A future unassisted run requires fresh briefs. If 100% must be achieved before any weight update, the strongest remaining comparison is a different compatible base under the same constraints. Staging examples alone cannot change the current weights. No larger GPU can establish model quality without a matched evaluation.

