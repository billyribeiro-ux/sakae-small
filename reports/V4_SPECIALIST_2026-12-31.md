# Sakae Mini V4 preparation and local Q6 experiments

31 December 2026

**Decision. Keep the V3 deployments intact and hold V4 training.** The [matched live comparison](v4_live_comparison.json) favored Q6 over Q8 by 133 to 117 passes on the same 300 prompts at 1,024 tokens. That is the basis for using Q6 here. The local experiments below do not establish a V4 result. No Astra answers are available for the [matched comparison](v4_matched_manifest.json).

## Training schedule

The [previous rebuild](V4_REFINEMENT_2026-12-31.md) resolved all 965 flagged DPO entries. There are zero joint near-neighbor pairs in the 1,829 preferences at the documented threshold. Single-axis repetition remains. The [new direct SFT scan](v4_sft_core.json) examined 12,956,595 unordered pairs, matching all 6,505 edges in the previous index. An edge requires both the request and visible answer to reach 0.80 five-token Jaccard similarity after normalization. There are still 1,475 affected rows in the 5,091-row source.

The [independent subset](../pipeline/v4_sft_core.py) contains 4,017 rows and zero joint edges. Using that subset alone would omit 24 of the 171 distinct training images. It would also reduce the 31 Drizzle write examples to four. The [launcher](../runpod_v4_apex_pipeline.sh) keeps a complete first epoch. The [scheduler](../v4_policy.py) takes the next 2,545 examples from the independent subset in seeded order. In the repeated portion of the default 1.5 epochs this reduced joint edges from 1,623 to zero. All 7,636 exposures had zero within-batch joint conflicts. Related examples remain downweighted. This changes the distribution of repeats, with no demonstrated downstream benefit yet. Larger fractional repeats can exhaust the subset. The dry run reports that count.

## Local inference

The [experiment record](v4_specialist.json) links hashes, exact panels, counts, and [private local generations](../exports/v4_specialist_generations_20261231.tar.gz). Every row in the table uses 25 motion tasks. The last column is a separate 25-task SvelteKit and Drizzle panel. Each panel has five repeated families. A missing block, failed compile or unsupported import cannot earn a browser pass.

| Q6 condition | Complete motion blocks | Frozen motion passes | Browser passes | Passed both | Drizzle passes |
|---|---:|---:|---:|---:|---:|
| Original 1,024 tokens | 7 | 0 | 1 | 0 | 1 |
| Same motion prompts at 3,072 | 24 | 1 | 1 | 0 | — |
| Direct + stack instructions | 25 | 0 | 1 | 0 | 5 |
| Same + pilot adapter | 7 | 0 | 0 | 0 | 5 |
| Instructions + one diagnostic retry | 25 | 1 | 3 | 0 | 5 |
| Instructions + one SFT example | 25 | 10 | 8 | 7 | 10 |
| Same output + proposed accessibility edit | 25 | 15 | 13 | 12 | — |

The direct conditions used greedy decoding with thinking disabled and 3,072 tokens per turn. The [example selector](../runtime/stack_examples.py) searches only locked SFT training pairs using tokens from the visible request. The [retry](../runtime/verified_loop.py) saw local diagnostics, excluding private expected verdicts and required substring lists. It retried 24 motion and 14 Drizzle answers. The [accessibility edit](../runtime/motion_guard.py) is a narrow Svelte AST rewrite for an unguarded scoped GSAP reveal. It changed five answers after inspecting failures. All five subsequently passed both checks. These are development results on familiar task families. The edited scores include code written by the helper. Evaluate on new briefs before considering deployment.

[Browser checks](../toolchains/v4/web/pilot-browser.cjs) used offline Chromium, widths 390 and 1,440, both motion settings, real pinned libraries, a visible enabled button click when available, viewport overflow checks, page errors, animation sampling, teardown and six harness controls. Animation and leak observations are sampled. Passing cannot certify aesthetics, real scrolling behavior, all state transitions, frame pacing or complete resource disposal. The TypeScript fixture tolerates some unresolved modules. All ten passing Drizzle tasks with examples were schema or configuration variants. There were zero passes across the 15 handler, transaction and form-action variants. No generated SQL mutation was executed against a live database.

The [LoRA trial](v4_local_pilot.json) used 48 training and 11 validation examples with 1,196,032 trainable parameters in one block. Step 12 of 96 improved mean validation loss from 0.51353 to 0.50564, while Drizzle worsened from 0.57785 to 0.60518. The selected adapter hit the output limit on 18 motion tasks. Keep the [pilot](../exports/v3_q6_stack_pilot/adapter_config.json) out of serving.

## Review and shipping

The [source checks and Q6 classifier](v4_review_screen.json) flagged 12 of 25 defective changes and none of 25 clean changes. On the supplementary binary panel they flagged 13 of 40 defective and none of 20 clean changes. Ten escalations were excluded. [Generated reviews](v4_assisted_audit.json) passed only three defective tasks in both the original and assisted runs. Both preserved 25 clean verdicts. A small sample with zero observed false alarms gives no production false-positive guarantee.

