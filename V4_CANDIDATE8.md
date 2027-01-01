# Qwen V4 · Candidate 8
1 January 2027 · Local evidence and recovery guide

**Decision — hold paid training.** The local release checks pass. Qwen3.5-9B still struggles with visually correct, complete pages. The eight-update pilot did not establish a gain over the base. There is no trained production checkpoint, verified CUDA receipt or new 38-task score. No new RunPod work ran for this candidate. The prior [five-pod billing record](reports/investigation7/billing.json) totals $4.023873 against the $5 smoke and measurement limit. The remaining $0.976127 is not a full-training allocation.

Open [the interactive report](reports/candidate8/index.html) locally. It includes the saved phone frames, live validated scenes, exact answers, per-case issues and training references. No model or internet connection is needed to view it. Full page answers are shown as saved screenshots and inert text. The model-generated scene specifications run through a bounded JSON player inside a sandbox. [Summary JSON](reports/candidate8/scores.json) · [pilot receipt](reports/candidate8/pilot/fit.json) · [release files](evals/candidate8/release.json).

## What was measured

| Automated result | Qwen base | Pilot 7 | Pilot 8 |
|---|---:|---:|---:|
| A. Full page with project example | 0/8 | 0/8 | 0/8 |
| B. Shared player, interaction and direction | 4/8 | 5/8 | 6/8 |
| B. Same outputs, also checking geometry | 3/8 | 1/8 | 1/8 |
| B. Same set after at most one revision | 4/8 | 1/8 | 2/8 |
| C. Fresh player set, geometry checks fixed in advance | 4/8 | 2/8 | 4/8 |

Each set contains four SVG motion and four Three.js briefs. There are 24 distinct briefs and 91 outputs including 19 revisions. Greedy decoding with thinking disabled used the same settings for all three conditions in each set. No results from these sets were added to the training corpus. They are now known tasks.

* **A** used a complete reference from the training additions for each track and a 3,072-token cap. Pilot 8 finished all eight responses. Several answers failed on GSAP activation, state timing, layout or accessibility. See [full grades](reports/candidate8/pilot/scores.json).
* **B** asked Qwen for the shapes, sizes, colors, positions and transforms. The shared player handled rendering, responsiveness, timing and accessible toggles. The cap was 1,320 tokens. After looking at the first results, I added a sampled 21-position path check, duplicate geometry, pivot and part-count checks. These checks changed the initial interpretation. One feedback turn was allowed for every failed scene, retaining successful first answers. See [initial grading](reports/candidate8/agent/scores.json) and [all pilot retries](reports/candidate8/repair/current.results.json).
* **C** kept the stricter checks and added concise sizing guidance before any model saw these new tasks. Pilot 8 passed two motion and two Three.js tests. Base passed one and three. Pilot 7 passed zero and two. The briefs changed between B and C, so the difference cannot be attributed to the instructions alone. See [locked plan](reports/candidate8/confirm/plan.json), [base](reports/candidate8/confirm/base.results.json), [Pilot 7](reports/candidate8/confirm/prior.results.json) and [Pilot 8](reports/candidate8/confirm/current.results.json).
* **Visual review** found material omissions in all four automated Pilot 8 passes on C. The submarine has detached parts, the compass lacks a dial, the wind turbine has parallel blades, and the drawer misses the cabinet. The gallery records qualitative [review notes](evals/candidate8/review8.json) for every automated pass. Further [warnings](reports/candidate8/assembly.json) for separated bounding boxes or retraced strokes caught three of the four. These later checks leave the original scores unchanged. Bounding boxes and sampled projections do not establish subject identity, occlusion, exact contact or artistic quality.

All variants used the locally pinned Qwen3.5-9B revision c202236235762e1c871ad0ccb60c8ee5ba337b9a. Pilot 7 used the previous visual experiment's 12-example adapter. Pilot 8 started from base and trained only seven projections of block 31 with rank 64, scale 2, 5,111,808 parameters, 16 new supervised examples, two epochs and eight updates on Apple M3 Ultra. Training negative log likelihood fell from 1.17174 to 1.06418. This is a fit measure. Neither pilot trained the whole corpus or ran DPO or RL. These small panels do not estimate the model's ceiling. The *_preflight folders preserve superseded configurations from before decoding. They contribute no trials.

## Data and graders

Candidate 8 retains Candidate 7 unchanged and appends 16 supervised positives (eight motion and eight Three.js) and 15 preference pairs (seven and eight). The 31 designs share three control patterns. They cover reversible motion, interrupted transitions, reduced motion, live status, perspective, on-demand drawing and interaction at phone and desktop sizes. The main remaining gap is how to compose the right object and keep its parts together.

