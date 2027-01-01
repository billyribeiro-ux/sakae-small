# V4 candidate 7

**January 1, 2027 · Local work only.** The candidate extends the [previous handoff](V4_HANDOFF.md). The sealed Round 6 corpus and baseline remain intact. No V4 checkpoint or serving change was produced. No new paid Pod was launched.

**Result** — The [latest local run](reports/candidate7/ownership-stress/scores.json) passed 8/8 builds and 8/8 repairs on the first attempt. The [four-group replay](reports/candidate7/ownership-paired/scores.json) passed 32/32 in each category after at most one feedback turn. The previous CUDA repair score remains 7/8. Budget one additional **$29–$49** RunPod attempt for training and evaluation, with the assumptions below.

## Rust evidence

The model is Qwen3.5-9B at revision `c202236235762e1c871ad0ccb60c8ee5ba337b9a`. Each group consists of eight sampled completions of one known training-bank Axum exercise. The repair version starts from an existing module that releases a semaphore permit before an asynchronous write finishes. Every response runs in the existing isolated, offline Rust worker. The first pass uses the project's public guidance. Only failures receive one corrective generation. The worker, hidden tests, scoring and retry limit remain unchanged.

| Evidence | Build | Bug fix | Interpretation |
|---|---:|---:|---|
| [Last H100 NVL smoke](reports/continuation/summary.json) | 2 → 8 of 8 | 3 → 7 of 8 | Disposable Round 6 SFT and DPO updates. Failed the joint gate |
| [First new local seed](reports/candidate7/fresh/retries/scores.json) | 7 → 7 of 8 | 7 → 8 of 8 | The callback control also went from 0 to 8 of 8 |
| [Four predeclared batches](reports/candidate7/confirm/retries/scores.json) | 28 → 31 of 32 | 29 → 31 of 32 | One moved Arc and one discarded permit remained |
| [Same initial draws and seed](reports/candidate7/paired/scores.json) | 28 → 32 of 32 | 29 → 32 of 32 | Paired development result. Every original failure was regenerated once |
| [Next seed, 20270204](reports/candidate7/prospective/initial/scores.json) | 8 of 8 | 8 of 8 | First attempt, no prefilling or revision needed |

The difficult build and repair drafts were also tested in isolation with eight sampled retries each. The [initial stress result](reports/candidate7/prospective/retries/scores.json) was 3/8 builds and 8/8 repairs. All five failed builds moved shared state before it was needed by later assertions. A [build-only change](evals/candidate7/ownership7.py) calls out the two moved handles by name. With the same initial drafts and seeds, the [final stress result](reports/candidate7/ownership-stress/scores.json) was 8/8 builds and 8/8 repairs. The [full paired replay](reports/candidate7/ownership-paired/scores.json) retained all prior successes. The known-draft stress tests are diagnostic. Repeated outputs and reused inputs make them unsuitable for estimating an independent success probability.

The first attempt to score the last stress run stopped because the scorer read the prior experiment plan. The [binding correction](evals/candidate7/ablation7.py) checked the saved plan and input hashes and verified that only the eight build prompts changed. It graded the already saved generations. The original log and corrected result are both retained.

The numeric seeds are reproducibility parameters. The local MLX runs use the pinned unadapted weights. Replays are separate experiments, each starting with the original draft. They never consume another experiment's corrected answer. They measure feedback on this training exercise. They do not establish general performance on eight independent tasks or the trained model. The synthetic callback reproduction was made by deleting a success return from a passing local draft. The earlier GPU run retained hashes and diagnostics, so this control cannot reconstruct its exact draft.

The revision prompt removes the duplicate broken working copy, preserves the latest draft and compiler feedback, and distinguishes a wildcard from an underscore-prefixed binding. The build guidance separates exhaustion from failing storage and checks ownership of handles that tests still use. None of the model-generated Rust drafts were added to training.

## Visual data

