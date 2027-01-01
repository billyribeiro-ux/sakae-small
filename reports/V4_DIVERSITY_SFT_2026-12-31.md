# V4 supervised corpus review · December 31, 2026

**Historical release.** See the [subsequent implementation audit](V4_PATTERN_AUDIT_2026-12-31.md) for the current package. This entry describes the earlier release. Training, export, deployment and promotion have not started. The [archive](../exports/sakae-mini-v4-diverse.tar.gz) contains the active training view, its reproducible inputs, verifiers and evidence. The [SHA-256 file](../exports/sakae-mini-v4-diverse.tar.gz.sha256) identifies this build. The earlier archive remains available.

## What changed

The [row ledger](v4_variety.json) records the previous and new ID, source and destination groups, former degree and canonical content hashes. In the original cohort of 1,475, I rewrote 1,075 and kept 400 representative examples whose former peers were replaced. An extra scan that removes media paths and normalizes source filenames uncovered five additional pairs. I rewrote one example from each pair. One of those five was already in the original cohort, so the total is 1,079 replacements. All 4,064 other rows retain their exact bytes.

| Measure | Prior combined V4 | Current combined V4 |
|---|---:|---:|
| Supervised training examples | 5,143 | 5,143 |
| Examples with a joint near match | 1,475 | 0 |
| Joint near-matching pairs | 6,505 | 0 |
| Rows with a density adjustment | 1,475 | 0 |
| Rows eligible for the partial epoch | 4,069 | 5,143 |
| Normalized prompt forms across training | 4,958 | 5,125 |
| Normalized assistant forms across training | 4,278 | 4,446 |
| Normalized prompts in the original cohort | 1,308 | 1,475 |
| Normalized visible answers in that cohort | 1,267 | 1,435 |
| Prompt-only or joint pairs within the cohort | 6,785 | 50 |
| Answer-only or joint pairs within the cohort | 31,991 | 2,374 |

The [indexed scan](../data/sakae_mini_v4_ready/similarity.json) and an [independent all-pairs scan](../data/sakae_mini_v4_ready/core.json) use the existing 0.80 Jaccard threshold on sets of five consecutive tokens, after case, whitespace and digit normalization. A pair must meet the threshold separately on the user request and visible assistant output, which includes tool calls and excludes hidden reasoning. The independent pass visited all 13,222,653 pairs. The additional scan without image metadata also found zero joint pairs. All 1,079 new prompts cleared the prompt-only check against SFT and DPO. They have 1,064 normalized visible outputs. The 16 clean reviews require the same PASS response.

**Limits of the evidence.** The recipes reuse code patterns, mathematical operators and controls. Across SFT, 759 rows have a prompt neighbor and 2,378 have an answer neighbor. The 1,079 replacements include 569 answer-side pairs above threshold. The measurements establish separation under these tests. They do not establish 5,143 independent skills, subjective design quality or comparison-model parity. The shift toward graphics and motion changes the training mix. Check backend, multi-file editing and extended task completion on unseen briefs after training.

## What the replacements teach and how they were checked

| Area | Rows | Verification |
|---|---:|---|
| Rust service statistics | 240 | 12,000 scalar assertions on sampled telemetry, 240 faulty selectors caught |
| Rust path geometry | 153 | 2,142 scalar checks, 153 faulty implementations caught |
| Rust and WASM opacity processing | 37 | Native checks and WASM compilation, 205 scalar checks, 37 mutations caught |
| SvelteKit and Drizzle query composition | 113 | 1,356 calls against a seeded PostgreSQL instance, 113 broken tenant scopes detected |
| Scoped Drizzle write fragments | 27 | Exact fragments from the transaction harness, including authorization and revision conditions |
| Svelte 5 interaction panels | 123 | Strict TypeScript, zero Svelte warnings or errors, production build, 246 viewport and input checks |
| Three.js and Svelte spatial controls | 45 | Exact geometry, mapping and markup from rendered source fixtures |
| Reversible scrolling | 16 | Native and ScrollTrigger driver, cleanup and SVG fragments from the browser scroll suite |
| GLSL motion | 68 | Distinct multi-frame shader signatures at two aspect ratios |
| WGSL | 20 | Exact compute-kernel tails from the verified GPU fixtures |
| Agent editing and test creation | 152 | Exact read, edit and write replay, each generated Node regression run on the defect and on the repair |
| Shipping reviews | 70 | 34 exact local fixes, 16 clean decisions, 20 escalations for missing cross-module changes. The joint edit and review suite detected 222 of 222 injected faults |
| Visual diagnosis | 15 | Existing desktop and phone captures or recorded browser telemetry. Manual review and processor checks apply to these prose answers |

The [interaction gallery](v4_browser/interaction-lab.html) contains 12 visual scenes and 11 control types across 123 combinations. In two ordinary browser passes the bundle was identical, 123 of 123 mobile frames and 92 of 123 desktop frames matched byte for byte. The [endpoint test](v4_interaction_stability.json) compared the exact SVG in animated and reduced-motion tabs at the same size. All 123 geometries matched. In a separate full repaint all 123 screen captures matched byte for byte. The tests check motion behavior and rendering stability. A blind review of unseen work remains part of promotion.

## Release checks

- The [run record](v4_ready_runs.json) binds all 262 training-view files to the tested build. Python 3.13 and 3.15 reproduced the same files. The launcher points at [the revised dataset](../data/sakae_mini_v4_ready/). The sealed Apex input remains available to reproduce the original overlap graph.
- Validation, 1,881 DPO pairs and 192 RL prompts stayed unchanged. No training prompt matched a frozen task at the threshold across 382 held-out prompts. The 1,768,140 DPO comparisons found zero joint pairs. Selection stays fixed at 394 independent examples and 30 clean controls. Of 547 validation examples, 411 now have no measured neighbor. The 17 newly separated examples stay in the diagnostic cohort for comparability.
- [Processor replay](v4_ready_tokens.json) verified all 328 image references, label masks and finite image tensors. No rows were filtered. The longest training sequence was 22,263 tokens, and 160 training sequences reached 20,000 tokens. The longest multimodal sequence was 10,282 tokens.
- The three dry runs covered 7,714 SFT exposures, all 1,881 preference pairs and all six RL tracks. The launcher rejects any nonzero SFT density adjustment. Existing task and token weighting is unchanged.
- All 14 source verification gates, the exhaustive base audit, 480 mined negative controls and the new execution checks ran locally. The base audit describes the immutable input. The replacement-specific checks cover the changed data. The combined browser build passed at widths 320, 390, 768 and 1,440 in both motion settings.
- The V4 suite passed 90 tests, the graders passed 21 and the shared SFT, frozen benchmark and compiler loop passed five. The agentic gate accepted 14 of 14 positive controls and rejected 14 of 14 negative controls. See [release replay](V4_SFT_REPLAY_2026-12-31.log).

## Reproduction and next decision

Use the [host plan](../V4_PLAN.md). From the project root, run `WORKSPACE="$PWD" bash runpod_v4_apex_pipeline.sh --verify-only` to check the lock. Run `python3 pipeline/v4_ready.py build <new-directory>` to reproduce the training view. With the pinned local compiler, database and browser dependencies installed, `python3 pipeline/v4_variety.py exercise <scratch-directory>` reruns the new program checks. The [builders](../pipeline/v4_variety.py) and [regressions](../tests/test_v4_variety.py) enforce lineage and evidence consistency.

The remaining hardware check is the Linux CUDA BF16 smoke run on the target host. Inspect memory, finite gradients, adapter reload, actual rollout rewards and the frozen reference before starting a paid training run. No model ranking can be inferred from this corpus audit.
