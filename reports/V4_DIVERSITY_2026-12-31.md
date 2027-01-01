# Sakae Mini V4 · Corpus, interface evidence and model choice

31 December 2026 · Historical candidate · V3 serving weights unchanged

See the [current pretraining evidence](V4_REFINEMENT_2026-12-31.md) for the 1,829-pair release. The figures below describe the 1,712-pair archive. Linked JSON reports now reflect the current release.

## Which live export to use

**Use Q6 as the default coding assistant for the measured workload.** It passed 133 of 300 versus 117 for Q8. Keep a separate reviewer for shipping decisions. Neither export passed any of the 25 motion tasks and both missed most defective changes. This is a recommendation. Serving routes have not changed.

| Matched task group | Q6 | Q8 |
|---|---:|---:|
| All prompts | 133/300 | 117/300 |
| Bench-200 | 106/200 | 96/200 |
| Stack-100 | 27/100 | 21/100 |
| Svelte | 21/35 | 13/35 |
| Agentic grounding | 48/50 | 48/50 |
| Long IDE track | 20/25 | 15/25 |
| Correctly accepted clean changes | 25/25 | 25/25 |
| Correctly flagged defective changes | 3/25 | 1/25 |
| Rust | 0/40 | 1/40 |
| WASM | 8/10 | 8/10 |
| SvelteKit and TypeScript | 1/15 | 0/15 |
| Drizzle and Kit | 1/25 | 1/25 |
| GSAP and Lenis | 0/25 | 0/25 |
| Graphics and WASM | 6/25 | 5/25 |

[Matched scorecard and task records](v4_live_comparison.json) · [Grader controls](v4_controls.json)

Q6 alone passed 24 prompts. Q8 alone passed 8. The exact two-sided paired McNemar p-value is 0.007. Several prompts reuse the same task template. The item-level p-value is descriptive and likely overstates the independent evidence. Counting a win by the higher score in each subtrack gives 8 subtracks for Q6, 2 for Q8 and 44 ties. Among the 254 paired tasks where neither answer touched the cap, Q6 passed 133 and Q8 passed 116. This is a post hoc subset.

Q6 reached the ceiling on 33 generations and Q8 on 32. The frozen IDE track label says 20K. Actual input lengths ranged from 12953 to 13135 tokens. The three separate 20K stress cases were tokenized, with no claim about either export passing them.

The two grading passes agreed on all 600 records. Motion was especially sensitive to the budget. Eighteen Q6 and fifteen Q8 motion answers hit the ceiling. A longer limit could change these results. Both models also failed some motion tasks below the cap.

The paired run loaded the two promoted V3 DAPO step 16 MLX exports sequentially on the same Mac. The 300 task IDs and source hashes came from the two locked suites. Each pair had identical rendered prompt tokens, thinking setting, batch position and a 1,024-token output ceiling. Generation used greedy decoding. The current graders accepted all 300 reference solutions and rejected all 300 negative controls. Each task has a saved prompt hash, response hash, token count, score and reason. The first comparison attempt was interrupted by a machine restart of unknown cause. The completed run used one export in memory at a time.

The [earlier Q8 Bench-200](bench200_v3_google_dapo16_q8.json) and [Stack-100](stack100_baseline_v3_dapo16_q8.json) scores were 119 and 43 respectively using a server with reported temperature 0.35. The settings and grading path differ here. The new cap is below the default for code generation. Batch times exclude startup and measure local generation only. Both exports passed their original BF16 parity checks. Q8 has the lower recorded mean KL divergence, 0.000677 versus 0.004793. The [live checksums](v4_live_hashes.json) cover 32 unchanged files.

## What changed in the actual training data

| Measure | Saved input | Current |
|---|---:|---:|
| Offline preference pairs | 1,200 | 1,712 |
| Preferred answers after replacing digit runs | 27 | 1,653 |
| Visible preferred answers after removing the rationale | 14 | 1,580 |
| Approximate punctuation patterns | 14 | 1,175 |
| Distinct normalized prompt forms in DPO | 29 | 1,712 |
| Most frequent normalized preferred answer | 300 | 60 |
| DPO rows with a neighbor sharing both prompt and answer structure | 1,200 | 965 |
| Largest DPO neighborhood, including the row | 300 | 23 |
| Supervised training rows | 4,869 | 4,914 |
| Supervised training prompt forms | 3,306 | 4,729 |
| Supervised answer forms including tool calls | 2,842 | 4,081 |
| SFT rows with a neighbor sharing both prompt and answer structure | 2,119 | 1,408 |
| RLVR prompt forms | 28 | 192 |

