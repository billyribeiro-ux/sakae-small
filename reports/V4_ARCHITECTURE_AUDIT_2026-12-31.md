# V4 prompt and implementation audit · December 31, 2026

This historical snapshot is superseded by the [composition and grading audit](V4_COMPOSITION_AUDIT_2026-12-31.md). Live report and preview paths now point to the revised candidate. The previous archive preserves the original evidence.

The [training view](../data/sakae_mini_v4_ready/) has 5,143 supervised rows, 1,881 preferences and 192 RL prompts. All 7,216 normalized prompts are distinct. The [previous archive](../exports/sakae-mini-v4-patterns.tar.gz), original V4 inputs, deployed models and frozen evaluations were preserved. The work here changes examples, data checks and the path the launcher uses for the RL bank. Training has not started.

## Measured change

| Test | Previous | Current |
|---|---:|---:|
| Similar prompts within SFT and DPO | 456 pairs | 0 |
| Same scan with image paths removed | 470 pairs | 0 |
| Similar prompts within the 192 RL cases | 128 pairs | 0 |
| Similar prompts across all three training stages combined | 584 pairs | 0 |
| Similar prompts across all stages with image paths removed | 598 pairs | 0 |
| Near matches in desired answers, extracted edits, rejected answers and rejected edits | 0 | 0 |
| Repeated code punctuation patterns under the existing syntax test | 0 | 0 |

Both prompt scans use the [original implementation](../pipeline/v4_similarity.py). It lowercases, replaces runs of digits, tokenizes punctuation and words, and compares sets of five consecutive tokens with a Jaccard threshold of 0.80. Image-independent comparisons retain the text of each user request. Answer checks include supervised tool arguments. They exclude the mandated empty PASS response, which occurs 649 times on the desired side and 484 times on the rejected side. Short replacements still enter the code scan even when they are too short for the syntax test.

The original 456 pairs involved 412 records. I changed 356 of those records, preserving a useful original when changing the other side resolved a collision. The [architecture ledger](v4_architecture.json) covers 1,179 changed SFT rows and 648 changed DPO records, including broader implementation changes. Among those, 1,491 questions, 1,578 desired responses and 307 rejected responses changed. The remaining 5,197 SFT and DPO records stayed byte-identical. Nothing was dropped, deferred or downweighted.

The [RL ledger](v4_arch_bank.json) covers 104 changed questions and preserves all 192 IDs, six tracks, tool contracts and 16 clean / 16 faulty shipping decisions. The 128 extra pairs came from 47 Rust, 27 tool, 21 SvelteKit, 17 WASM and 16 audit pairs. The work added concrete failure scenarios, boundary conditions, interaction variants and deployment requirements. The [active RL bank](../data/sakae_mini_v4_ready/rlvr_v4_prompts.jsonl) has its own checksum. The launcher and trainer reject a mismatched file.

## Architectural reuse

The [parser comparison](v4_syntax_profiles.json) reconstructs complete modules before measuring them with the pinned Svelte parser. It counts statement and branch arrangements, ordered element trees without text or attributes, and layout property sequences without values. It does not rely on generator labels. Pair counts below answer a different question from the near-copy scan. Two programs can share a control structure while implementing different behaviors.

| Source family | Tasks | Distinct structures before → after | Pairs sharing a structure before → after |
|---|---:|---:|---:|
| Service selection functions | 619 | 1 → 8 | 191,271 → 24,048 |
| Spatial transformations | 585 | 1 → 8 | 170,820 → 21,192 |
| Layout functions | 236 | 1 → 8 | 27,730 → 3,443 |
| Scene scripts | 215 | 15 → 46 | 5,294 → 990 |
| Scene element trees | 215 | 51 → 153 | 731 → 97 |
| Scene layout property sequences | 215 | 2 → 16 | 15,109 → 1,859 |

Across the three TypeScript families, same-structure pairs fell 87.5% from 389,821 to 48,683. Common algorithms, layout primitives and state conventions remain. Some variants change function organization or data representation while preserving the mathematical operation. These counts measure structure. They cannot establish semantic independence.

- The [interactive gallery](v4_browser/architecture.html) contains 143 projected 3D meshes and 72 planar studies. It uses eight projections, eight responsive compositions and three animation controllers. The 70 Svelte tweens, 90 explicitly cancelled frame loops and 55 reactive effects cover different interruption and cleanup paths. Normal motion at 1280 px and reduced motion at 320 px reached matching SVG endpoints for all 215 studies. All 215 faulty endpoints differed. At 768 px, all controls took focus, 69 scrubs survived rapid retargeting and 146 remounts stopped updates to the old drawing.
- The [panel gallery](v4_browser/panels.html) covers seven product domains. I replaced 54 overlapping screenshot-based exercises with narrower requests for standalone Svelte components. The screenshots remain design references. These exercises target component delivery. Full application reconstruction is outside their scope. The resulting code has 40 script structures, 37 element trees and eight layout profiles. No control and view, control and metric, or view and metric combination repeats. All panels passed both 390 and 1440 px interaction checks. Faults were tested at 390 px. Controls were cycled through reset, boundary, exhaustion or empty states as applicable.
- The [RL review generator](../pipeline/v4_arch_bank.py) adds 16 independently rendered alternatives to 16 retained review programs. Each controller family appears with both verdicts. The browser detected all 16 added faults. Controlled fixtures exercise real source edits. Visual diagnosis and brief quality still need human judgment.