The versioned [browser grader](evals/candidate8/browser.py) checks rendered intermediate, reversed and settled frames, accessibility before and after interaction, and idle WebGL activity. It checks visible text split across elements, dialog focus and dismissal, and explicit numeric boundaries. GSAP is preloaded on window. Three.js uses the local bare three import. A broken GSAP import is an intentional negative for that contract. The older 38-task grader stays frozen for comparison because its tasks have different contracts, including scroll triggers.

[31 positive and 31 negative controls](reports/candidate8/controls.json) produced 245 browser runs and 1,286 frames. All positives passed and every defect was rejected for its expected reason. Positive SVG cases used Chromium, Firefox and WebKit. WebGL and quick negatives used Chromium. Reduced motion was checked at 360 px. The five saved regression cases also replayed correctly. The control data tests the grader, not model success.

| Release check | Result |
|---|---|
| [Corpus](data/sakae_mini_v4_candidate8/V4_APEX_CORPUS_RECEIPT.json) | 5,280 SFT, 1,920 DPO, 547 validation and 192 RL prompts |
| Validation selection | 424 rows after excluding related examples from selection |
| Similarity | 382 frozen prompts checked, no near match under the project rule |
| [Token scan](reports/candidate8/tokens.json) | Maximum SFT length 22,356, 160 above 20k, zero filtered |
| [Schedules](reports/candidate8/runs.json) | 7,920 exposures, 495 SFT steps, 120 DPO steps, up to 64 RL updates with eight samples per group |
| Preference batching | 33 conflicts separated, zero remaining |
| [Local checks](reports/candidate8/tests.log) | 64 selected tests passed, release verification and all three production command dry runs passed |

The small CPU optimizer test uses a reduced model and folded vocabulary. The independent MLX pilot uses the real local model. Neither exercises the Linux CUDA, compiler bridge, GPU memory, wall time or paid training path. Previous Rust results were reverified from disk on a known exercise. They are not new CUDA results.

## Recovery and next experiment

The recovery package is exports/sakae-mini-v4-candidate8.zip with a sibling .sha256 file. It includes the previous release, both diagnostic adapters, new evidence, verifier and data. Keep a copy of both files outside the working directory. The 9B base weights, installed environments and toolchain caches remain separate. Release hashes detect drift. Compare the archive with a separately retained checksum for recovery.

From the repository root with the project Python 3.13 environment active and Pillow available, run the offline checks below. The local environment is exports/.v4round6/.venv. The last four commands additionally require the local model, the pinned libraries and the Node toolchain.

```sh
bash runpod_v4_candidate8.sh --verify-only
python3 evals/candidate8/display8.py
python3 -m pytest -q tests/test_candidate8.py tests/test_candidate7.py tests/test_round6_policy.py tests/test_v4_training.py tests/test_v4_host_safety.py tests/test_v4_rust_repair.py
python3 evals/candidate8/grade8.py
python3 evals/candidate8/skill_grade.py
python3 evals/candidate8/repair8.py verify
python3 evals/candidate8/confirm8.py verify
```

1. Before buying GPU time, build an independent set of connected assemblies and containment exercises. Use component-level placement, rotation about a fixed hinge, multi-part occlusion and explicit end contacts. Freeze per-brief visual requirements before generation. Compare matched base and adapter answers on unseen tasks, including full HTML. Keep the 24 briefs here out of training. A larger blind comparison is needed to support a claim of improvement.
2. If a new budget is approved, start on an isolated Linux host with the pinned software and a compatible GPU. The launcher operates on an existing host. Use the explicit --smoke-only mode in a fresh workspace. It requires a verified CUDA update, a frozen reference, both Rust exercises at 8/8 within one retry, 137 additional supervised cases and 39 distinct preference additions plus one replay. Preserve the receipt and measure throughput and memory before quoting full cost.
3. With separate training approval, use --train-sft first, then reload and evaluate the selected adapter. Later --train-dpo and --train-rl require verified parents. Each invocation requires a fresh workspace with the parent directories restored at their expected paths and reruns smoke. The --train mode runs the three stages consecutively with validation checks. Prefer the stage-by-stage route while visual quality remains uncertain.
4. For a trained adapter, evals/candidate8/policy8.py generate FOLDER uses the locked 38 inputs on H100. Use grade FOLDER on the equipped evaluation host. Preserve the historical 12/38 baseline as a diagnostic. Require 38/38 after training plus fresh visual and existing flagship checks before any promotion. This workflow never authorizes serving automatically.
