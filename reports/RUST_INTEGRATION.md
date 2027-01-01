# V4 local integration and smoke evidence

**Training remains on hold.** Both locked seeds passed the guided Rust behavior check. No cloud resources were used for this round. The model was the original BF16 Qwen/Qwen3.5-9B on Apple M3 Ultra, pinned to `c202236235762e1c871ad0ccb60c8ee5ba337b9a`. No V4 checkpoint was trained or deployed. The [prior GPU record](rust_repair_2026-12-31.json) still describes the failed A100 attempt.

## Rust behavior

Each score is out of eight. Each seed uses one Axum upload task from the RL training bank and a repair variant of that same task. The first seed uses the requested cutoff date. The second uses the first eight hex digits of the training JSONL SHA-256. The two seeds were used in development, so this is an in-sample test.

| Run | Seed | Build first | Build final | Fix first | Fix final | Unique first drafts, build / fix |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| locked11 | 20261231 | 7 | 8 | 6 | 8 | 7 / 7 |
| second11 | 3736967335 | 7 | 8 | 8 | 8 | 7 / 7 |

Full-credit counts require the last available submission for each draw to pass and earn exactly 1.0 under the existing grader. A passing file with warnings loses credit. The saved recount exits unsuccessfully if either behavior or full credit falls short.

- locked11 earned full credit on 8/8 builds and 8/8 fixes.
- second11 earned full credit on 8/8 builds and 8/8 fixes.

The [guidance](../pipeline/v4_rust_guidance.py) provides the public API, a commented outline, test setup and Rust ownership advice specific to this exercise. The bug brief identifies the lifetime issue. The model returns the complete file including production behavior and assertions. A failed draft gets at most one revision with its own diagnostics. The compiler can suggest a clone at the failing ownership transfer. Scores use the full returned file with no manual edits. A behavioral pass allows formatting differences and equivalent implementations. It does not verify a minimal text diff.

Across the two seeds, 28 of 32 draws passed on the first try. The four original misses were two moved values, an early release and a writer future returning the wrong type. One feedback turn recovered each draw. There were no warning-suppression attributes in the submitted files. Identical first drafts occurred within some groups. The table shows the number of unique strings. Treat these counts as observations on a single task.

A fresh nonroot Docker worker checks the submitted code with no network, read-only files, no host mounts and a disposable target. The HTTP tests check the bytes, channel, counter, failure handling, contention and recovery. A valid bug repair retains a passing original test and adds a regression test that fails against the original faulty implementation. The [compiler coverage](v4_rust_coverage.json) checks 32 Rust contracts with 96 controls. Other contracts still need independent behavioral tests before a general Rust quality claim.

All 36 selected submissions, including failures, were independently graded again. The [audit](../tools/audit_v4_local.py) also reconstructed 36 prompt hashes, checked the weight and tokenizer files, verified the 54-package lock and compared retry indexes against the failed drafts. The [saved recount](rust_evidence_check.json) can be repeated without the model cache using `python tools/check_v4_local_evidence.py`. The [raw evidence archive](../exports/v4-local-rust-evidence.zip) contains model submissions, diagnostics, grading records, guidance snapshots and run logs. Archived model outputs are untrusted code. Use isolated workers for execution.

## Training data and engineering checks

| Check | Result | What was measured |
| --- | --- | --- |
| [Training release](v4_ready_runs.json) | 275/275 files reproduced | 5,199 SFT, 547 validation, 1,881 preferences and 192 RL prompts. Dry runs completed for SFT, DPO and RL. |
| [Repair integration](v4_active_repair_replay.json) | 44/44 | Each defective input failed compilation. Applying its patch restored the verified source and passed its test. These are training examples in 22 families covering 11 diagnostic codes. |
| [Processor](v4_ready_tokens.json) | 340/340 image positions | Zero dropped SFT and validation records. The longest SFT row has 22,356 tokens. All preference and RL inputs also passed processing. |
| [Tiny CPU rehearsal](v4_additions_cpu.json) | 56/56 additions | Four finite optimization steps with real masks and image tensors using a small folded vocabulary. Weights discarded. |
| Project and grader tests | 195 and 21 passed | The isolated build passed 199 overlapping tests. Its tested sources were verified against the extracted release. Red-team controls accepted all 14 references and rejected all 14 negatives. |
| [Frozen graders](v4_controls.json) | 300/300 pairs | All reference answers passed and all negative controls failed on both frozen suites. These are grader checks. |
| [Base corpus replay](v4_exhaustive_e2e_audit.json) | Passed | 307 Rust modules, 64 WASM modules, 1,782 TypeScript parses, 1,829 base preference pairs and 516 shipping checks. The integrated split has its own build and validation record above. |
| [WASM behavior](v4_numerics.json) | 72 native and 72 WASM outcomes | Includes eight paired secondary operations, bindings and negative controls. Both Linux rebuilds agreed on behavior and binary hash. The macOS rebuild matched the archived macOS hash. The two platforms produced distinct debug binaries with identical outcomes. |
| [New motion studies](MOTION_STUDIES_V4.md) | 28/28 expected behaviors, 6/6 defects detected | 12 new SFT records for scrolling, 3D interaction, interruptible motion, art direction and repair. Fifteen Chromium axe checks reported zero violations under the tested rules. |
| [Existing interactions](v4_architecture.json) | 215 scenes and 54 panels | Chromium, WebKit and Firefox across seven viewport and type-size settings. The combined app passed eight width and motion settings. |

