# Sakae Mini V4 • Pretraining evidence

31 December 2026

**Keep V3 serving.** The rebuilt V4 release candidate passes the local data and browser checks. A Linux BF16 smoke run, trained V4 outputs and a matched Astra evaluation are still pending. No paid jobs, weight changes, deployment switches or external prompt submissions were made.

## What happened to the 965 flagged preferences

The [lineage audit](v4_similarity.json) contains every flagged ID and its disposition under `transition.by_id`. A second implementation compared every unordered pair directly. It reproduced the old neighbor counts, including 4,091 edges affecting 965 rows. A neighbor must match **both** the user request and the visible preferred answer at a set Jaccard similarity of at least 0.80 on five-token sequences, with digit runs masked and case folded. Reasoning, IDs and other metadata do not count. The same peer must satisfy both comparisons.

| Measurement | Prior release candidate | Current |
|---|---:|---:|
| Published DPO preferences | 1,712 | 1,829 |
| Pairwise comparisons | 1,464,616 | 1,671,706 |
| Rows with a joint near-neighbor | 965 | **0** |
| Distinct visible preferred answers | 1,580 | 1,770 |
| Distinct normalized requests | 1,712 | 1,829 |
| Supervised training examples | 4,914 | 5,091 |
| Supervised examples with a joint near-neighbor | 1,408 | 1,475 |

Of the 965 flags, 524 were retired, 336 changed, and 105 remain intact with their neighbors removed. The other 747 original pairs remain intact. The selection retained 641 of the new preference candidates. The [prior package](../exports/v4_before_refinement.tar.gz) preserves the starting point.

The [curator](../pipeline/v4_curate.py) favors sparse neighborhoods. It enforces unique normalized requests, removes repeated preferred implementations, and permits only the canonical clean-review response to repeat. Sixty clean reviews share that JSON. The new UI repairs use a single anchored edit. Print and scroll commissions now describe the intended behavior without embedding nearly the entire solution. These changes affect what a row asks the model to do.

**Limits of the measurement.** The [structural inventory](v4_diversity.json) finds 1,512 punctuation patterns. There are still 1,308 preferences with a similar answer, 100 with a similar request, and 294 normalized Rust or Svelte solutions also seen in SFT. The examples include combinations of related behaviors. They cannot be counted as 1,829 independent software projects. In SFT, the new technical examples increased the joint-neighbor count by 67. The verified launcher downweights those 1,475 rows. Its [batch planner](../v4_policy.py) separated all 28 joint SFT collisions and all 127 single-axis DPO collisions from the seeded shuffled orders. It preserves the membership of each epoch, including its fractional tail. Any effect on trained quality is unmeasured.

Validation remains 547 examples. The SFT checkpoint score uses 394 outside measured training neighborhoods and 30 clean controls. The remaining 123 are diagnostic. There was no exact normalized prompt overlap between training and validation. The two frozen task suites, 70 historical auditor items and 12 additional holdouts had zero near-matching training prompts under the audit rule. Training and validation had zero shared referenced image payloads.

## Runtime evidence

The [candidate inventory](v4_contracts.json) covers 2,526 proposed preferences. The gates exercise additional controls deliberately kept out of training. The table separates the number published from the size of each test pool.

| Area | Published SFT / DPO additions | What was replayed |
|---|---:|---|
| Rust and Axum | 32 / 224 | 3,584 router requests across 256 correct handlers and 256 mutants. Body bytes, headers, status codes and error precedence. |
| Drizzle writes | 31 / 18 | 189 correct transactions and 189 defects against PostgreSQL 18.7. Separate-client races, tenant separation, denied states, stale writes and outbox rollback. |
| WGSL motion | 48 / 175 | 256 valid and 256 defective kernels on each of Apple WebKit and Chromium SwiftShader. Each ran 67 input vectors and an out-of-range sentinel. |
| Motion shipping review | 64 / 224 | 256 exact patches passed their TypeScript assertions. Each assertion detected the corresponding defective implementation. |
| SvelteKit applications | 2 / 0 | Two complete two-route examples. Nine browser and viewport combinations per app, including failed storage, retry, keyboard, back and forward, reload, overflow and automated accessibility checks. |

[Capability results](v4_capabilities.json) • [Route results](v4_routes.json) • [Current desktop](v4_browser/current-home-1440.png) • [Current mobile](v4_browser/current-home-390.png) • [Beacon desktop](v4_browser/beacon-home-1440.png) • [Beacon mobile](v4_browser/beacon-home-390.png)

