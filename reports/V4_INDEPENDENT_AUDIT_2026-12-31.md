# Sakae Mini independent audit • 31 December 2026

**Audit complete. Hold V4 training.** The local V3 DAPO-16 exports loaded successfully. V4 reproduces the saved test results, but the training sequence construction, target patches, validation design and RL stopping logic need correction before a paid run.

This review covers the working tree at HEAD `5900511` including local changes, the two model directories, the retained V3 adapters, all 15 saved reports and both named plan documents. [Evidence and affected row IDs](V4_INDEPENDENT_AUDIT_2026-12-31.json) includes 243 observed SHA-256 fingerprints and fresh gate results. Those fingerprints establish a baseline for future comparisons. No source files, datasets, previous reports, model settings or weights were changed. No RunPod launcher, training, deployment or paid inference ran.

## Findings that affect training

### 1. Stage 2 constructs malformed sequences for all 1,200 pairs

`dpo_train_v4.py:146–153` always enables thinking and appends raw completions. The deployed Qwen template already ends the generation prompt with an opening `<think>`. On both chosen and rejected sides, 900 completions add another opening tag and close only one. The other 300, all auditor pairs, start JSON inside an unclosed thinking block. This affects all 2,400 training sequences, including the chosen NLL anchor. The dry run checks fields and pair inequality only. `pipeline/build_v4_apex_corpus.py:1411–1542` synthesizes fixed preferences before Stage 1. The on-policy description is inaccurate.

Render full assistant turns and derive completion token IDs after an exact prompt-prefix check. Disable thinking for JSON-only rows. Verify decoded boundaries, one end token, visible content and loss masks on every pair. Require positive optimizer progress and account for every skip.

### 2. At least 220 preferred auditor patches break their supplied snippets

I applied the exact search and replacement text from the new auditor FAIL answers. All passed the existing JSON schema check. The following defects are disjoint.

| Target | SFT train | SFT valid | DPO chosen | Reproduced error |
|---|---:|---:|---:|---|
| Rust parsing | 26 | 4 | 80 | Removing `.unwrap()` leaves a Result in a function returning usize or u16. rustc E0308 |
| SvelteKit DELETE | 27 | 3 | 0 | The patch references undeclared `locals` and an unimported `error`. TS2304 and TS2552 |
| Svelte prop capture | 0 | 0 | 80 | The patch calls `untrack` without importing it. TS2304 in the extracted script |
| **Total** | **53** | **7** | **160** | **220** |

The Rust checks used rustc 1.100.1 in library mode. TS 7.1.2 checked the handler with Kit available and a declaration for the external database helper. Svelte compiled the 80 DPO components without warnings, but TypeScript found the missing name with the runes declared. Also, 280 of 420 new FAIL responses cite a line that does not contain the patch search text. This count overlaps the table.

Fix the generators at `pipeline/build_v4_apex_corpus.py:1162–1243,1445–1486`. Apply each patch to its input, verify its location, then type-check and exercise the changed behavior. In `pipeline/build_rlvr_v3_prompts.py:181–187`, eight supposed Rust examples contain TypeScript-style `export function`, including four labeled PASS. Correct both sides of those pairs.

### 3. Validation overstates generalization

There were zero exact train/valid message duplicates and six validation rows with identical user text in train. After replacing decimal digit runs with a common placeholder in sorted message JSON, **all 142 newly generated validation rows** match a train row. Of 180 auditor twin pairs, 34 span the split. The 1,200 DPO chosen responses collapse to ten distinct forms under digit replacement. These are template similarity measurements, not proof of memorization.

The builder shuffles individual rows within pillars at `pipeline/build_v4_apex_corpus.py:1601–1618`. Group by task family and twin before splitting, then reserve independently authored problems. `sft.py:507–586` uses 192 of 638 rows for checkpoint selection, silently excludes failed encodings and nonfinite losses, and returns zero for an empty evaluation. Require explicit coverage and a valid nonempty result.

### 4. Stage 3 can save an over-limit policy and report unperformed steps

At `rlvr_grpo_v3.py:182–245` old and new policy scores use the same parameters before the only update. With deterministic forwards the ratio is one, so the asymmetric clipping thresholds have no practical effect. KL is measured before the update, the optimizer runs, then a breach sets the counter to the requested maximum. The final save still writes that policy and returns success. Zero-variance skips can exhaust all four passes with too few updates, also returning success. The schedule interleaves prompts without guaranteeing an update per track.

