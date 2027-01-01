# Sakae Mini V4 handoff

**January 1, 2027 · local recovery from disk and RunPod**

No completed Sakae V4 checkpoint was recovered or produced. The previous session ended in a two-task local replay. The replay, machine-readable results and evidence archive have been completed and verified. The new work includes disposable weight updates and evaluations. No deployment, Git commit, push or full training job took place.

## Decision

Treat **38/38 as a requirement for the trained checkpoint**, across 32 primary and six project tasks on one attempt per request. Treat performance before V4 adaptation as a diagnostic. The new [candidate entry point](tools/v4_candidate.py) implements that distinction. It requires a fresh, successful hardware rehearsal before proceeding to SFT and stops for review after SFT. Its dedicated training action needs separate funding. The historical [Round 6 notes](V4_CURRENT.md) and [launcher](runpod_v4_round6_pipeline.sh) preserve their original rule for reproducibility.

## What to open

- [Audit, interruption timeline, method review and source links](reports/continuation/AUDIT.md)
- [Original 38-task scorecard](reports/round6/RESULTS.md) and [submitted answers](reports/round6/submissions.html)
- [Current corpus manifest](data/sakae_mini_v4_round6.json) and [visual lessons and repairs](reports/round6/index.html)
- [Latest GPU receipt](reports/continuation/pod3.json) and [in-memory local loss check](reports/continuation/mini-update.json)
- [New candidate policy](tools/v4_candidate.py) and [68 passing tests](reports/continuation/combined-tests.log)

## What the scores mean

| Condition | Result | Limits |
| --- | ---: | --- |
| Unaided Qwen3.5-9B, before V4 | 12/38 | Pinned BF16 model on the H100. No Sakae examples or feedback. |
| [One supervised example per request](reports/examples6/scores.json) | 12/38 | Four gains and four losses on the same known tasks. |
| [One revision per checker alert](reports/assisted6/scores.json) | 18/38 | Six recoveries on 26 revisions. Includes checks developed after examining failures. The original alerts alone give 15/38. |
| [UI guidance on Round 6](reports/visual-probe/6/scores.json) and [Round 5](reports/visual-probe/5/scores.json) | 0/16 each | Known visual tasks, one answer each. Separate HTML and Svelte guidance did not produce a passing submission. |
| Full V4 checkpoint | Unmeasured | No eligible checkpoint exists. No empirical ceiling has been established. |

## Hardware evidence

The January 1 H100 rehearsal **passed the optimizer checks and failed the behavior requirement**. It used temporary updates on actual project files. The repeated samples come from one training-bank Axum upload task and one defect in that same application. They are separate from the 38 evaluation requests.

| Exercise | First attempt | Recovered on one retry | After feedback | Required |
| --- | ---: | ---: | ---: | ---: |
| Build the router | 2/8 | 6/6 | 8/8 | 8/8 |
| Fix the semaphore lifetime and add a regression test | 3/8 | 4/5 | **7/8** | 8/8 |

All six original build failures stopped normally and lacked a Rust block that the extractor could use. Four first-attempt fixes returned the wrong async type (E0271). The fifth released a slot too early. One of the four E0271 revisions still released the slot before the write finished. The GPU records retain output hashes and compiler diagnostics. They do not retain the complete source for those samples.

The [verified summary](reports/continuation/summary.json) and [hardware evidence](reports/continuation/pod3.json) show finite text, image and preference updates, temporary adapter reloads, and two RL updates using a build group with both successes and failures. The reference stayed fixed. Final KL EMA was 0.001256 against a 0.012 limit. The temporary adapter was removed. This is direct evidence that an update ran on this task. It cannot establish that RL improves unseen engineering performance.

