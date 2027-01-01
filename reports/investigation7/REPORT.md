# Sakae Mini V4 · Qwen3.5-9B on disk

**January 1, 2027 · Candidate 7 · Local pilot only**

[Try Print after dark](pilot/Print.html) · [Try Pasta night](pilot/Pasta.html) · [Compare all four conditions](pilot/index.html) · [Check the follow-up](pilot/followup.html)

Keep the 9B model for the next engineering pass. The adapter with project guidance scored 2/8 and then 3/8 on fresh tasks, versus 0/8 on each set with guidance alone. A supplemental contrast test caught one false positive. Motion and 3D still failed every task. I would hold new GPU spending until these gaps and the Candidate 7 launcher are addressed.

## What you can try

The same 9B checkpoint generated the first two working pages. I removed the Markdown fence around the poster. I compiled the other answer with the repository's Svelte toolchain. I left the component and poster code unchanged. Both run offline. On the poster, use Enter to open the dialog, Escape to dismiss it and Space to reopen it. On the calculator, move from 2 to 1, then 8, then back down.

I verified both standalone files with Chromium, Firefox and WebKit at 360 and 1,280 pixels. [Poster checks](pilot/print.json) · [Calculator checks](pilot/demo.json) · [Svelte source](pilot/Pasta.svelte)

The automated wins have visible limits. The poster's eye looks like a target and the opener sits near the viewport edge. The calculator prints “1 guests.” Its range and grams are correct. Neither page has a human design signoff.

![The actual desktop poster renders](pilot/preview.png)

## What changed when I trained it

I used an isolated rank-64 LoRA adapter on the final decoder block of the pinned [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) checkpoint. This is a small, deliberately concentrated learning test on the Mac. It updates 5,111,808 parameters across 14 tensors. The planned all-layer training has much wider coverage. I kept the base weights, served model, recovery bundle and official exam unchanged.

On an Apple M3 Ultra, 16 optimizer steps on the 12 new visual examples took 43.29 seconds including encoding, loss checks and saving after model setup. I used four passes, a batch of three, learning rate 0.0002, rank 64 and scale 2. These choices isolate a cheap experiment. Production plans use 1.5 passes and a peak rate of 0.000025. I cached frozen activations, verified the first forward pass against the full model and checked the reloaded adapter tensors exactly. Token-weighted loss on the training examples fell from 1.1968 to 0.8787, down 26.6%. The first paired test found zero additional successes.

| Input to the same model | Passed | Output limit hit | Browser runs | Captures |
|---|---:|---:|---:|---:|
| Brief alone | 0/8 | 1 | 57 | 54 |
| Brief + trained adapter | 0/8 | 6 | 18 | 27 |
| Brief + project guidance | 0/8 | 1 | 51 | 91 |
| Brief + project guidance + adapter | 2/8 | 2 | 42 | 115 |

The first two conditions were fixed before training. After inspecting those failures, I tested the last two as a separate exploratory pair. Guidance includes both a short instruction and one verified training example per category. The same four examples were used throughout, with no reference solutions to the new briefs. The comparison cannot separate the prompt instruction's effect from the example's effect. The two wins occurred only when both the adapter and guidance were present.

