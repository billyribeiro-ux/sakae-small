# V4 implementation diversity audit · December 31, 2026

For the next release, see the [prompt and architecture audit](V4_ARCHITECTURE_AUDIT_2026-12-31.md). The counts below describe the previous package.

**Local release for a Linux BF16 smoke test.** The [package](../exports/sakae-mini-v4-patterns.tar.gz) contains the training view, generators, frozen inputs, test fixtures and evidence. Two builds of the archive matched byte for byte. The [checksum](../exports/sakae-mini-v4-patterns.tar.gz.sha256) identifies 934 files in an 82,539,122 byte archive. The original [parent archive](../exports/sakae-mini-v4-diverse.tar.gz) is unchanged. No deployed model, training checkpoint or frozen benchmark was updated.

## What changed

I replaced 1,898 SFT rows and 1,518 preference pairs. The other 3,608 training records remain byte-identical. The [recipe book](v4_patterns.json) maps each prior ID to the operation used to regenerate the row. All 5,143 SFT examples stay in the training schedule, with 7,714 exposures at 1.5 epochs. All 1,881 preferences and 192 RL prompts remain eligible. Neither trainer downweights any example.

| Replacement family | Rows | Evidence |
|---|---:|---|
| Focused implementation tasks | 988 | Inserting the returned sections must restore the tested source byte for byte. The same constraint applies to the rejected version of each preference. Includes 420 interactive print, 32 scroll, 164 Axum and 54 WebGPU cases. |
| Compiler-driven repairs | 233 | Apply a localized edit to a previously mined defect, restoring the verified program. The underlying 320 Svelte and 160 Rust negative fixtures were also replayed. |
| Long-context tools | 152 | 353 exact edits restore Svelte scenes in multi-file snapshots. |
| TypeScript functions | 1,440 | 585 spatial, 236 responsive layout and 619 service tasks. Each has an independent numeric or selection oracle and a runnable defect. Includes 642 shipping reviews, 432 tool workflows, 249 XML edit/test cases and 117 direct implementations. |
| Interactive graphics | 215 | 143 perspective meshes with depth sorting and 72 planar graphics. 64 complete components and 151 integrations. See [the gallery](v4_browser/field.html). |
| WebGPU | 133 | Ordered transforms evaluated on 67 vertices each on Chromium SwiftShader and WebKit on Apple hardware. |
| Rust and WASM | 147 | 104 Axum handlers and 43 WASM drawing functions. The WASM target was compiled and behavior was tested natively. |
| Drizzle and PostgreSQL | 101 | 74 analytics queries and 27 write paths. Every write path was checked for rollback, concurrency, tenant isolation, stale revisions and denial. |
| Screenshot diagnosis | 7 | Reviewed against images or recorded DOM telemetry. These are prose judgments with no standalone executable. |

## Measuring similarity

The parent here is the previous combined training release. The [scanner](../pipeline/v4_patterns.py) compares SFT and preferred answers together, and rejected answers separately. It strips thinking text and includes supervised tool arguments. The independent extraction pass pulls out replacements, regression tests, labeled code, JSON slot values and tool writes. Five-token shingle sets use case folding and digit normalization. The cutoff is Jaccard similarity of at least 0.80. The syntax comparison removes string contents and identifier spelling, and requires at least 12 tokens and five nonalphanumeric tokens. Short nonempty edits still enter the extracted-code similarity test.

| Pair count | Parent | Release |
|---|---:|---:|
| Visible SFT or preferred, including 4,548 cross-stage pairs in the parent | 24,517 | 0 |
| Visible rejected | 7,594 | 0 |
| Matching syntax among preferred and supervised answers | 8,801 | 0 |
| Matching syntax among rejected answers | 1,056 | 0 |
| Extracted target code | 22,734 | 0 |
| Extracted rejected code | 5,813 | 0 |
| User prompts alone across SFT and preferences | 932 | 456 |

Rows can appear in multiple tests. The fixed empty PASS response is intentionally shared by 649 supervised or preferred answers and 484 rejected answers. No other normalized visible answer repeats within its comparison group. The decoded test covered 6,261 nonempty target bodies and 1,397 rejected bodies. Initially, testing only complete answers missed similar patch contents. Rechecking extracted bodies including one-line edits resulted in 43 more rows being selected and 127 prior replacements being revised.

All 7,024 raw user prompts are distinct. The 456 remaining similar prompt pairs involve unchanged rows, including related tool requests, reviews and workshop exercises. Eight pairs match after folding case and digits, including feature-name capitalization controls. No replacement is in those pairs. 230 replacements include an example from a separate training task for comparison. Complete source files, UI controls, message protocols, animation architectures and other building blocks still recur. Extracting a smaller task from an existing verified implementation changes what is supervised. It does not create a new underlying application.

The old top-level DPO shape counter fell from 1,537 to 1,379 on 1,795 non-PASS choices. It replaces all quoted strings with one symbol, so a JSON object carrying three code sections looks identical to any other three-string object. The 421 repeated objects account for that counter's five tied groups. For the same 1,781 DPO choices with enough extracted syntax to measure, distinct code shapes increased from 1,511 to 1,781. Neither measure establishes semantic uniqueness or model skill.

## Execution evidence and limits

- The [run record](v4_ready_runs.json) and [replay log](V4_PATTERN_REPLAY_2026-12-31.log) cover source checks, dry runs, the browser application and test totals. Fourteen source gates completed, including frozen grader controls. The base corpus audit reran 307 Rust SFT tests, 64 WASM checks, 1,782 TypeScript AST checks and 1,829 original preference checks. These counts overlap the training view.
- The new TypeScript probes checked 12,724 inputs. All 1,440 wrong implementations failed their regression tests. The native harness ran 1,456 HTTP probes and 215 drawing probes and detected all 147 faults. Both GPU backends detected all 133 faulty transforms.
- The new [browser driver](../toolchains/v4/web/field.cjs) matched each of 215 interactive endpoints across 1280 px animated and 320 px reduced-motion runs. All differed from their faulty counterparts. A second replay matched all initial, final and faulty states. The [prior gallery](v4_browser/interaction-lab.html) also retained all 123 final pixel hashes. Three animation frame counts differed with scheduling. Scroll fixtures exercised 64 cases per width at 390 and 1280 px with 32 negative controls per width. The production app passed at 320, 390, 768 and 1440 px under both motion preferences.
- The [processor](v4_ready_tokens.json) verified all 328 image positions and retained 160 training sequences of at least 20,000 tokens. Peak SFT length was 22,356 and peak DPO length was 5,286. No training or validation sequence was filtered. The 547 validation rows and 382 held-out prompts stayed locked. One additional clean validation item became eligible. Checkpoint selection remains frozen at 394 independent and 30 calibration items. The 123 diagnostic items include 38 outside the current overlap neighborhood.
- Local tests passed for the 100 V4 cases, 21 graders and five shared regressions. The unpacked archive passed all 121 V4 and grader cases, and all three dry runs matched the working copy byte for byte. All 14 red-team gold controls passed and all 14 faulty controls failed. Local tests used the [pinned toolchain](../toolchains/v4/versions.json). This pass did not upgrade dependencies or establish a new registry cutoff.

Use the [launch plan](../V4_PLAN.md) for the Linux NVIDIA BF16 rehearsal. GPU memory, CUDA kernels, learned behavior, generalization to unseen design briefs and comparative model scores remain unmeasured. The next evaluation should include blind side-by-side design review, interaction testing and debugging on held-out repositories. Do not infer model ranking from these fixture results.