[Browse the before and after images](reports/candidate7/gallery.html) · [Source](evals/candidate7/lessons) · [Corpus receipt](data/sakae_mini_v4_candidate7/V4_APEX_CORPUS_RECEIPT.json)

The [original result](reports/round6/fresh.json) missed all 16 visual, motion, 3D and Svelte cases. The [prior coverage counts](reports/round6/coverage.json) motivated a narrow, tested addition. The candidate adds 12 new supervised responses and eight visual preference pairs. Four of those pairs came from the previously staged [Round 6 set](data/sakae_mini_v4_round6_candidate/verification.json). Its scroll example requires the independent subject-motion test to catch a jump at the endpoint. The new rows teach code generation. The original 340 image placements are unchanged.

| Coverage | Before | Candidate |
|---|---:|---:|
| Supervised rows | 5,252 | 5,264 |
| Preference pairs | 1,897 | 1,905 |
| Supervised targets containing an HTML fence | 9 | 17 |
| Preference targets containing an HTML fence | 0 | 7 |
| Supervised targets containing GSAP tween or timeline calls | 10 | 15 |
| Supervised targets containing showModal | 11 | 14 |
| Validation rows / checkpoint selection rows | 547 / 424 | 547 / 424 |
| RL prompts | 192 | 192 |

The 16 new examples each have a one-defect control. The [final browser records](reports/candidate7/verification.json) contain 126 passing positive runs and 126 control runs, with 735 frame hashes. The grader detected every defective example. Four reduced-motion cases correctly bypassed the intentionally broken animated branches. The other 122 control runs failed as expected. Three.js used Chromium WebGL. The other examples used Chromium, Firefox and WebKit. Tests cover keyboard behavior, modal focus, Escape, state, live regions, animation reversal, reduced motion, perspective draws, selected accessibility rules and external requests. Passing these checks cannot establish visual taste or a gain in model accuracy.

The [additional overlap audit](reports/candidate7/overlap.json) compared briefs, answers and rejected sides against earlier work. Maximum five-token Jaccard similarity was 0.2741 across the 297 additional historical prompts and repair files. The full [similarity scan](data/sakae_mini_v4_candidate7/similarity.json) checked 382 frozen prompts. All 5,264 supervised rows fit the distinct core. The validation and RL files are byte-identical to Round 6.

The [real processor audit](reports/candidate7/tokens.json) found zero filtered rows. The [trainer dry runs](reports/candidate7/runs.json) schedule 7,896 SFT exposures in 494 updates, 1,905 preferences in 120 updates and up to 64 RL updates with groups of eight. The last DPO batch contains one pair. The trainer normalizes the actual final batch. All 31 initial DPO batch conflicts were separated. A [tiny CPU network](reports/candidate7/tiny.json) exercised the added targets with real masks and a folded vocabulary, changed the policy and kept the reference frozen. It provides no 9B quality score.

## Additional RunPod budget for one attempt

**Plan for $29–$49 in new RunPod usage. A $60 spending ceiling would leave about 20% above the high scenario.** This assumes one uninterrupted training sequence, three stage checks, one full finalist evaluation, and local grading and export checks. The high scenario is a planning allowance. Repeated training, longer outputs, cloud interruptions or another round of model development can exceed it. No full run has been authorized.

| Stage | GPU | GPU hours | USD |
|---|---|---:|---:|
| New disposable rehearsal | H100 NVL | 0.28–0.43 | $0.91–$1.36 |
| Environment, transfers and reloads | A100 SXM | 0.50–1.50 | $1.10–$3.30 |
| Supervised training | A100 SXM | 2.31–3.45 | $5.09–$7.60 |
| Preference training | A100 SXM | 0.71–1.51 | $1.57–$3.32 |
| Compiler-graded RL | A100 SXM | 3.04–6.08 | $6.69–$13.38 |
| Three 38-task checkpoint screens | H100 NVL | 1.09–1.63 | $3.48–$5.22 |
| One 315-case finalist panel and 14 red-team cases | H100 NVL | 3.14–4.70 | $10.04–$15.06 |
| **Total from unrounded figures** | | **11.07–19.29** | **$28.88–$49.24** |