All tests use one greedy answer per condition, no retries, thinking off and 3,072 generated tokens maximum. I used exactly matched input token hashes within each pair. The [official model card](https://huggingface.co/Qwen/Qwen3.5-9B#best-practices) gives different sampling recipes for coding with thinking and general non-thinking use. Greedy decoding was a reproducibility choice. The earlier H100 screen used thinking, sampling, a repetition penalty of 1.04 and a much larger cap. These local results cannot be projected onto that exam or used to estimate a model ceiling.

[Initial plan](pilot/plan.json) · [Fit receipt](pilot/fit.json) · [First pair](pilot/result.json) · [Guided plan](pilot/reference_plan.json) · [Guided pair](pilot/reference_result.json) · [Pilot weights](pilot/pilot.safetensors)

## Follow-up on new requests

The extra test held the trained weights, four examples, system instruction, cap, decoding and browser harness fixed. Eight fresh briefs cover the same four families. None of their exact titles or requests appeared in the SFT or preference files. I authored these near-transfer tasks after seeing the exploratory results, so this is a follow-up on similar tasks. It has no claim to an independent blind benchmark.

| New tasks only | Passed | Output limit hit | Browser runs | Captures |
|---|---:|---:|---:|---:|
| Base with project guidance | 0/8 | 0 | 60 | 151 |
| Same guidance plus frozen pilot adapter | 3/8 | 2 | 42 | 91 |

The adapter gained three behavior passes on the fresh set. [Supper series](pilot/Supper.html) supports keyboard menu opening and closing. [Carry on](pilot/Carry.html) correctly updates the weight and prevents double packing, but it used SVG where the brief requested a CSS illustration. [Red fox](pilot/Fox.html) passed the initial interaction tests. Its artwork is hard to recognize. Its open dialog has nearly invisible text.

Across both guided sets the base scored **0/16** and the pilot scored **5/16** by the original checks, with 3/4 layout, 2/4 Svelte, 0/4 motion and 0/4 Three.js. Four of the pilot's 16 guided answers hit the limit versus one of 16 guided base answers. The categories are small and related, so the pooled counts describe these outputs only. The two panels are distinct from the original 16 visual tasks in the 38-task gate.

The original harness checks contrast before a button opens its dialog. I ran an additional axe check after activating all five passes at both widths in Chromium. The fox dialog's heading and body measured **1.07 to 1** on white at both widths. Four of the five passed that additional check. The two original panel scores remain unchanged. Keep state-specific contrast, recognition of requested subjects and instruction compliance separate when reviewing the pages.

[New briefs](pilot/transfer.json) · [Fixed protocol](pilot/transfer_plan.json) · [Scores](pilot/transfer_result.json) · [Activated-state contrast](pilot/open_state.json) · [Follow-up gallery](pilot/followup.html)

I [reconstructed](pilot/verified_tokens.json) all 24 paired inputs and all 48 answers from the pinned tokenizer and 91,642 saved output tokens. The two galleries show original Chromium captures, including failed outputs. All 127 distinct embedded images decoded in Chromium, Firefox and WebKit. Across the six conditions the original grader recorded 270 browser runs and 529 saved frames for 48 model answers. [First gallery checks](pilot/gallery_checks.json) · [Follow-up gallery checks](pilot/followup_checks.json)

## Why the first tasks failed

- **The adapter alone increased repetition.** Six answers exhausted 3,072 tokens. Examples include repeated SVG rectangles, repeated assignments and growing variable names. Giving the same adapter a project example cut this to two. Extending a token limit can add cost while preserving the loop.
- **Names and semantics both matter.** The [browser harness](../../evals/round6/web.cjs) looks for exact accessible names. On the original florist answer, matching the capitalization “Pickup Details” let it open. The model's unchanged code still failed focus and dismissal checks on all nine runs. The [diagnostic replay](pilot/casing/florist.json) never replaced an official score. The guided adapter's florist answer used a missing dialog ID.
- **Rendered text can fool a string check.** The current grader looks for the whole target in a direct text node. Split spans can display the right words and still fail. The unassisted calculator also set the minimum to two. Add boundary, singular wording and live announcement tests before treating a match as full correctness.
- **The environment is part of the task.** The supplied harness provides a bare import for Three.js and a global GSAP runtime. The examples-only 3D answers attempted a bare GSAP import. The guided adapter got past that specific failure but failed a perspective draw on the record player and state transitions on the drawer. The ferry overflowed at phone width. The comet and crop tool hit the output cap. Preserve the current exam. Version any future change to the environment or grader.

## What Rust 8/8 established

I compared the same known Axum semaphore exercise, model, seed, API and compiler tests. I removed just the build and repair outlines while retaining the general syntax guidance. The eight draws per condition sample a single exercise. The guided repairs contained seven distinct texts.

| First attempts on the Mac | Build | Repair |
|---|---:|---:|
| With task-specific outline | 8/8 | 8/8 |
| Without that outline | 0/8 | 0/8 |

The [paired control](outline.json) demonstrates the value of this particular skill. It does not establish general Rust proficiency. The [previous H100 smoke](../continuation/pod3.json) used an earlier disposable adapter and reached 8/8 builds and 7/8 repairs after feedback. Its repair gate failed. Retain the outlines as explicit runtime help and test new API families with and without that help before reporting an independent Rust score.

## What remains on disk

- The [recovery bundle](../../exports/sakae-mini-v4-candidate7.zip) matches all 5,089 files on disk byte for byte. [Candidate verification](recheck.log) passed, including the prior control tests. The [baseline](../round6/fresh.json) is 12/38 including 0/16 on layout, motion, Svelte and 3D. Keep 38/38 as the **trained checkpoint** promotion gate.
- [Candidate 7](../../data/sakae_mini_v4_candidate7/V4_APEX_CORPUS_RECEIPT.json) has 5,264 supervised rows, 547 validation rows, 1,905 preferences and 192 RL prompts. The [recovered launcher](../../runpod_candidate7_smoke.sh) accepts verification and disposable smoke only. [The older training driver](../../tools/v4_candidate.py) expects Round 6, 5,252 train rows and 493 updates. Candidate 7 expects 494. [The new retry hook](../../evals/candidate7/host7.py) currently wraps the rehearsal. Verify production parity explicitly before spending.
- No full Candidate 7 SFT, DPO, RL, trained 38-task run or production export was completed. The [315-case matched manifest](../v4_matched_manifest.json) is still unmeasured. Its [checker](../../evals/v4_matched.py) needs actual generations. [Release criteria](../../V4_PLAN.md) also include red-team, real long-context, track minimums, both export variants and blind visual review. The table above is a separate diagnostic.

## What the actual workload costs

**$0 in new RunPod charges for this investigation.** Five prior matched Pods total $4.02387298 against the $5 measurement authorization. $0.97612702 remains. No additional job was launched. This total covers the matched project charges only. [Sanitized billing](billing.json) · [Secure Cloud rate snapshot](rates.json) · [Recomputed evidence](audit.json)

The earlier $28.88–$49.24 estimate is an unvalidated planning scenario. Its [calculation](../../evals/candidate7/estimate7.py) assigns $13.52–$20.28 to cloud evaluation and $15.36–$28.96 to the other steps. It cannot establish a minimum price, a maximum price or how many attempts would reach 38/38.

| Cost check | Time | USD | Evidence |
|---|---:|---:|---|
| Historical V3 supervised run at the Jan 1 A100 SXM price | 1.40 h | 3.06 | 5,029 measured seconds repriced at $2.19/h |
| Candidate 7 SFT scaled by total scheduled tokens | 2.56 h | 5.60 | Extrapolation from 13,228,820 / 7,229,651 |
| Candidate 7 SFT scaled by optimizer updates | 3.19 h | 7.00 | Extrapolation from 494 / 216 |
| Previous H100 NVL screen, 38 prompts | 21 min 44 s | 1.16 | 1,303.89 measured seconds repriced at $3.19/h |
| Previous H100 NVL smoke that completed but missed the Rust gate | 17 min 2 s | 0.90 | Matched posted charge, including disk |

The two supervised estimates are independent arithmetic checks on the same old run. Actual time can fall outside both. Compute-only figures exclude startup, transfers, disk, restarts and failed jobs. [RunPod billing](https://docs.runpod.io/accounts-billing/billing) charges for running resources and storage. An 88 GB running container at $0.10 per GB per month adds about $0.012/hour using 730 hours. Refresh availability and prices at launch.

### Why parameter count alone gives the wrong answer

The four checkpoint headers contain 9,653,104,368 stored values across all components. The historical rank-64 adapter has 173,113,344 values. [LoRA](https://huggingface.co/docs/peft/main/en/conceptual_guides/lora) freezes base weights while learning small updates. Full training still computes the model's forward pass. [The SFT loop](../../sft.py) accumulates individual rows sequentially. A group of 16 is one optimizer update, with 16 separate row computations.

[The exact workload audit](workload.json) used the pinned processor, training masks and actual row schedule. Its 7,896 exposures contain 4,461,799 supervised tokens. The 160 unique rows at least 20,000 tokens long appear 245 times, consuming 5,290,505 tokens, 40.0% of all tokens, and 54,805 supervised tokens, 1.23% of labels. Their nominal normalized loss weights sum to 1.75% of the scheduled total. Neither token share nor nominal weight measures gradient contribution or the value of a context skill.

The 12 new visual examples receive only 18 exposures and 11,472 supervised tokens, **0.257%** of scheduled labels. There are 17 unique supervised targets with an HTML code fence. That count excludes other kinds of visual work. Eight preferences have the visual_interaction category. Other categories include Svelte and WebGPU. Six RL tracks have 32 prompts each, including eight Svelte GSAP cleanup tasks and no standalone HTML or 3D generation track. The pilot deliberately concentrates on the 12 rows. A full mixed schedule may dilute that gain.

### What needs a measurement

1. [DPO](../../dpo_train_v4.py) traverses 3,120,612 paired tokens counting both prompt copies. It scores a frozen reference, scores the policy and recomputes policy scores for backward. Timing cannot be read off a single SFT pass. Its 119 complete groups of 16 leave one Axum pair alone for update 120. Normalization gives that pair the entire final update. Test the effect or rebalance the final two groups before relying on that checkpoint.
2. The earlier [RL log](../../exports/sakae_small_v1/v3_google_dapo_r64_adapter/v3_rlvr_stage2.log) reached 33 updates in 5,639 seconds with 59 zero-variance skips, 23 Svelte updates and just one Rust update. [The current loop](../../rlvr_grpo_v3.py) can take two updates per accepted group, resample failed Rust groups and rescore KL after each step. Sixty-four steps might take 32 eligible groups plus skipped attempts. Neither doubling nor halving the historical time is justified.
3. The 38-task [H100 generator](../../evals/round6/gpu6.py) used a static batch, producing 224,746 tokens with the longest answer at 13,943. The 315 matched tasks allow 8,192 each. A case-count multiplier misses answer lengths, padding, grading and export differences. [Local history](../../exports/v4_comparison_generations_20261231.jsonl.gz) shows 300 prompts per export taking 1,227 and 1,290 summed batch seconds at a 1,024 cap. It supports local development screening only. Benchmark a representative long-output slice and consider [continuous batching](https://huggingface.co/docs/transformers/en/continuous_batching) if matched outputs remain valid.
4. Prior A100 and H100 smokes peaked at 32.49 GiB allocated and 34.64 GiB reserved by PyTorch. The old 38-task run reported a peak of 37.50 GiB. The current 75 GiB requirement is a conservative operational gate. A 48 GB card still needs a full memory test. [PyTorch allocator figures](https://docs.pytorch.org/docs/main/notes/cuda.html) cannot guarantee total device headroom. The 48 GB options were unavailable in the price snapshot.

The historical 200-task reports share the same benchmark hash, IDs and temperature 0.35. [Supervised](../bench200_v3_google_sft_q8.json) scored 111, [RL step 16](../bench200_v3_google_dapo16_q8.json) scored 119 with 22 gains and 14 losses, and [step 32](../bench200_v3_google_dapo32_q8.json) scored 109 with 20 gains and 22 losses against supervised. The auditor regressed from 34 to 27 to 26. These are historical single draws under an older grader, a reason to measure each stage instead of assuming later checkpoints improve every skill.

## Recommended next decision

Keep Qwen as the working model. Hold further spending while completing the local driver and testing the gaps. Preserve these briefs as diagnostics outside the training data. Add separate examples for stable animation reversal, valid WebGL perspective, keyboard and dialog wiring, quantity limits and consistent language. Validate both good examples and one-defect variants. Compare the unchanged mix against replacing only the 85 repeat long-context exposures with distinct verified hard cases. Preserve all unique long rows and check unseen 20K behavior before accepting any change.

After the production path is wired, use a separate hard cap of **$12 for a first paid stage only** if approved. That is a proposed stopping point covering a fresh disposable rehearsal, supervised training and one screen if time permits. Stop before the cap with teardown margin. Save and hash the adapter off the Pod. Reassess new compiler and visual families, known regressions, long-context accuracy, validation and real throughput. Estimate DPO, RL and evaluation from measured stage timings before asking for a further budget. The current evidence offers no reliable all-in figure or guarantee of a passing checkpoint.

## Verify from the repository

Use the existing pinned environment in exports/.v4round6/.venv. These checks read saved evidence. The two galleries and five demos run standalone. Replay and training scripts additionally require the repository, full model cache and pinned toolchains.

```sh
export PATH="$PWD/exports/.v4round6/.venv/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1 PYTHONNOUSERSITE=1
python3 reports/investigation7/audit.py
python3 reports/investigation7/outline_ablation.py
python3 reports/investigation7/pilot/grade.py
python3 reports/investigation7/pilot/reference_grade.py
python3 reports/investigation7/pilot/transfer.py check
python3 reports/investigation7/pilot/verify_tokens.py
```

The separate investigation ZIP contains this report, the five pages, galleries, local pilot weights, scripts and raw evidence. It excludes the model cache and the earlier Candidate 7 bundle. Extract it into the repository root to resolve the older relative links. From the root, use `shasum -a 256 -c reports/investigation7/SHA256SUMS` to check the extracted evidence.

The pilot weights require the final-block adapter setup in [fit.py](pilot/fit.py) and the verified loader in [sample.py](pilot/sample.py). Do not install them as a production adapter. The first follow-up launcher stopped at a missing model-revision field before either model produced an answer. [The original attempt](pilot/transfer_preflight/transfer_plan.json) and [corrected plan](pilot/transfer_plan.json) preserve the same task, reference and checkpoint hashes.
