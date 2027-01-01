# Sakae Mini V4 pretraining audit

December 31, 2026, local time

## Decision

The composition candidate passed the local release checks. It is ready for a disposable Linux NVIDIA BF16 rehearsal. Run the smoke stage in the [execution plan](../V4_PLAN.md) before authorizing training. No training or deployment was launched. The existing dependency locks were used. This audit did not establish that every dependency was the latest published version on that date.

## What changed

The comparison starts at the [prior package](../exports/sakae-mini-v4-architecture.tar.gz). Its SHA-256 is `0ffec78292fff91477361ec8db39b32c2ba41ea9de61a15793fb3f158192a67e`. The active directory is [data/sakae_mini_v4_ready](../data/sakae_mini_v4_ready). The revised files contain 1,052 changed SFT examples, 657 changed preferences and eight revised RL prompts. Every row retained its ID and position. The validation file is byte-identical. The [architecture ledger](v4_architecture.json) measures 2,018 revisions against a different baseline, the earlier pattern stage.

The [original parser](../toolchains/v4/web/syntax-profiles.cjs) omits identifiers, constants and operators when comparing statement trees. It ran against reconstructed source from both releases. See [before](v4_arch_before.json) and [after](v4_syntax_profiles.json).

| Area | Programs | Distinct statement trees before → after | Pairs sharing a tree before → after |
| --- | ---: | ---: | ---: |
| Service and shipping logic | 619 | 8 → 619 | 24,048 → 0 |
| Spatial transforms and motion | 585 | 8 → 585 | 21,192 → 0 |
| Layout calculations | 236 | 8 → 236 | 3,443 → 0 |
| Svelte 2D and 3D scenes | 215 | 46 → 215 | 990 → 0 |
| Svelte panels | 54 | 40 → 40 | 18 → 18 |

The cross-family TypeScript check found zero shared pairs across all 1,440 programs. The [implementation generator](../pipeline/v4_strategies.py) varies selection, buffering, ordering and output for service work. It varies timing, coordinate transformation and projection for motion, and inset, measurement and placement for layout. A strict TypeScript build and 41,524 independent expected-value probes exercised the results, including 28,800 new boundary and seeded random cases. All 1,440 injected defects were caught. Another 136 review programs passed their positive and negative checks.

Structure is one proxy for diversity. The tasks still share mathematical operations, framework conventions and some interaction patterns. The 54 panels have 37 element trees and 21 layout profiles. They retain 25 shared element pairs and 57 shared layout pairs. The 215 scenes have 164 element trees and 96 layout profiles, with 70 shared element pairs and 320 shared layout pairs. Those counts are separate from the 48,683 TypeScript pairs.

## Rendering and composition

Open the [interaction gallery](v4_browser/architecture.html) and [panel gallery](v4_browser/panels.html) offline. The [renderer generator](../pipeline/v4_projection.py) caches camera rotations once per frame, traverses grids or streams surface strips, and batches planar transforms. Each of 143 projected mesh studies has a different combination of composition, lens and timing controller. The 72 planar studies cover all 24 layout and controller combinations. The eight projection families each occur 17 or 18 times. All 215 initial, settled and deliberately faulty SVG hashes matched the corresponding pre-optimization render with the same camera and timing choices.

[Baseline browser measurements](v4_composition_before.json) and [final browser evidence](v4_architecture.json) cover five widths (320, 390, 768, 900 and 1440 CSS pixels) and two additional enlarged-text settings (320 and 900 with a 20 px root). The repeated measurements count viewport cases and can overlap.

| Issue | Affected examples | Failing cases before → after | Example |
| --- | ---: | ---: | --- |
| Split controls | 49 | 59 → 0 | [Halo presets](v4_browser/arch-field-23-320.png) |
| Label text within the focus outline clearance | 21 | 147 → 0 | [Settlement desk](v4_browser/panel-11-390.png) |
| Empty selection in a native menu | 16 | 112 → 0 | [Fold print stage](v4_browser/arch-field-4-320.png) |

Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 each passed 1,883 cases, for 5,649 successful checks. All final layouts passed the [browser checks](../toolchains/v4/web/composition.cjs) for control sizing, clipping, collisions, horizontal overflow, grouping, selection and focus spacing. Before the final correction WebKit sized 16 scene menus to 24 px and 11 panel menus to 23 px at 320 px width. Explicit control heights restored at least 44 px. Chromium checked all 16 print menus for Proof initially and Press after the interaction. Motion and reduced motion reached matching endpoints in 215 scenes. All 215 faulty variants diverged. The focus replay included 69 rapid retargets and 146 remounts. The 54 panels passed narrow and wide interaction tests, cycle tests and deliberate faults. The combined app passed type checking, Svelte diagnostics, lint, production build and eight browser checks at four widths with both motion preferences.

