# V4 first-pass review

**Hold full training.** The sealed base-model run passed **6 of 32 tasks (18.75/100)**. A stricter check uncovered a defect in one credited TypeScript answer. The result measures Qwen/Qwen3.5-9B at revision `c202236235762e1c871ad0ccb60c8ee5ba337b9a`, before V4 training. Changing the corpus does not change those weights. No promoted model, cloud host, full training or CUDA job was used.

## What changed

- Rebuilt and verified eight Rust, two Svelte and six TypeScript shipping examples. The two visual examples ran through 13 browser scenarios. The [active receipt](../../data/sakae_mini_v4_ready/V4_APEX_CORPUS_RECEIPT.json) records all 16 IDs and evidence hashes. The first 5,199 SFT rows remain byte-identical. The active set contains **5,215 SFT training rows, 547 validation rows, 1,881 preference pairs and 192 reinforcement learning prompts**. The latter three files retained their hashes.
- Reproduced all 27 prior first-pass failures, then wrote and tested [27 corrected files](fixes/) against the original checks. The original answers and scores remain intact. The corrections stay outside the corpus and contribute **zero model points**. See the [repair ledger](repairs.json) and [browser captures](renders.html).
- Required the full-training launcher to check the [sealed first-pass decisions](../v4_firstpass_gate.json) against the model revision, corpus receipt, skill counts, unique prompts and submissions. Missing or unsuccessful decisions block full training. The packaged check rejected 6/32. The separate verification and disposable smoke modes remain available.

## Direct model results

The fresh panel was sealed before inference. Each task received one greedy completion from the local BF16 base, with thinking disabled, a 6,144-token limit, no system examples, previous turns, retrieval, repair feedback or retries. The two tool tasks provided their tool schemas. The tests never executed the requested tool calls.

| Skill | Original failures corrected by maintainer | Fresh model passes |
|---|---:|---:|
| Rust builds | 4/4 | 0/4 |
| Rust bug fixes | 4/4 | 0/4 |
| WebAssembly | 2/2 | 1/2 |
| TypeScript fixes | 1/1 | 1/2 |
| Shipping decisions | 4/4 | 2/6 |
| Tool use | No prior misses | 2/2 |
| Three.js 3D | 3/3 | 0/3 |
| Motion and scrolling | 3/3 | 0/3 |
| Responsive dialogs | 3/3 | 0/3 |
| Svelte state | 3/3 | 0/3 |
| **Total** | **27/27** | **6/32** |

All 64 good and broken controls produced the expected decisions. The [panel lock](../../evals/blind/lock.json) covers the data, runner, prompts and graders. Maximum token five-gram overlap was 0.563 across the screened sets and 0.123 against the earlier panel, below the 0.80 cutoff. This screen cannot establish absence from the original model's pretraining or guarantee conceptual novelty. These 32 tasks now belong to the regression set.

The [score record](scores.json) binds each run to the prompts and grades. The 162 model frames came from 68 observations. The original failure replays yielded 174 frames from 82 observations. The corrected files produced 279 frames from 95 observations, including 30 reduced-motion checks. Three.js ran in Chromium with software WebGL. Other visual tracks used Chromium, Firefox and WebKit, with 360 and 1280 pixel layouts and a separate reduced-motion mobile run. The visual checks measure rendering, interaction and accessibility conditions. Human review remains necessary for composition and taste.

## Failure analysis and next priorities

1. **Rust and WASM.** Four answers hit the generation limit. The independent compiler pass found unclosed delimiters, repeated imports, wrong result types and invalid ownership or API usage. The sealed worker incorrectly matched `unsafe` in a comment on `output`. Compiling the same source with Rust's unsafe-code prohibition and the original witness still failed. The `codec` tests passed but compiler warnings failed the contract. The `mirror` WASM submission had an unresolved vector type. Prioritize short complete library files, concrete API signatures, exact boundary tests, warning-free builds and exported bindings. Preserve the positive and negative examples for compiler feedback.
2. **Shipping and bug fixes.** The model rejected all three clean files in the primary panel. The three unnecessary replacements passed the local behavior tests. The layer repair still failed to flip a stored false value. The tick repair kept the original exact-boundary error. On `immutable` the frozen test accepted an unchanged outer array for a missing index. A supplemental fresh-array assertion failed. The published 6/32 stays frozen. **Only five of those six passes survived the additional check.** Future checks should verify aliasing for out-of-range indices, clean verdicts, absent keys and exact endpoints.
3. **3D, motion and layout.** All three 3D pages attempted CDN imports despite the offline contract. The SVG boat tried an external GSAP script. Two motion pages and a dialog imported GSAP as an unavailable module. Two other dialogs imported a default export from Three.js. Assess local module resolution and dependency-free cases before evaluating composition. The corrected gallery demonstrates visible perspective geometry, interrupted reversals, immediate reduced-motion endpoints, scroll reversal, modal focus restoration and reopening.
4. **Svelte.** All three primary Svelte answers failed compilation. The faults were an unsupported event modifier, an invalid script closing tag and an import in the wrong scope. The three corrected components passed Svelte checking with TypeScript 7.1.2 with zero errors and warnings. Keep scope, handler syntax and live status regression cases in the browser checks.