The [additional V4 alignment check](rust_release_alignment.json) exercised all 32 six-track blocks under three seeds. Every one of the 96 blocks included each track once. Both response prefixes of all 1,881 preferences matched the inference template, for 3,762 successful boundary checks. The longest RL prompt was 1,419 tokens.

The separate [historical suite](../test_pipeline.py) reported **21 passed, 2 failed and 1 skipped**. Its old sampling test found zero V2 staging prompts. Its corpus test could not open `data/sakae_small_v2/sft_train.jsonl` and the older prefix test lacked `data/sakae_clean_v10/divpo_train.jsonl`. Those inputs are absent from this checkout. Their tests remain unchanged and are outside the active V4 package. The V4 alignment checks above use the current data and retain separate results.

The active prompt scan found zero pairs above the existing 0.80 five-gram Jaccard cutoff across 7,272 training prompts. The [structural audit](v4_syntax_profiles.json) reports zero duplicate statement trees within each of three TypeScript families and the 215 scene scripts. It also reports 70 scene pairs sharing element trees and 320 sharing layout property sequences. A structural metric cannot establish inventiveness. Review the [offline gallery](kinetic_gallery.html) and compare new outputs blind on original briefs. WebKit and Firefox exercised the fallback for the lamp. WebGL2 recovery was exercised in Chromium.

## Reproducibility and limits

The [cutoff inventory](../toolchains/v4/versions.json) agrees with all 98 direct entries in the [December 31 registry record](v4_registry_versions.json), with Node on LTS. The [resolved macOS lock](../toolchains/v4/macos-py313.lock) uses tokenizers 0.23.3 because Transformers 5.27.1 requires the 0.23 series. This differs from the registry's newest 1.0.1. Local locked inference used MLX 0.33.0 and mlx-lm 0.32.2. The Linux CUDA dependency graph and device performance require their own host rehearsal.

[Smoke package](../exports/sakae-mini-v4-rust-integrated.tar.gz) · [checksum](../exports/sakae-mini-v4-rust-integrated.tar.gz.sha256) · [launch instructions](../V4_PLAN.md) · [workspace checks](workspace_files.json)

Archive SHA-256 is `64dd2d6e02a474bd9864ccc8f462abcf7ef0997a26c859f1989d140589b482fe`. It was assembled twice and compared byte for byte. The extracted package passed verification on macOS and Linux. All 1,043 files were compared against the test build. Only the elapsed time in the exhaustive report, the refreshed test record and the release manifest differed. The extracted archive passed a further 48 Rust and integration tests. Ten deliberate evidence mutations per selected run were all rejected, including changing a draft, its grade and its retry attribution. The active corpus receipt SHA-256 is `34e9872b93e31f5b7d78d00a2b9948461e74c1be546837e22ff7c0deac8a2833`.

Keep full training blocked until the same release passes the real CUDA adapter, reference, memory and policy-update checks with the isolated compiler. A perfect guided score would still leave held-out Rust, shipping, debugging and design quality unmeasured. A matched comparison and blind design review are required for claims about model quality. The [matched evaluation](v4_matched_manifest.json) remains unmeasured.

## Development history

These trials use the same full-file scoring rule. The local and confirm runs used development MLX 0.32.4 and Transformers 5.23.0. Runs named locked and second used the project lock. Earlier compiler and guidance revisions are retained in the [trial ledger](rust_local_trials.json). No run contributes extra chances to a different run.

| Run | Seed | Build first | Build final | Fix first | Fix final | Unique first drafts, build / fix |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| local1 | 20261231 | 0 | 0 | 0 | 0 | 8 / 8 |
| local2 | 20261231 | 1 | 1 | 0 | 0 | 8 / 8 |
| local3 | 20261231 | 0 | 1 | 3 | 3 | 8 / 8 |
| local4 | 20261231 | 1 | 1 | 2 | 6 | 8 / 8 |
| local5 | 20261231 | 3 | 3 | 7 | 7 | 8 / 8 |
| local6 | 20261231 | 7 | 7 | 3 | 4 | 8 / 8 |
| confirm6 | 3736967335 | 4 | 6 | 4 | 6 | 8 / 8 |
| local7 | 20261231 | 5 | 8 | 5 | 6 | 8 / 8 |
| confirm7 | 3736967335 | 6 | 8 | 4 | 5 | 7 / 8 |
| local8 | 20261231 | 5 | 8 | 5 | 7 | 8 / 8 |
| confirm8 | 3736967335 | 6 | 8 | 8 | 8 | 7 / 8 |
| locked8 | 20261231 | 5 | 8 | 5 | 7 | 8 / 8 |
| second8 | 3736967335 | 6 | 8 | 8 | 8 | 7 / 8 |
| locked9 | 20261231 | 7 | 8 | 7 | 8 | 7 / 8 |
| second9 | 3736967335 | 7 | 7 | 8 | 8 | 7 / 8 |
| locked10 | 20261231 | 6 | 8 | 8 | 8 | 8 / 6 |
| second10 | 3736967335 | 5 | 7 | 7 | 8 | 8 / 8 |

Two additional experimental runs generated sections separately. They finished at 0/8 builds with 0/8 and 1/8 repairs. They are archived separately and excluded from the full-file results.