### Mobile comparisons

| Previous release | Current candidate |
| --- | --- |
| ![Halo presets wrapping below the edition](composition_before/arch-field-23-320.png) | ![Halo presets aligned to one row](v4_browser/arch-field-23-320.png) |
| ![Blank Fold dropdown](composition_before/arch-field-4-320.png) | ![Fold dropdown displaying Press](v4_browser/arch-field-4-320.png) |
| ![Settlement desk focus outline against the label](composition_before/panel-11-390.png) | ![Settlement desk label separated from the slider](v4_browser/panel-11-390.png) |

## WASM grading

The [contracts](../pipeline/v4_wasm_contracts.py) define fixed-step easing, peak amplitude, DC-corrected RMS, cosine similarity, stereo RMS, squared length, smoothstep camera interpolation and circular smoothing. The [reward path](../pipeline/v4_numerics.py) requires actual compiled export names paired with their wasm-bindgen descriptors and behavioral checks of both functions. A missing, unrelated or numerically wrong helper fails. The [numeric report](v4_numerics.json) lists all eight APIs and zero partial grades.

The same 32 positive, 32 primary-defect and eight secondary-defect fixtures ran in native Rust and WebAssembly. A separate 24-case compiler replay accepted eight correct bindings and rejected eight unbound helpers and eight unrelated decoys. The fixtures are developer-owned. Generated Rust still requires the Linux sandbox. Docker Desktop was unavailable on the Mac, so the Linux isolation path remains a host check.

## Corpus, grading and release checks

The [run record](v4_ready_runs.json), [processor audit](v4_ready_tokens.json) and [replay log](V4_COMPOSITION_REPLAY_2026-12-31.log) capture the executable results. Counts from the retained stages overlap with the final corpus.

- All 5,143 SFT rows, 1,881 preferences and 192 six-track RL prompts remained. All 328 image positions resolved. The maximum sequence lengths were 22,356, 4,622 and 1,419 tokens respectively. The 7,714 scheduled SFT exposures and 1,881 DPO exposures had no density adjustments or batch conflicts.
- Full and image-path-scrubbed five-gram scans found zero pairs at the original 0.80 Jaccard threshold across 7,216 prompts. They also found zero training matches against the 424 checkpoint-selection records and 382 frozen prompts. 35 matches remained in the 123 diagnostic validation records. Those records stay outside checkpoint selection. Treat the 547-row validation file accordingly.
- The retained inputs passed 307 Rust tests, 64 WASM checks, 1,782 TypeScript parses, 1,829 preference checks and 516 shipping contracts. The negative replays caught 320 Svelte defects and 160 Rust defects. Chromium and WebKit each detected 133 faulty WebGPU transforms. The database tests included rollback, race, isolation, denial and stale-write controls. The route tests passed after installing the pinned Firefox runtime.
- All 121 V4 tests, 21 grader tests and five shared regressions passed. The agentic gate accepted 14 gold controls and rejected all 14 negatives. All three training stages passed CPU dry runs. The independent corpus rebuild matched all 263 training files. The [release archive](../exports/sakae-mini-v4-composition.tar.gz) reproduced byte for byte and passed its [checksum](../exports/sakae-mini-v4-composition.tar.gz.sha256). The unpacked copy ran with local pinned dependencies and the local tokenizer. The unpacked run passed all 142 V4 and grader tests. Each of its three dry-run outputs matched the corresponding original byte for byte. All 987 regular files matched the archive, workspace and extracted copy. The compressed size is 84,463,979 bytes. SHA-256 is `908de7e27d8fbe513575fe379a4a23759a04a961c3463222d7e8caa84fabad85`.
- The [file inventory](workspace_files.json) distinguishes parsing, image decoding, finite tensor checks, syntax checks and file hashing. It excludes dependencies, temporary files, hidden metadata and skills.

These checks measure the examples and their graders. They cannot predict trained-model performance, GPU capacity, visual taste or a ranking against GPT Astra 6.3. Use the [matched evaluation manifest](v4_matched_manifest.json) and blind review on unseen briefs after training. The [shipping grader](../pipeline/v4_ship_reward.py) still gives limited credit to alternate repairs outside its tested fixtures.