## Test evidence

Read the [run record](v4_ready_runs.json), [token lengths](v4_ready_tokens.json) and [replay log](V4_ARCHITECTURE_REPLAY_2026-12-31.log). The stages overlap, so counts of executed checks should not be added as if they described separate training rows.

| Area | Local results |
|---|---|
| Active TypeScript and repair paths | 12,724 probes and 1,440 detected mutations. The 1,440 tasks include 642 shipping reviews, 432 tool workflows, 249 XML edit cases and 117 direct implementations. Another 136 paired review programs passed strict compilation and rejected their faulty counterparts. |
| Retained inputs and underlying implementations | Fourteen pipeline gate runs exited successfully. The locked base replay checked 307 Rust programs, 64 WASM builds, 1,782 TypeScript blocks, 1,829 preferences and 516 review contracts. All 144 chosen Rust preference modules passed 170 unit tests. Negative fixture replays covered 320 Svelte and 160 Rust defects. |
| API, storage and GPU fixtures | Replayed 104 Axum handlers, 43 WASM modules, 74 queries and 27 write paths with rollback, race, tenant, stale revision and denial tests. Chromium SwiftShader and WebKit on Apple hardware each detected all 133 faulty WebGPU transforms, with 67 samples per transform. |
| Rendering and scrolling | The earlier studio replay passed 599 correct programs and identified all 459 injected failures. The 123 retained interactions matched final geometry. Scroll checks exercised 64 cases and 32 controls per width at 390 and 1280 px. The production build passed at 320, 390, 768 and 1440 px under both motion preferences with no reported overflows, browser errors or automated accessibility violations. |
| Filtering and scheduling | The processor retained every training and validation sequence and verified all 328 image positions. Peak lengths were 22,356 SFT, 4,622 DPO and 1,419 RL tokens. SFT scheduled 7,714 exposures and DPO scheduled 1,881. Both ended with zero batch conflicts and zero density adjustments. |
| Tests and controls | 114 V4 cases, 21 grader cases and five shared regressions passed. All 14 red-team gold controls passed and all 14 negatives failed as expected. The launcher passed shell syntax, ShellCheck and verification-only checks. |

The validation file is byte-identical. The original 394 independent examples and 30 calibration cases still drive checkpoint selection. The two scans found zero similar prompt pairs between training and those 424 rows, and zero against the 382 frozen benchmark prompts. There are 35 training-to-validation prompt matches among the 123 diagnostic rows, which stay outside checkpoint selection. The full validation set is unsuitable as an independent benchmark.

## Release and remaining checks

Two builds matched across all 263 training files. The [package](../exports/sakae-mini-v4-architecture.tar.gz) and its [SHA-256 checksum](../exports/sakae-mini-v4-architecture.tar.gz.sha256) cover 981 regular files, 84,275,057 compressed bytes. Two independently built copies were identical. Each member matched the workspace and extracted copy. The unpacked run uses local pinned dependencies and the local tokenizer. All 135 V4 and grader cases passed from the unpacked copy. The SFT, DPO and six-track RL dry-run outputs matched the workspace byte for byte.

Follow the [execution plan](../V4_PLAN.md) for a disposable Linux NVIDIA BF16 smoke test before committing to a run. The following limits still apply.

- Local checks do not measure CUDA memory, kernel compatibility, trained-model quality or model ranking. A comparison with GPT Astra 6.3 requires the same unseen tasks, budget, graders and blind visual review for both models.
- One manual review item is the [320 px Halo control layout](v4_browser/arch-field-23-320.png). The preset buttons wrap across two lines within the viewport. The overflow check passes, but the spacing makes the choices less easy to scan as a group. Review grouped controls in [the scene generator](../pipeline/v4_arch_scenes.py) when judging typography and mobile composition.
- The [numeric grader](../pipeline/v4_numerics.py) checks the main function on all 32 WASM rollouts. Eight tasks allow an extra export with an unspecified name. Its presence is checked and the reward is capped at 0.8 because its full behavior remains unverified. A future contract should specify the signatures and behavioral tests for those additional functions.
- The [shipping grader](../pipeline/v4_ship_reward.py) verifies exact repairs against tested fixtures. It limits credit for alternate fixes pending independent behavior tests. Prose reviews, visual composition, taste, and usefulness on unseen repositories require separate evaluation. The diagrams, renders and tool fixtures provide no trained-model scores.
- This pass used the [existing pinned environment](../toolchains/v4/versions.json). It did not establish a new latest-version comparison against package registries. Repository checks exclude dependencies, caches, hidden files and skill directories. The [file inventory](workspace_files.json) distinguishes syntax checks, parsing, image decoding, finite tensor checks and hashing.