The [patch validator](../runtime/review_patch.py) checks named source, unique search text, nonoverlap and substantive edits in memory. A proposed field-name conversion exposed undefined orgs and eq references in the additional SQL repair. Two other proposals added no TypeScript diagnostics. The Rust patch still needs an isolated behavioral check. No patch was applied. The independent review requirement remains in effect.

## Graphics and visual assessment

On the 25 graphics tasks Q6 with one training example earned 16 frozen passes, compared with 6 at the earlier budget. The setup changed in several ways. The new results were 5/5 GLSL, 5/5 WASM32, 4/5 Svelte canvas, 2/5 material and 0/5 Three.js disposal. Compiling GLSL or WASM cannot establish runtime behavior.

The [supplemental WebGL test](v4_canvas_runtime.json) rejected all five canvas answers. Three requested a 2D context, one had shader compile errors and one threw on an undefined posterError reference. The test requires real WebGL draws and varied pixel values in normal mode, and a visible, decoded poster without WebGL drawing in reduced mode. Networking is disabled. The positive control passed in all four views. The frozen grader is preserved for comparisons.

### Independent working example

The [Orbit reference](../runtime/references/Orbit.svelte) uses a shaded WebGL2 torus and a self-contained SVG poster. Strict TypeScript and Svelte checks found zero errors and warnings. The [browser record](v4_orbit.json) covers normal and reduced motion at both widths. Pause stopped GPU draws and Resume restarted them. Changing preferences at runtime stopped drawing, displayed the poster and restored the scene when allowed. [Desktop](v4_browser/orbit-1440.png), [mobile](v4_browser/orbit-390.png) and [reduced motion](v4_browser/orbit-390-poster.png) show the reference. I kept it outside all training splits.

After seeing the original failures, I gave Q6 this reference for five additional attempts on the same canvas prompts. None passed the frozen checks or the stricter WebGL test even with a 2.5 second readiness window. The reference's quality should not be attributed to the model. Two TypeScript errors, two Svelte compile failures and a self-closing element warning prevented acceptance. The next useful step is to train and test independent variations of shader ownership, rendering, context loss and fallback behavior. Run `python evals/v4_orbit.py` to recheck the private responses, screenshots, source and grades.

## Files and capabilities to improve before promotion

| Priority | Evidence and scope | Next acceptance check |
|---|---|---|
| P0 | [Shipping review](../runtime/assisted_review.py) and [training reward](../pipeline/v4_ship_reward.py). Three acceptable defective reviews out of 25. | Add independently reproduced bug fixes across real SvelteKit, Rust and browser fixtures. Run regression tests on the defective and patched versions in isolation. Preserve clean controls and check escalation decisions. |
| P0 | [Route and transaction examples](../pipeline/v4_tracks.py) and [retrieval](../runtime/stack_examples.py). Fifteen handler, form or transaction misses. | Require real typed RequestEvent context and response contracts. Test generated routes against seeded PostgreSQL with tenant, rollback, stale-version and concurrent-write cases. |
| P0 | [Graphics grader](../evals/sakae_stack_100_grader.py) and [runtime gate](../evals/v4_canvas_verify.py). Four frozen canvas passes and zero verified renders. | Keep a separate versioned acceptance suite. Test physical devices, shader compilation, failed context recovery, resize, disposal, poster loading and meaningful first paint. Verify Three.js memory returns to baseline after repeated mounts. |
| P1 | [Motion exemplars](../runtime/references/Orbit.svelte) and [retrieval](../runtime/stack_examples.py). The nearest single-component example for native view transitions was a Lenis example. | Add diverse native transitions and single-clock scrolling references. Verify interruption, focus, navigation, reduced motion, scrolling progress and cleanup. Blind-review new visual briefs. |
| P1 | [SFT](../sft.py), [DPO](../dpo_train_v4.py), [RLVR](../rlvr_grpo_v3.py). Local checks do not exercise the full GPU job. | On Linux BF16 hardware, smoke-test the longest multimodal batch, preference gradients, frozen reference, isolated compiler rollout, checkpoint reload and export parity before a full run. Compare the revised sampling policy against a matched control. |

## Reproduction and limits

The [tests and dry runs](v4_specialist.json) record 88 focused passes, 122 checkout passes, 24 failures and two skips. The 24 failing test names exactly match the [earlier list](v4_regression.json). These still require the historical corpora, trainer configurations or session data described in the [previous report](V4_REFINEMENT_2026-12-31.md). The skips require the external benchmark bundle and a legacy data or model snapshot. The [inventory](workspace_files.json) identifies which files were hashed, syntax checked, parsed, decoded or inspected for finite tensors. No skill files were opened.

Run `python pipeline/v4_specialist_check.py` to verify local evidence, `python evals/v4_canvas_verify.py` for the additional canvas check and `python pipeline/v4_preflight.py` for the release lock. Keep the private generation archives outside training. The experimental local generation path is [verified_loop.py](../runtime/verified_loop.py) with `--direct --stack-context --example --max-tokens 3072 --max-repairs 0` on a loopback Q6 server. Add `--motion-guard` to request the reviewed GSAP edit. The replay used local MLX batching. Server output can differ. The wrapper reports local diagnostics only. Never treat its success as authorization to ship.

