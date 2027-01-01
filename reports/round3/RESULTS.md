# V4 local first-pass audit

**Hold training.** The pinned BF16 base completed 6 of 32 primary tasks and 1 of 6 project-format tasks on its first attempt. That is **7/38, or 18.42/100**. The required result is 38/38. No V4 weights were trained, no deployment was changed, and this run used no cloud GPU. This is a measurement of the base model on a local panel. It cannot establish the quality of a future fine-tune, a ranking against another model or creative excellence.

[First-pass results](scores.json) · [Earlier repairs](repairs.json) · [Browser captures](renders.html) · [Verified examples](../../data/sakae_mini_v4_round3_candidate/verification.json) · [Archive](../../exports/v4-round3-local-evidence.zip)

## Model results

| Skill | Primary | Project format |
|---|---:|---:|
| Rust implementation | 0/4 | |
| Rust repairs | 0/4 | |
| WebAssembly | 1/2 | |
| TypeScript repairs | 1/2 | |
| Shipping decisions and patches | 3/6 | 1/2 |
| Tool selection and arguments | 1/2 | |
| Three.js | 0/3 | 0/1 |
| Motion and scrolling | 0/3 | 0/1 |
| Responsive layouts and modal behavior | 0/3 | 0/1 |
| Svelte state and interaction | 0/3 | 0/1 |
| **Total** | **6/32** | **1/6** |

The [prior run](../blind/RESULTS.md) scored 6/32 and 0/6. Task content and decoding changed, so the extra project pass cannot establish general improvement. The new panel consisted of 38 distinct briefs screened against existing training, validation and evaluation material. Their largest measured overlap with previous first-pass briefs was 0.094. Screening cannot establish what the original pretraining corpus contained.

The run used `Qwen/Qwen3.5-9B` at `c202236235762e1c871ad0ccb60c8ee5ba337b9a` on an Apple M3 Ultra. Each input consisted of one user request and, on two tool tasks, the available tool definitions. No system hints, examples, retrieval, compiler feedback, repair rounds or retries were supplied. Tool calls were parsed without executing them. The [lock](../../evals/round3/lock.json) binds the briefs, checks, release files and decoding configuration. Before inference, all 38 positive and 38 deliberately broken controls matched their expected outcomes. This verifies behavior on the controls. It cannot rule out specification mistakes.

On eight previously seen misses, direct decoding scored 1/8, unrestricted reasoning within 8,192 tokens scored 2/8, and a 3,072-token reasoning limit scored 3/8. These pilot results contribute no points. The selected configuration used the model's native reasoning boundary, 12,288 total tokens, temperature 0.6, top-p 0.95, top-k 20, and a batch seed starting at 20270101. Seven answers reached the cap. The record contains final response text and hashes, with no stored private reasoning trace.

## What failed

- **Native Rust** failed before any answer could pass the full contract. Six answers failed the single-code-block check and two reached compiler errors. A separate compile of all 12 extracted fragments found ten compile failures, one build with no tests and one fragment that passed its own tests. This diagnostic contributes no first-pass credit.
- **WASM and TypeScript** each passed one of two tasks. The pixel premultiplication answer failed behavior tests. The caption fix failed file format. The successful waveform and immutable-update answers also passed expanded edge checks. The waveform check traversed all 65,536 signed 16-bit values.
- **Shipping** failed on invalid JSON, incorrect fit ratios, and a malformed project review. The three credited compact reviews and one credited project review passed additional behavior checks. One tool edit used a different replacement string.
- **Visual output** produced 87 browser runs and 195 frames. Failures included an unavailable GSAP method, a blank lens scene, blocked external dependencies, broken dialog behavior, invalid Svelte syntax and outdated event syntax. Six model files in Svelte blocks produced four errors and six warnings under strict checking. A seventh requested Svelte component was returned as HTML. Chromium used software WebGL. Browser checks cover measurable behavior, layout and selected accessibility rules. They do not measure GPU performance on a phone or constitute a design award assessment.