## How closely the benchmark matches the project

A [literal scan of all 5,215 SFT answers](coverage.json) found 628 rows with fenced Svelte, 66 with Three.js imports, 11 with GSAP calls, five with `.showModal(` and zero with fenced HTML. The nine standalone HTML briefs and the compact two-key shipping verdict are transfer tests. The project also uses Svelte files and a five-key review protocol. Literal matches measure answer format and can include quoted defective code. They do not measure ability.

### Independent check in project formats

A further [six fresh briefs](../../evals/stackprobe/briefs.jsonl) used the same model and one direct attempt with no examples or retries. Four requested Svelte components and two used the five-key shipping protocol. The panel passed 12 positive and negative controls. The highest measured overlap with either earlier panel was 0.052 or less. This separate diagnostic scored [0/6 under its strict checks](stack.json). It does not change the primary score.

All four components compiled, producing 19 warnings and 50 browser captures. The windmill called a missing GSAP method. The bridge had an undefined keyboard handler. The recipe page failed at runtime on a store operation. The player toggled but failed contrast and deprecation checks. Specifying the stack alone did not resolve the quality issues.

The clean stroke test received malformed JSON. The exhibit review identified the correct defect and supplied a correct patch. The scorer expected a null escalation reason on a FAIL decision, a convention the brief did not spell out. Its assertion runner also assumed inline code. A [separate diagnostic](patch-diagnostic.json) supplied the requested test globals and inlined the local import. Both the hidden contract and the model's six assertions failed on the original implementation and passed on the patch. Treat this as a successful functional repair with a protocol mismatch. Future briefs should specify the null rule and support module-based regression tests.

## Local release verification

- All 275 candidate files matched the reproducible rebuild. [Processor replay](../v4_ready_tokens.json) covered train, validation, preferences, reinforcement prompts and 340 image positions. No SFT rows were filtered. The [similarity gate](../../data/sakae_mini_v4_ready/similarity.json) recorded zero prompt edges in both scans of 7,288 training prompts and no near matches against 382 frozen prompts.
- [Trainer dry runs and browser build](../v4_ready_runs.json) passed all three stages, eight app scenarios, 203 project tests, 21 active grader tests and 14 positive plus 14 negative red-team controls. The underlying corpus replay passed 307 Rust crates, 64 WebAssembly checks, 1,782 TypeScript blocks, 1,829 original preference pairs and 516 shipping contracts. These underlying counts cover the base layer. The final combined corpus has separate validation and dry-run records.
- The [CPU rehearsal](../v4_additions_cpu.json) exercised all 72 additions in five batches, including 8,875 supervised labels for the latest 16. It used a tiny disposable network with a folded vocabulary. No model weights were saved. CUDA and actual V4 training remain untested.
- Four new evidence checks and 11 first-pass integrity tests passed. A separate historical run that included those 11 first-pass tests had 23 passes, one failure and one skip. The live-session regression could find none of its named files in `~/.forge-acp/sessions`. The sibling `forge-27b-v1/v1/evals/benchmarks/eval_44_bundle_v2.jsonl` was absent. The tests and expectations remain intact.
- The separate 24-test pipeline suite passed with the original v2 and v10 fixtures copied from Git revision `5900511` to a disposable directory and the missing locked WebAssembly crates cached. An additional 22 old corpus tests yielded one pass and 21 failures because the original release_v1, v7 and v8 data, trainer configs and `SAKAE_LOCK.json` were absent. No replacement fixtures were fabricated and no historic corpus was restored to the active tree.
- The [local package](../../exports/sakae-mini-v4-practice-integrated.tar.gz) has 1,053 files. SHA-256 is `28fb2e1f5e48d298647f3a05694b8b36a24924bee6a84e9f5b36990b6df8288b`. Extraction, the 539-file preflight, the packaged launcher in verification mode and the independent rejection check passed.


## Rechecking the evidence

The [evaluation archive](../../exports/v4-blind-local-evidence.zip) contains raw submissions, task and grader locks, before and after source identities, the control outcomes, compiler diagnostics and captured frames. The package and archive contain no model weights. Use the pinned project environment from the repository root.

```sh
python evals/blind/evidence.py
python evals/firstpass/history.py
python pipeline/v4_preflight.py
python pipeline/v4_firstpass_gate.py
```

The last command must exit unsuccessfully for this release. The archive checker validates CRCs, content hashes, in-project files and frame mappings. The live run additionally checked tokenizer input hashes against the locally verified model. Recomputing those hashes needs the pinned snapshot. The [workspace inventory](evaluated-files.json) distinguishes full decodes and syntax checks from files that received only a hash. It excludes temporary builds, dependency trees, skills and hidden files.