[Corpus receipt](../data/sakae_mini_v4_apex/V4_APEX_CORPUS_RECEIPT.json) · [Before and after](v4_diversity.json) · [Similarity inventory](v4_similarity.json) · [Byte-for-byte rebuild](v4_rebuild.json)

The original 27 count uses the complete preferred answer with digit runs masked. A second measurement removes the rationale and standardizes JSON key order. A third removes most identifier, string and numeric differences. None counts independent software problems. The 60 common preferences are deliberately identical clean audit verdicts. The other 1,652 preferred answers are unique by the first measure. All 1,712 visible preference pairs differ.

**Residual similarity matters.** At a Jaccard threshold of 0.80 on sets of five consecutive tokens, 1,482 preferences still have a similar answer. Shared framework scaffolding and compositional generators account for many of these matches. For 965 preferences both the prompt and the answer have a near match in the same row. The launcher applies a factor of 1 divided by the square root of one plus the number of such neighbors, normalized within each update. SFT also uses its existing token weights. Every row remains available. This weighting is an experiment. Compare it with uniform weighting at equal optimizer budgets before attributing any gain to it.

**Validation.** Exact normalized prompt overlap with validation is zero for the three training stages. The supervised split shares zero normalized Rust, Svelte, TypeScript or GLSL answer blocks with validation. The DPO Rust and Svelte checks found 476 blocks reused from supervised training and zero in validation. No user prompt matched the two frozen suites or six visual holdouts at the five-token threshold. Similar tasks can still use the same concepts. The validation set has 547 rows. The launcher scores all of them and selects SFT checkpoints with 394 rows outside measured training neighborhoods plus 30 clean controls sharing the required PASS answer but having distinct prompts. The other 123 remain diagnostic. DPO and RL probes exclude that related group. Four hand-authored cases remain in the 24-row panel.

## Inspect the design work offline

* [Field notes](v4_browser/field-notes.html) has eight scrolling compositions. Scroll forward, reverse, use the three keyboard-accessible controls, then select another composition below the artwork. [Desktop](v4_browser/travel-1280.png) · [Phone](v4_browser/travel-390.png)
* [Motion studies](v4_browser/studies.html) exposes 420 actual targets with source, parameter controls and shader playback. Choose between 2D prints, projected 3D geometry and fragment shaders. [Desktop](v4_browser/studies-1440.png) · [Phone](v4_browser/forms-390.png)
* [Product, transit and monitoring demos](v4_browser/index.html) show a Three.js camera assembly, a Swiss rail departure selector and an interactive chart. The camera supports reversal, rotation, material changes, fallback and disposal.

