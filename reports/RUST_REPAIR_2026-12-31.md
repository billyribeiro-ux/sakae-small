# V4 Rust and shipping audit

December 31, 2026 local time, with UTC logs on January 1.

**Hold full training.** The disposable A100 verification failed the Rust behavior gate. No complete training run, export, promotion or deployment took place. The active 5,143 training rows, 547 validation rows, 1,881 preferences and 192 RL prompts retain their original file hashes. Generation-time instructions, the verifier and the failure policy changed.

## Model results

The final GPU rehearsal used the pinned Qwen3.5-9B base plus disposable updates. It exercised one Axum upload task from the training bank and a semaphore lifetime defect in the same interface. Each initial draw has at most one diagnostic retry. The shared repair group used one failed build draft as a common input for eight new draws. Its results cannot substitute for a failed original.

| Group | Accepted | Cargo failures | Incomplete |
| --- | ---: | ---: | ---: |
| Build a router | 0/8 | 7 | 1 |
| Retry each build | 0/8 | 8 | 0 |
| Repair existing code and add a regression test | 0/8 | 8 | 0 |
| Retry each repair | 0/8 | 8 | 0 |
| Shared failed draft | 0/8 | 8 | 0 |

These 40 submissions had 37 distinct answer hashes. Three bug-fix retries reproduced the original answer exactly. The 39 Cargo failures included 37 method-resolution diagnostics, 29 type mismatches and 14 moved-value diagnostics in the bounded logs. One submission can trigger multiple errors. Logs retained answer hashes and bounded summaries. They cannot reconstruct the exact code or tell us the expected and actual type of every earlier failure.

The initial comparison on the same pod also scored 0/8 before and after feedback. A second preflight stopped before generation to avoid duplicating that prompt. Interface guidance then yielded 0/8 builds, 0/8 retries and 0/8 initial fixes. One repair in that comparison passed the external behavior check but added an ineffective regression test. The final GPU run above included a compiled HTTP client usage example from a different endpoint. None of these changes established an accuracy gain. Earlier comparisons were stopped once superseded.

The 22,356-token text and 15,255-token image SFT steps, 4,622-token preference case and adapter reloads passed. All three dry runs matched the saved schedules after normalizing the image path. All 420 model and kernel files passed verification. Zero eligible RL groups meant zero policy updates. RL drift and post-update reference preservation remain unverified for this run. The temporary adapter was removed. See the [measurements](rust_repair_2026-12-31.json) and [selected execution logs](RUST_REPAIR_REPLAY_2026-12-31.log).

This is a readiness check on one training-bank problem. No score on a new V4 model, unseen task or matched GPT Astra 6.3 comparison can be inferred.

## Changes and controls

- The grader previously accepted an unrelated passing test with required API names in a comment on 31 of 32 Rust prompts. The [coverage check](v4_rust_coverage.json) now rejects those 32 submissions and 32 implementations whose own tests never reach the entry points. It accepts all 32 exercised controls. The grader excludes hits made by the external oracle. Execution coverage alone cannot prove every behavior of the other 31 open-signature tasks.
- The independent upload oracle blocks a write, checks saturation and HTTP status, verifies channel and payload handling, forces an error, then verifies recovery and counter isolation. For the bug-fix variant the original regression must still pass and an additional test must fail against the original defective implementation. Nine targeted Rust defects, a missing test and a useless added test were exercised in isolation.
- The GPU host lacked bubblewrap and blocked user namespaces. Each Rust or WASM submission went to a separate nonroot Docker worker on the client over SSH. The worker checks network isolation, read-only root, capability restrictions, seccomp and privilege escalation settings. No workspace or credential mounts are passed to submissions. Both protocol modes were replayed locally with scripted submissions. Only the smoke launcher ran on the GPU. The native Linux bubblewrap path still requires a compatible host test.
- The default training callback had the text and task arguments reversed. The trainer and smoke test now share the same task-first entry point. All six tracks have a regression test. Rust and WASM groups with no successful answer cannot update the policy.
- The newer local package reports rustc line and column, expected versus actual types when supplied, and specific feedback on missing Axum and Tower imports. The local gate now requires 8/8 on each exercise after at most one retry and a verified update. These last changes have not been run on an A100.

## Release identity