Keep the actual update count, record the stop reason and per-track attempts and updates, and save or restore a verified in-budget checkpoint. Test early stopping and all-flat schedules. If clipping is intended, validate it against a fixed rollout policy across real policy changes. Isolate generated Rust compilation and test execution from training credentials and storage. The graders invoke Cargo directly with the inherited environment, and offline dependency resolution provides no process isolation.

### 5. The launcher and promotion rules disagree with the plan

- `runpod_v4_apex_pipeline.sh:80–89` rehashes train and DPO only. Validation is trusted via a saved boolean. The images and RLVR bank have no enforced content lock. The trainer's benchmark guard in `rlvr_grpo_v2.py:145–162` returns no leaks for missing files and compares only IDs and top-level prompts.
- The launcher uses 1.5 SFT epochs at 2.5e-5, a 0.12 anchor and KL EMA 0.10. The plan specifies 2 epochs at 1.2e-4, 0.10 and 0.012. The planned interstage probes and eight-step mini-evaluations are absent. The plan also lists 184/200 and 176/200 in different sections. Reconcile settings and thresholds before comparing candidates.
- `export_mlx6.py:40–52,304–322` tests next-token KL on three short prompts with common mean/peak limits 0.015/0.05. The plan calls for Q8 0.002/0.005 and Q6 0.008/0.015. Both current receipts meet the tighter limits. Future exports can pass the script while missing them. The exporter removes an existing target before renaming staging. Preserve a rollback copy until reload checks pass.
- `evals/sakae_small_promotion_gate.py:30` expects the committed lock hash `e4bc6cbd…`. The working lock and SFT use `3d91c980…`. The sole file change renames the project from Sakae Small to Sakae Mini. Replaying the 14 legacy promotion tests with the committed lock in isolation restored 14/14. Resolve the intended lock consistently. The legacy gate does not implement the full V4 contract.

## Independently verified results

| Area | Result and interpretation |
|---|---|
| Deployed models | Both Q8 and Q6 generated the expected digit in a short offline MLX text test. Each index matches all 1,289 tensors, payload byte totals, quantized packing and finite floating-point checks. Both include identical 333-tensor vision towers, 29 MTP tensors, matching tokenizers and the pinned chat template. |
| Provenance | Both receipts name Qwen3.5-9B revision `c2022362…` and DAPO checkpoint 16. Recorded mean/peak KL are 0.000677/0.001595 Q8 and 0.004793/0.009031 Q6. Receipts contain no shard or adapter hashes. The pinned BF16 snapshot was unavailable through the exporter, so fusion lineage and KL remain receipt-based. |
| Serving | Both saved oMLX profiles show temperature 0.6, presence penalty 0.5, MTP enabled and forced sampling off. Exported generation files specify 0.35 and 0.4. The profiles matter for reproducing results. Live server throughput, image inference and speculative decoding were not rebenchmarked. |
| Adapters | SFT and DAPO 16/32 each have 496 finite F32 LoRA tensors, matching shapes, rank 64, alpha 128 and no visual/MTP keys. A temporary 70/30 DAPO-16/SFT blend matched the intended per-tensor arithmetic on all 496 tensors. Blending A and B separately includes cross terms in the effective update. The tool does no Pareto selection. |
| Data | Regenerated train 4,720, valid 638, DPO 1,200 and RLVR 192 byte for byte using builder functions. All three receipt hashes matched. RLVR has six tracks of 32 and SHA-256 `f44a17b1…`. DPO has four categories of 300. |
| Images | All 214 references resolve, 209 train and 5 validation. They use **76 distinct PNGs** out of 142 on disk. All 142 decoded, none were symlinks and no referenced image bytes crossed the split. Absolute source paths rely on SFT's image-root fallback. |
| Tokenization | Q8 template and tokenizer replayed all 6,750 training items. SFT text-side labels had no under-four-token examples. Max lengths were 15,489 train, 15,447 valid and 14,975 DPO. Image placeholders were not expanded with the CUDA training processor. Token counts alone missed the DPO defect. |
| SFT and DPO gates | Both SFT gate outputs matched the receipt, including 1,536 train and 223 valid Svelte blocks with zero errors or warnings. The exhaustive rerun matched all saved counts, including 450 chosen and 150 rejected Svelte blocks, 1,200 pair checks and 440 selected auditor schema checks. Its Rust tests cover **440 SFT and 300 chosen modules in two batched crates**. WASM checked 40 modules. The 673 other inherited SFT Rust fences were outside this live replay. |
| TypeScript | The SFT gate only counts TS fences. The exhaustive parser loaded TypeScript 6.0.3 despite its 7.1 label. An independent 7.1.2 CLI syntax pass with `--noCheck --noEmit` succeeded on all 1,524 extracted blocks plus 300 additional DPO XML file writes. This leaves semantic type checking to separate checks. |
| Browser | Fresh install, Kit sync, type check, lint, build and three Chromium renders reproduced the saved result exactly. One assembled sample app passed desktop, mobile and reduced-motion emulation, including the editor interaction. This does not verify every training project, accessibility or actual animation suppression. |
| Tests | All 27 named rigor tests passed with no skips. All three dry runs, launcher syntax and 35 CLI flag checks passed. Python syntax compilation passed for 165 top-level and module files. Seven additional auditor tests passed. Two extra-suite helpers passed. The external 44-case fixture and pytest were absent. |
| Broader regression tests | In a temporary copy, `test_pipeline.py` and the legacy promotion suite produced 29 passes, four failures, two errors and three skips across 38 tests. Besides the lock mismatch, missing V2/staging data and a 1.0 versus 1.1 reward assertion affected results. The existing tree included 34 tracked deletions, 26 modifications and 80 untracked status entries. Many V4 inputs and scripts are untracked. A checkout of HEAD alone cannot reproduce this workspace. |