WGSL maximum component error was 0.000224 for SwiftShader and 0.0000002385 for Apple. The smallest rejected error was 0.10547. The [GPU driver](../toolchains/v4/web/gpu.cjs) uses separate bounds for ordinary and composite trigonometric calculations, informed by [WGSL floating point accuracy](https://www.w3.org/TR/WGSL/#floating-point-accuracy). SwiftShader is software rendering. Browser viewports simulate phones.

The [compiler audit](v4_exhaustive_e2e_audit.json) ran 307 supervised Rust tests, 170 tests in 144 preferred Rust modules, 64 WASM target checks, 1,782 TypeScript syntax checks, 488 warning-free preferred Svelte compilations and 516 auditor schema checks. Axum dispatch tests are separate. The [inherited Rust audit](v4_inherited_rust.json) retains one quarantine. [Patch tests](v4_repairs.json), [mined diagnostics](v4_mined.json), [17 UI regressions](v4_ui_regression.json), [599 interactive studies and 459 defects](v4_studio.json), [scroll tests](v4_scroll.json), [Kit, WASM and shader integration](v4_integrations.json), [viewport and motion checks](v4_e2e_browser_build_gate.json) and [frozen grader controls](v4_controls.json) ran locally. The 100 repeated study captures matched the training references byte for byte.

## Training changes and limitations

A whitespace-only replacement had passed the frozen review grader in the regression test. The [training reward](../pipeline/v4_ship_reward.py) now checks the affected file, line, evidence, unambiguous edit, reproduced reference and presence of a regression specification. The 16 clean cases retain the false-positive penalty. Alternative repairs receive partial credit when grounded. The evaluator does not execute model-supplied regression text. Some alternative correct edits may be undervalued. The historical grader remains unchanged.

The [WASM numerical driver](../pipeline/v4_numerics.py) checked 32 positive and 32 negative fixtures as native Rust and in a WebAssembly runtime. The training path requires an isolated Linux verifier for generated Rust. Eight prompts request additional exports, whose complete semantics remain unverified and receive a reduced reward. The checks exercise representative numeric witnesses. They do not prove general correctness. Additional independent tests remain useful for the open-ended requirements in [the Rust, Svelte and Kit prompts](../pipeline/v4_tracks.py).


## Release state and remaining tests

* The [rebuild](v4_rebuild.json) reproduced 247 files plus the RL prompt bank byte for byte. The [processor replay](v4_token_audit.json) covered 5,091 train rows, 547 validation rows, both sides of 1,829 preferences, 192 RL prompts and 315 evaluation inputs. No row was dropped by the training filters. The longest training sequence used 22,263 tokens. The longest preference used 5,286. All 160 long supervised examples exceeded 20K. The vision processor resolved 314 image references to 176 distinct payloads.
* The [test record](v4_regression.json) shows 77 focused passes including seven evidence-corruption checks. Across the whole checkout 111 passed, 24 failed and two were skipped. The same 24 test names failed before this revision. Fifteen require V1 data or its lock, six require V7/V8 receipts or trainer configs, one requires missing Forge sessions and two require V2 or staging data. Running current pipeline tests with Git data at 5900511 passed 24/24 in isolation. This leaves the working-tree failures intact. The external benchmark bundle and legacy V10 or model snapshot were unavailable.
* The [registry report](v4_registry_versions.json) records 98 stable-version lookups as of 31 December 2026. The [version inventory](../toolchains/v4/versions.json) follows Node LTS. All 54 packages in the pinned macOS environment passed dependency checks. Transformers 5.27.1 requires tokenizers below 0.24, so both environments retain 0.23.3. PostgreSQL 18.7 was the local test engine. The [workspace inventory](workspace_files.json) records the check type for each file. Hashes and syntax checks do not establish runtime behavior. Skills remain excluded under the opt-in instruction.
* Recheck the [release lock](../toolchains/v4/release.json) using `WORKSPACE="$PWD" bash runpod_v4_apex_pipeline.sh --verify-only` in the pinned Python 3.13 environment. The [launcher](../runpod_v4_apex_pipeline.sh) expects 1.5 SFT epochs by default and 115 DPO updates at 16 pairs per group, including the five-pair tail. The DPO run is offline. Its negative examples come from the corpus.
* Before a full training run, measure peak memory, gradients and reference preservation on Linux BF16 hardware with the longest multimodal batch, the longest DPO example, and one rollout group. Verify bubblewrap and offline dependencies on the actual host. Require the [promotion criteria](../V4_PLAN.md), blind visual review, physical-device checks and measured throughput before changing a live route.

## Model choice and Astra comparison

The [existing matched V3 replay](v4_live_comparison.json) favored Q6 with 133/300 versus Q8 with 117/300 at a 1,024-token output cap. Q6 detected 3/25 defective changes and Q8 detected 1/25. Both passed 0/25 motion tasks. Use Q6 as the measured default with a human shipping reviewer. The [live file hashes](v4_live_hashes.json) matched all 32 current files. All 600 archived completions matched the recorded response digests and all seven evaluation input digests were unchanged. These results describe the frozen test budget.

[OpenAI's Astra documentation](https://developers.openai.com/api/docs/models/gpt-6.3-astra) describes the model and its reasoning settings. It supplies no matched result for this private workload. The [new evaluation manifest](v4_matched_manifest.json) is marked unmeasured. It freezes 300 graded tasks, six [visual briefs](../evals/benchmarks/v4_visual_holdouts.jsonl), six [application briefs](../evals/benchmarks/v4_transfer_holdouts.jsonl) and three 20K inputs. The proposed comparison uses one attempt with an 8,192-token limit per task, with each provider's reasoning settings and actual usage recorded separately. Tokenization differs across models. Compare this protocol separately from the historical 1,024-token run.

The [offline comparison tool](../evals/v4_matched.py) accepts two independently graded directories. It checks completeness, prompt, case and response digests, model revision consistency, budgets, grader revision and the blind-review checklist. Retain raw completions, grader logs and screenshots for independent inspection. The tool cannot authenticate the model provider or the reviewer's observations. It reports losses by task and track. A tied aggregate, a shared failure or a passing training fixture cannot demonstrate parity.