Both setup attempts were terminated after an [upload timeout](reports/continuation/pod1.json) and a [missing Pillow import](reports/continuation/pod2.json). Compression and a hash-pinned bootstrap dependency fixed those issues. Automatic approval review rejected a proposed 65-minute retry because the budget calculation excluded earlier pods. That run never launched. The replacement counted all four prior January 1 Round 6 pods and limited the new run to 25 minutes. It took 1,022 seconds. RunPod showed zero pods and zero hourly spend afterward. The new attempts cost an estimated **$1.38** at the recorded rates. Including the two earlier January 1 Round 6 runs gives **$4.03** of the $5 cap. Billing records were incomplete at the time of the check. These figures are compute estimates, not a settled invoice.

## Next decision

**Hold paid training.** The immediate blocker is one failed concurrency repair, independent of the pre-adaptation score. Preserve the behavior check. An [independent Tokio control](reports/continuation/permit-control.json) failed with a discarded permit and passed with a named permit. The new [advisory warning](runtime/v4_candidate/permit.py) identified the discarded guard. Test this warning as live feedback and verify that a retry preserves a working production fix while repairing a test. Keep early-release and saturation tests in the compiler. Repeat the full CUDA rehearsal only under a new sufficient budget. The roughly $0.97 nominal balance leaves insufficient margin for a repeat of the current run with setup and teardown reserve.

The [paired local Rust check](reports/rust-prefix/scores.json) used the project's full public implementation guidance and unchanged Docker grader. The only experimental change was to start the assistant reply with the opening Rust fence. Both versions passed 7/8 builds. Bug fixes improved from 6/8 to 8/8 in the first local batch. The [two follow-up seeds](reports/rust-replication/summary.json) reversed the direction, with 16/16 using existing guidance and 15/16 with prefill. Across all three seeds the results were 22/24 and 23/24. Each condition produced 18 distinct replies. Keep the existing default. This was a known training-bank problem on MLX without the disposable H100 updates. There is no demonstrated general advantage to this change.

1. Keep the current checkpoint and exact data under `data/sakae_mini_v4_round6/` as the controlled starting point. Training and inference results must reference [the same model revision](https://huggingface.co/Qwen/Qwen3.5-9B/tree/c202236235762e1c871ad0ccb60c8ee5ba337b9a).
2. Before another quality claim, freeze genuinely unseen tasks, positive and negative controls, and exclusions against all training rows, past evaluation prompts and authored repairs. The recovered 38 are now known regressions. Keep all 38 required. Never count assisted results as unaided.
3. Prioritize independently authored examples covering complete offline HTML, modal focus and reopening, reversible motion and warning-free Svelte. Only nine visible supervised targets have HTML fences and no chosen DPO targets do. Compare a new version against the unchanged corpus with equal budgets. Keep evaluation repairs out of training. The four prospective visual pairs are separate and require review before admission.
4. Evaluate SFT before DPO and again before RL. Compare stage-level functional results under fixed settings, inspection of failures, and the other [release criteria](V4_PLAN.md). Do not promote a checkpoint on loss alone. The new trained-checkpoint path has been tested at the policy level. Its full end-to-end execution awaits training.

## Restore and verify

The [complete recovery ZIP](exports/sakae-mini-v4-handoff.zip) and [SHA-256 file](exports/sakae-mini-v4-handoff.zip.sha256) are on this disk. They contain the base recovery snapshot, continuation code, reports, grader evidence and captured smoke metrics. Model weights, Python environments, browser installations, Docker images, credentials, private SSH configuration and rented storage are excluded. The archive protects against a missing chat or files in this checkout. It shares this drive's failure risk.

From the current project directory, the following commands verify the local records without a paid run. For a new host, extract to an empty directory, install the dependencies pinned in [the macOS lock](toolchains/v4/macos-py313.lock) with Python 3.13.18 and use that environment instead. These checks use the archived frames and grades. Running live compilers again requires the pinned isolated worker and browsers.

```sh
export PATH="$PWD/exports/.v4round6/.venv/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1
python3 tools/v4_recovery_check.py
(cd exports && shasum -a 256 -c sakae-mini-v4-handoff.zip.sha256)
```