| Build | SHA-256 | Decision |
| --- | --- | --- |
| [GPU-tested archive](../exports/sakae-mini-v4-rust-repair.tar.gz) | `b552f4191380d1cb6d805a1699be16c1322192c14a755fc3d52286eb3a998a38` | Failed. Retained for audit |
| [Local gate archive](../exports/sakae-mini-v4-rust-gate.tar.gz) | `71d1655c5c6a2f06964db83776664faa69ed2f961acdea8d20642dcd7bbb78db` | Rehearsal only |

The current archive rebuilt byte for byte. It contains 1,000 files and 498 locked entries. The latest local suite passed 187 tests and the separate extraction passed 170 overlapping tests. The red-team self-test accepted 14 references and rejected 14 controls. An earlier broader pass also ran historical tests. Two failed on an unavailable V2 dataset and a V2 staging quota, and one V10 fixture test skipped. They remain recorded. No legacy tests were removed.

The [dated registry audit](v4_registry_versions.json) covers 47 npm packages, 20 Python packages, 29 crates and two runtimes. Compatibility constraints and historical version strings remain. In particular the runtime uses jiff 1.2.0, while historical SFT audit inputs include 1.1.1. The Rust RL renderer updates that version at generation time.

## Rust repair candidates

The [staged repair set](../data/sakae_mini_v4_rust_repair_replay/receipt.json) has 44 distinct source modules, two cases each for 22 defect types. It exercises all eight rustc error codes recorded in the final GPU run plus three additional codes. It deliberately mutates existing training examples. These cases are suitable for regression testing and training review. They cannot serve as held-out evaluation.

Two complete builds produced identical prompts, patch targets, compiler evidence and receipts. Every faulty file failed with the specified error. All 44 single-line corrections restored the exact original file, compiled and passed a unit test in a fresh worker. In 16 cases the compiler pointed to a different line from the edit. Both locations are preserved. The real processor retained at least 20 supervised tokens in each row and the longest example had 1,652 tokens. Existing splits and sampling remain unchanged. The [local verification record](rust_gate_local_2026-12-31.json) includes the hashes and test results for this update.

Use the [case builder](../tools/build_rust_repair_replay.py), [independent compiler replay](../tools/verify_rust_repair_replay.py) and [candidate formatter](../tools/stage_rust_repair_cases.py) from the working tree. The [replay instructions](../data/sakae_mini_v4_rust_repair_replay/README.md) document the inputs and output files.

## Additional checks

The base-corpus audit reran 307 Rust modules, 144 preferred Rust modules, 64 WASM modules, 1,782 TypeScript blocks, 1,829 preferences and 516 auditor contracts. These counts describe the base corpus. The combined corpus has its own full [processor audit](v4_ready_tokens.json). Linux Docker and macOS covered 72 native and 72 WASM numeric runs per platform plus the secondary export checks. The Docker relay accepted all eight valid paired implementations and rejected all 16 wrong or missing secondary APIs.

The active UI build passed type checking, lint, compilation and eight Chromium cases. Replays matched the saved route, integration, scrolling and visual studio reports. Across Chromium, Firefox and WebKit the layout suite checked 5,649 cases. Motion checks covered 215 focus transitions, 69 interruptions and 146 remounts. All 1,440 injected defects were caught. The visual studio checked 599 correct and 459 faulty examples. The workshop passed its behavioral checks. Four animated Reef and Orbit frames differed in pixels between captures. The recorded behavior differed only in two draw counts. This leaves pixel reproducibility open for those animations.

Shipping controls applied 256 patches and caught all 256 defective variants. The backend replay covered 3,584 HTTP requests, 189 checks per PostgreSQL condition and 256 shader controls in each of Chromium and WebKit. These fixture measurements do not evaluate model-generated applications.

## Cost and remaining decision

One Secure Cloud A100 was allocated. Allocation through verified removal took 1,960 seconds. At the quoted $2.19 per hour the estimate is $1.19 against the $3 ceiling. The independent provider inventory check confirmed removal. Billing had no settled rows when checked.

Keep the new repair examples separate until a reviewed training mixture preserves family splits, diversity, token lengths and release evidence. The next hardware decision requires fresh authorization. Require a clean rehearsal on the current release and independent Rust, shipping and visual holdouts before promotion.