The [logged RunPod CLI quotes](reports/candidate7/quotes.json) were $2.19/hour for an 80 GB A100 SXM and $3.19/hour for an H100 NVL. The [billing documentation](https://docs.runpod.io/accounts-billing/billing) specifies per-second billing and $0.10/GB/month for running container disks. The calculation includes 88 GB of temporary disk per running Pod at approximately $0.012/hour. There is no persistent network volume in this scenario. Storage, availability and rates should be rechecked at launch.

The [calculation](evals/candidate7/estimate7.py) and [machine-readable estimate](reports/candidate7/estimate.json) use the following evidence and assumptions.

- The [previous A100 receipt and log timings](reports/candidate7/timings.json) show 5,029 seconds for the same model revision, rank 64, 3,442 examples and six validation points. The pinned processor counted [7.23 million prior training tokens](reports/candidate7/sakae_mini_v3_google_clean.tokens.json) and [13.23 million scheduled V4 tokens](reports/candidate7/sakae_mini_v4_candidate7.tokens.json). The lower case keeps estimated startup and validation time fixed. The upper case scales all elapsed time by tokens and allows another 35% for long sequences.
- Both DPO sides total 3.12 million tokens. The implementation includes two extra forward passes per side for reference and policy scoring. I assumed 1.5–2.5 times the SFT token cost. There is no complete V4 DPO timing yet.
- The previous eight-sample RL run took 5,639 seconds for 33 updates. Scaling to 64 gives 3.04 hours. The upper case doubles that allowance for skipped groups, compiler latency and drift probes. The stricter V4 KL limit can terminate a run early.
- The [H100 generation log](reports/round6/fresh.json) measured 1,303.9 seconds for 38 tasks and 224,746 output tokens. The budget scales by case count with up to 50% additional time. Actual batching and response lengths could differ substantially. The [315-task manifest](reports/v4_matched_manifest.json) includes the 200-task and 100-task suites, 12 visual and transfer cases and three 20K cases. The agent and auditor subsets are already included. The 14 additional red-team cases are counted once. Each extra full finalist pass would add roughly $10–$15 at these assumptions.
- If checkpoint generation and grading can run on the Mac, the estimated RunPod portion falls to $15.36–$28.96. That changes the inference backend and the resulting scores must be identified separately. Both export checks, human blind review, local compute and external comparator inference are outside the RunPod total. No endpoint or idle time after the tests is included.

The historical five-Pod elapsed estimate was $4.03 of the $5 measurement cap. Billing was partially posted at the time of the quote. The remaining estimated $0.97 cannot safely cover the high end of a new rehearsal plus teardown. No historical spending is included again in the estimate above.

## Resume safely

Use Python 3.13 and the pinned environment. See the [final summary](reports/candidate7/summary.json), [offline verifier log](reports/candidate7/final-verify.log) and [test results](reports/candidate7/tests.log). Run `python3 evals/candidate7/verify7.py` from the project root to check the stored evidence without a GPU. The [smoke launcher](runpod_candidate7_smoke.sh) supports verification and disposable rehearsal only. On a properly provisioned Linux GPU host, it verifies both corpora, probes the isolated compiler, tests the longest text, image and preference inputs, exercises the additions and checks the two Rust groups and a frozen-reference RL update. A Docker relay requires the existing paired controller and stdin. The old Round 6 training command still points to Round 6.

Once separately funded, run a disposable Candidate 7 CUDA rehearsal first. Record timings, costs, peak memory, both 8/8 outcomes, loss, gradient norms, KL and adapter cleanup. Stop on failure. Before persistent training, bind the separate training and evaluation driver to the candidate receipt and measured smoke evidence. Validate SFT, DPO and RL checkpoints separately. Keep 38/38 as the trained promotion target, run the full release suite, review unseen interfaces blind, and verify both exports before changing serving. No result here guarantees 38/38.