The [GPT‑6.3 Astra developer walkthrough](https://community.openai.com/t/gpt-6-3-astra-for-developers-four-demos-with-romain-huet/1442266) demonstrates a layout regression, an interactive 3D scene and a scroll-driven assembly. These behaviors informed the review. The published demo provides no paired score on Sakae tasks. The visuals are training targets. A trained V4 has yet to generate an unseen solution for comparison.

## Executed checks

| Area | Evidence and scope |
|---|---|
| Scroll behavior | [64 correct and 32 negative versions at both widths](v4_scroll.json). Native scroll, GSAP ScrollTrigger, Lenis with requestAnimationFrame, and Lenis on the GSAP ticker. Quarter points, reversal, geometry changes, wheel, keyboard, resize, runtime reduced motion and teardown. |
| Graphics | [599 correct controls, 459 detected faults and 100 captures](v4_studio.json) across 20 compositions. [All 420 displayed sources](v4_gallery.json) matched their training payloads. [17 interface repair pairs](v4_ui_regression.json) were replayed separately. |
| Application | [SvelteKit sync, TypeScript, Svelte checks, lint, production build and Chromium](v4_e2e_browser_build_gate.json). Four widths, two motion modes, zero recorded overflow, axe violations or browser errors. [Camera checks](v4_motion.json) include software WebGL and fallback. |
| Service and graphics integration | [144 Kit handlers with eight scenarios each, 60 WASM implementations and 144 WebGL2 shaders](v4_integrations.json). The Drizzle adapter captures generated SQL with a test callback. Rust numerical tests run on the host, alongside real wasm32 compilation. Two aspect ratios and three phase samples per shader give 864 renders. |
| Compilers | [307 SFT Rust tests, 486 tests in 460 preferred Rust modules, 64 WASM target checks, 1,809 TypeScript syntax checks, 652 warning-free preferred Svelte components and 452 auditor schema checks](v4_exhaustive_e2e_audit.json). [635 inherited Rust fragments](v4_inherited_rust.json) were checked again. One row remains quarantined. |
| Bug fixing | [480 mined pairs](v4_mined.json) use actual V3 training programs, with 160 test-detected Rust mutations and 320 Svelte compiler failures. [Contract replay](v4_contracts.json) includes 300 exact motion edits, 240 DPO and 180 SFT shipping patches, 60 clean controls, 160 long-context edits, 300 Rust regression controls and 780 positive and 960 negative TypeScript cases. [Six retained older repairs](v4_repairs.json) passed separately. |
| Training mechanics | [Processor replay](v4_token_audit.json) covered all supervised rows, 314 image references to 176 distinct payloads, both sides of all preferences, all 192 RL prompts and three genuine 20K stress inputs. SFT peaked at 22,263 tokens and DPO at 9,150. All 160 long supervised cases exceeded 20K. |
| Regression | [63 focused tests passed](v4_regression.json), including the small CPU optimizer loop, partial last group and reference preservation. The full checkout recorded 97 passed, 24 failed and two skipped. Fifteen failures require the legacy V1 release or lock, six require V7/V8 receipts or configs, one requires historical Forge sessions and two require the V2 or staging data. An isolated current-code replay with archived Git fixtures passed all 24 pipeline tests. The external benchmark bundle remains unavailable. |
| Reproducibility | [Both frozen suites](v4_controls.json) regenerated with the original locks. [Registry evidence](v4_registry_versions.json) records the December 31 cutoff. The pinned toolchains retain the documented tokenizers 0.23.3 compatibility exception. [Workspace inventory](workspace_files.json) distinguishes hashes and syntax checks from executed tests. Skills were excluded per instruction. |

## Remaining release work

1. Keep human review, the compiler and browser gates in the shipping path. Extend the grader for the new RLVR subrequirements with independent behavioral tests. Passing static checks alone cannot certify every prompt-specific constraint.
2. Measure the longest multimodal, preference and rollout batches on Linux BF16 hardware before a paid run. The active DPO schedule is one epoch, 107 updates at 16 pairs per group. Compare density weighting and the clean-audit multiplier with their controls. Select on held-out behavior and defect recall. Preserve clean decisions.
3. Add independent application briefs beyond the current combinations, especially full Drizzle writes and transaction failures, WebGPU/WGSL, Rust services and design-system changes across multiple routes. Use a real database, physical phones and additional browsers. Review visual quality blind on the [six frozen prompts](../evals/benchmarks/v4_visual_holdouts.jsonl), including typography, hierarchy, scroll behavior, keyboard flow and frame pacing.
4. Use the [promotion plan](../V4_PLAN.md) for the trained candidate. Run the same paired protocol on both new exports and a matched longer-output comparison before changing defaults. There has been no paid training, V4 export, deployment or Astra head-to-head.

The [release verifier](../pipeline/v4_preflight.py) checks the local package. To verify an existing checkout with the pinned Python environment, run `WORKSPACE="$PWD" bash runpod_v4_apex_pipeline.sh --verify-only`. The [rebuild test](../pipeline/v4_rebuild_check.py) regenerates into a temporary directory. Preserve the original backup under `exports/v4_before_diversity.tar.gz` for baseline replay.

