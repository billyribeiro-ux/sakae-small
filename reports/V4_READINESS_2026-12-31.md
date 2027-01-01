# Sakae Mini V4 · Local readiness review

31 December 2026

> Historical snapshot. The [current corpus and live comparison](V4_DIVERSITY_2026-12-31.md) supersede the counts below. The JSON evidence linked below now reflects the latest replay.

**Decision — keep V3 serving.** The revised V4 inputs, local browser examples and CPU training path have evidence. A full 9B run, GPU validation, fresh BF16 exports and a measured V4 comparison are still pending. The [execution plan](../V4_PLAN.md) contains proposed promotion thresholds. The [original audit](V4_INDEPENDENT_AUDIT_2026-12-31.md) records the issues before these edits.

[Open the offline motion demo](v4_browser/index.html) · [See the paired bug reproductions](v4_ui_regression.json) · [Review the file inventory](workspace_files.json)

## Design and interaction

The reference was the 5:01 frontend segment in the [GPT‑6.3 Astra developer walkthrough](https://community.openai.com/t/gpt-6-3-astra-for-developers-four-demos-with-romain-huet/1442266). It demonstrates a product assembling on scroll. I used that interaction as a design brief for an original camera. The choice of Three.js and GSAP is local to this project. The walkthrough supplies no comparative model score.

| Example | How to inspect it | Evidence |
|---|---|---|
| Forma | Scroll the full camera apart, reverse midway, rotate the body and change the finish. In reduced motion use the chapter buttons. | [Assembled](v4_browser/forma-1440.png) · [Exploded](v4_browser/exploded-1440.png) · [Phone](v4_browser/exploded-390.png) |
| Ferrovia | Select another departure and watch the train cross the illustrated viaduct. Save two routes independently. | [Desktop](v4_browser/rail-1440.png) · [Phone](v4_browser/poster-390.png) |
| Relay | Change periods mid-transition, then use the range control and End to inspect the final interval. | [Desktop](v4_browser/pulse-1440.png) · [Phone](v4_browser/pulse-390.png) |
| Recovery | The browser test application rejects a save, retries the draft and interrupts a later request. The offline demo contains the other three examples. | [Component](../pipeline/v4_examples/Recovery.svelte) · [Test](../toolchains/v4/web/browser.cjs) |

I added the [four complete components](../pipeline/v4_examples), 17 supervised bug fixes and 17 paired preferences. The release check compares the four training targets against the files on disk. A separate [mutation test](../pipeline/v4_ui_regression.py) built the actual preferred and rejected components from the DPO records. All 17 preferred versions passed and all 17 broken versions reproduced their intended failure. The fixture injects counters and a delay around renderer initialization and scheduling. No test hooks are added to the training data.

| Observation in Chromium | Broken | Corrected |
|---|---:|---:|
| Vertical page travel from the same simulated swipe on the viewer | 0 px | 85 px |
| Active scroll triggers after removing the viewer | 1 | 0 |
| Render requests for five rapid inputs in the same frame | 5 | 1 |
| Canvas backing width divided by CSS width at device scale 3 | 6.00 | 1.75 |
| Final lens depth after reversing the scroll | 7.443 | 1.620 |
| Distinct chart paths sampled with reduced motion | 6 | 1 |
| Width of the timetable at 320 CSS pixels | 1,280 px | 320 px |

The [motion replay](v4_motion.json) tested five lens positions and repeated the midpoint and origin on reversal. It also exercised fallback when WebGL was unavailable, interrupted chart transitions, keyboard use and animation suppression. The [application build](v4_e2e_browser_build_gate.json) ran SvelteKit sync, TypeScript checking, Svelte checking, linting, production build and preview. Each suite covered widths 320, 390, 768 and 1,440 with and without reduced motion. The main screens had zero reported axe violations and browser errors. A further 940 gallery components mounted at 320 px with reduced motion. That gallery check covers rendering and overflow only.

Chromium 161.0.8219.4 used software WebGL for the 3D checks. These results establish behavior in the tested browser. Physical phones, Safari, Firefox, sustained frame timing, touch latency, screen-reader review and visual preference still require independent evaluation. The artwork and interactions are authored training targets. A trained V4 has yet to produce any of them.

## What changed in the data

* [Corpus receipt](../data/sakae_mini_v4_apex/V4_APEX_CORPUS_RECEIPT.json) covers 4,869 SFT training rows, 499 validation rows, 1,200 offline DPO pairs, 192 RLVR prompts across six tracks and the image manifest. The builder stages changes, groups related prompts and keeps auditor twins together. One unresolved inherited Rust example was quarantined.
* [Token audit](v4_token_audit.json) checked both sides of every pair, the exact assistant boundary and end token, every SFT example with its processed images, the RLVR bank, Stack‑100 and all three stress cases. The original 2,400 malformed DPO sequences motivated this fix. Training length peaks at 21,259 tokens with 160 examples above 20,000. DPO peaks at 14,973. The stress cases now contain 20,397, 20,402 and 20,490 input tokens. Frozen Stack‑100 peaks at 13,135.
* [Repetition and image counts](v4_regression.json) show 3,308 training and 467 validation user prompt forms with no shared form after substituting digit runs. This test misses semantic paraphrases. The 214 image references use 76 distinct PNGs from 142 files, with five validation references and no shared payloads. The preferred DPO answers still collapse to 27 forms under digit substitution, up from 10. Only four validation tasks were independently authored in this revision.
* [Patch replay](v4_repairs.json) applied 420 proposed repairs and checked the cited evidence. It covered 250 Svelte changes, 30 DELETE handlers with mock records and 140 Rust changes. The Rust harness ran 216 tests, including 68 expected panics in the broken controls.
* [Compiler audit](v4_exhaustive_e2e_audit.json) ran 442 SFT and 300 preferred Rust tests in batched crates, checked 40 WASM modules, parsed 1,808 TypeScript blocks with 7.1.2, compiled 467 preferred Svelte blocks without warnings, caught 150 legacy Svelte negatives and checked 440 auditor responses. The TypeScript count measures syntax. Separate application and repair checks exercise types and behavior. Isolated project imports and mock database behavior limit this coverage.
* [Inherited Rust](v4_inherited_rust.json) covered 673 code fences, 635 distinct snippets. Seven projects passed when assembled from their constituent files. The remaining failing row was excluded as `v4bank_rust2024_0218`.
* [Frozen grading controls](v4_controls.json) accepted all 300 reference answers and rejected all 300 controls. Two generated Kit references were corrected. Both frozen benchmark files retained their original hashes. The red-team self-test accepted 14 gold controls and rejected 14 negatives. These numbers measure the graders.

## Training, export and local checks

SFT checks the complete validation split and rejects failed encodings or nonfinite loss. DPO uses a frozen reference, an NLL anchor and recomputed chunked log probabilities. The 24-item validation panel is fixed for intermediate and final comparisons. RLVR reuses fixed rollout scores across updates, measures drift after the update and requires progress on all tracks. A failed stop condition blocks final publication. The launcher checks release hashes before the GPU branch and refuses existing stage directories.

The [training tests](../tests/test_v4_training.py) use small random Qwen3.5 models to compare gradients and losses and check the frozen adapter, clipping, stopping and export rollback. Synthetic token IDs exercise the CPU optimizer loop. The actual processor was tested separately against the corpus. The Linux launcher still needs an isolated smoke run of the real model with its longest examples before a paid run.

The [live model comparison](v4_live_hashes.json) rechecked 32 files across Q8 and Q6 against the audit. Both directories are unchanged. The old [Q8 benchmark](bench200_v3_google_dapo16_q8.json) scored 119/200, including 0/40 Rust and 2/25 defective changes caught. The [Q8 stack baseline](stack100_baseline_v3_dapo16_q8.json) scored 43/100. Regrade V3 under the revised graders alongside V4. The new export limits for mean and peak KL are 0.002 and 0.005 for Q8 and 0.008 and 0.015 for Q6. The unavailable BF16 base prevented fresh fusion and KL measurements. The blend tool interpolates LoRA factors and requires independent evaluation of every blend.

## Regression results and limits

[Regression evidence](v4_regression.json) includes the individual failing test names and their first errors. The targeted suites passed 54/54, including both original rigor suites, the training checks and the legacy promotion and auditor suites. A small CPU run exercised nine optimizer updates on 17 synthetic pairs, a validation panel at step eight, a partial final batch, receipt writing and the exported adapter contents.

The full working tree recorded **88 passed, 24 failed and two skipped**. Fifteen failures require V1 release inputs or the original legacy lock. Six require V7 and V8 receipts and trainer configs. One requires archived Forge sessions. Two require V2 and staging inputs. The skips concern the external 44-case bundle and local V10 data or model snapshot. The isolated replay of test_pipeline.py with historical Git data passed 24/24. That replay leaves the original working tree and its missing fixtures unchanged.

The [workspace inventory](workspace_files.json) covers non-hidden project files, including local data and retained adapter files, with hash and check type. Python, shell and Node syntax, JSON, JSONL, TOML, PNG and safetensor checks are recorded separately. A hash alone only establishes identity. The build, Rust, browser and study reports cover additional source files. The inventory excludes installed dependencies, caches, build targets, skills, protected configuration and the inventory itself. Running every historical trainer, deployment script or live service was outside the local checks.

## Versions and reproducibility

The [dated registry evidence](v4_registry_versions.json) records 98 lookups with source URLs and publication dates. The cutoff is 31 December 2026 UTC, using stable non-yanked releases available at lookup time, with the Node LTS line. [Registry versions](../toolchains/v4/versions.json) describe available versions. The installed sets are specified separately by [web](../toolchains/v4/web/package.json), [study](../toolchains/v4/study/package.json), [Linux training](../toolchains/v4/linux-cu.lock), [macOS](../toolchains/v4/macos-py313.lock) and two Cargo locks. Examples include Node 26.15.1, pnpm 12.31.0, Rust 1.101.0, Svelte 5.64.0, Kit 3.7.1, Three.js 0.188.0, GSAP 3.15.1, Lenis 1.3.32 and Playwright 1.66.1.

* Transformers 5.27.1 declares `tokenizers>=0.23.1,<0.24.0`. Both Python environments pin 0.23.3. The registry's latest 1.0.1 conflicts with that requirement. The resolver used was uv 0.13.8. The 54-package macOS environment installed and passed dependency checks. The 68-package hashed Linux lock was resolved for Python 3.13 on x86-64. CUDA installation, driver compatibility and memory use remain unverified.
* The study fixture passed three web tests, production build, health and page checks, six Rust tests and WASM checking. It uses a local icon declaration mapping. A transitive runed 0.35.1 peer still targets Kit 2, and the fixture disables the unused workerd install script. The study page has an empty title and Better Auth warns about the local base URL. The standalone console replay used a mock stream. No live throughput measurement was taken.
* The [release lock](../toolchains/v4/release.json) covers code, manifests, frozen benchmarks, UI evidence and reports. The corpus receipt binds the large data files. Eight temporary corruption checks were rejected, covering train, validation, DPO, RLVR, image content and three invalid release manifests. Use the lock from this reviewed snapshot. Re-sealing after an unexplained mismatch would discard the evidence of drift.
* Historical versions, frozen benchmark wording and production serving profiles remain dated. A clean checkout of HEAD omits local files. Package this working tree with the V3 source JSONL used for inherited-code verification, V4 data, verification reports, screenshots, scripts and locks. The local [pre-edit backup](../exports/v4_before_revisions_20261231.tar.gz) contains 348 verified entries from the files copied before revision. It covers a subset of the repository.

## Priority work before promotion

1. Expand [the generator](../pipeline/build_v4_apex_corpus.py) and [UI examples](../pipeline/v4_examples) with distinct project-level fixes and independently authored applications. Measure repeated-answer weighting against a diverse control set. Reserve more independent visual examples and run the [six new visual briefs](../evals/benchmarks/v4_visual_holdouts.jsonl) blind for both V3 exports and any V4 candidate. Only their isolation from training prompts has been tested.
2. Validate [the launcher](../runpod_v4_apex_pipeline.sh) on Linux with user namespaces and bubblewrap, exact toolchains, pinned base revision and BF16 hardware. Verify Rust and WASM smoke cases, memory, a real multimodal optimizer step, a long preference pair and an RL group. Run training only after these checks. No remote job was started.
3. Add a full V4 promotion decision alongside [the legacy promotion gate](../evals/sakae_small_promotion_gate.py), using per-track scores, real long-context behavior, visual comparisons, measured throughput and checks on both exports. Keep older receipts for comparison. Restore the historical fixtures listed in the regression section to make a complete repository replay possible.
4. No skills were opened or changed. The file-level recommendations here are based on observed code and test results. A skill-quality assessment remains outside the review under the opt-in instruction.