Two checks needed correction. The edit request left the word “once” ambiguous. The model included it in the replacement and the original scorer rejected it. The degrees-to-radians reference overflowed for large finite inputs. The model returned invalid JSON on that task. [Revised fixtures](revised-fixtures.json) quote the edit strings and test a more stable radians conversion. Both pass their positive controls and reject the broken variants. The original scores stand.

## Corrections and verification

1. Reproduced and corrected the **26 earlier misses**, **all six earlier project failures**, and an additional credited TypeScript answer that reused the original array for a missing index. The [33 corrected files](repairs/) passed their replay checks. The earlier answers produced 96 browser runs and 212 frames. The corrected versions produced 128 runs and 371 frames.
2. For the 31 current misses, supplied **29 additional file-level corrections** in [regressions](regressions/) and the two fixture revisions above. The 29 include eight Rust libraries, a WASM library, a TypeScript fix, three shipping decisions and 16 visual examples. The visual corrections passed 120 browser scenarios. These answers are maintainer work completed separately from inference and remain outside training.
3. Verified 18 independent [practice examples](../../data/sakae_mini_v4_round3_candidate/practice.jsonl) and rejected 18 deliberate mutations. Six cover visual work, seven cover Rust or WASM and five cover TypeScript or shipping. The real SFT encoder retained all 9,863 supervised tokens, including each final end marker. The longest encoded row was 2,035 tokens. The candidate set remains separate from the signed-off inputs. The [verification file](../../data/sakae_mini_v4_round3_candidate/verification.json) includes per-example results and lexical overlap checks.
4. Built all 17 corrected and independent Svelte components using the locked SvelteKit configuration, strict checking, `vp lint` and `vp build`. Production preview verified 34 server-rendered and interactive route checks. All 38 corrected and independent interfaces passed a separate set of 190 viewport checks. Those probes also exercised keyboard activation and switching the reduced-motion preference. The offline gallery decoded 296 unedited browser captures at both review widths.
5. Isolated the canvas for the four earlier Three.js repairs and two practice scenes. Measured progression, reversal, final state and reduced motion. An extra instanced-only scene passed even with fewer than three model-view matrix uploads. A static scene with changing labels failed. This supplementary test avoids mistaking UI label changes for 3D motion.
6. **203 project tests, 36 earlier grader tests and ten new tests passed.** Preflight verified 539 files and the active package of 5,215 SFT training rows, 547 validation rows, 1,881 preferences and 192 RL prompts. No previous dataset, model or frozen decision was replaced. The [workspace inventory](evaluated-files.json) records the exact checks by file, including files checked only by hash. Dependencies, temporary builds, skills and hidden files were excluded. Historical training and superseded model tests were outside the rerun.

## Release decision

The existing release gate still refuses its immutable 6/32 record, and the new 38-task check exited with code 2. The corpus cannot raise an unchanged model's score before training. For a mandatory pretraining threshold, the next meaningful comparison is another suitable base checkpoint under a fresh sealed protocol. Keep this panel as regression data. Preserve the requirement for a first-pass score and keep repaired evaluation answers out of supervised training.

The [earlier coverage audit](../blind/coverage.json) found no standalone HTML-block or two-key shipping-verdict targets in the active 5,215 rows. The candidate set begins to address those gaps. Further coverage should prioritize standalone Three.js and SVG delivery without external dependencies, cancellation-safe Rust, exact JSON contracts and Svelte 5 interaction repairs. The current results give no basis for assuming that increasing example count alone will achieve 100/100.

## Recheck locally

Use the pinned project environment from the repository root. The first command verifies archive membership, hashes, local sources, frame evidence and model decisions without loading weights. The last command should reject this release.

```sh
python evals/round3/evidence.py
python -m pytest -q evals/round3/test_round3.py
python pipeline/v4_preflight.py
python pipeline/v4_firstpass_gate.py
```

The live checker also reconstructed all model input token hashes using the pinned local tokenizer. The archive omits model weights and depends on this workspace and the unchanged prior evidence archive for the earlier replay.