## Benchmark evidence and limits

Both frozen benchmarks regenerated with identical SHA-256 hashes. All 300 gold controls passed and all 300 supplied negatives failed. The saved task IDs, totals and per-track scores reconcile to **119/200 plus 43/100 = 162/300**. Bench-200 names the pre-promotion DAPO-16 alias, while Stack-100 names the promoted alias. No fresh model benchmark was substituted for these historical scores.

| Saved Q8 evaluation | Result |
|---|---|
| Bench-200 | Rust 0/40, WASM 9/10, Svelte 23/35, Kit 12/15, agentic 48/50, auditor 27/50 including 2/25 true blocker detections |
| Stack-100 | Drizzle 5/25, motion 7/25, GPU/WASM 12/25, IDE 19/25 |
| Red-team and stress | 9/14 including two tool-call API errors, and 2/3 stress cases |

The V3 log shows 33 updates, including one Rust update at step 16, and 22 zero-variance Rust skips. This contradicts the plan's assertion that every Rust group was skipped. The old Q8 rollback directory described in the Google audit is absent. The original baseline uses an earlier bench hash. Its corrected 107/200 combines a saved 100/200 run with a separate 15-task rerun.

- Independent comparison of user text found no exact matches against Bench-200, Stack-100 or SAB70, and no shared 12-word spans against the first two. SAB70 has message-only inputs omitted by the default shingle loader. Shared spans appeared in 746 train and 74 valid rows, dominated by shared schema wording. This alone does not establish answer leakage.
- All 25 Stack IDE prompts measured 12,953–13,135 tokens after normalizing tool arguments. Fifteen require parsing serialized JSON arguments before direct local Jinja rendering. A serving layer may already do this. The saved stress replay measured 14,216–14,309 prompt tokens. Neither result establishes 20K performance.
- Additional negative controls revealed false passes. The direct Drizzle stress case accepted an empty unrelated text-file write. The shader grader accepted a comment containing required terms. The XML detector missed a missing closing tool-call tag. Stack TS syntax grading accepted a type mismatch and returns success when no compiler is found. Both benchmark runners bypass lock verification if the lock is missing.
- The saved benchmarks omit full responses and model fingerprints. Archive graded outputs, tool versions, serving settings and exact model hashes for the next comparison.

**Recommended order** — Correct the generator and DPO boundary first. Rebuild family-separated splits and rerun patch-level checks. Then test RL termination, strengthen negative controls and align the locks and promotion contract. Run a small GPU memory and gradient check before committing to a full run. Stage 2 currently constructs full-sequence logits and holds both policy graphs without Stage 1's checkpointing. Actual CUDA memory use and optimizer behavior remain unverified.
