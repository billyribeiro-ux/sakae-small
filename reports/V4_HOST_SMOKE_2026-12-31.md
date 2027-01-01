# Sakae Mini V4 GPU smoke test

December 31, 2026 local time. The UTC timestamps below fall on January 1.

## Decision

**The disposable optimization test passed. Full training remains on hold.** The Rust grader accepted zero of eight answers on both attempts. The training host also needs working native compiler isolation. One Secure Cloud A100 SXM with 80 GB ran the checks. Both completed rehearsals removed their temporary adapters. The intermediate attempt stopped at a file layout check before loading weights. No full training, export, model selection or deployment took place.

The test runner checked the 22,356-token text example, the 15,255-token image example and the longest preference pair at 4,622 tokens. It verified adapter reloads, finite gradients, changes to the trainable copy and preservation of the 496-tensor reference through two RL steps. The local controls verified that constant rewards stop the disposable optimizer. Read the [measurements](host_smoke_2026-12-31.json) and [selected logs](V4_HOST_SMOKE_REPLAY_2026-12-31.log).

## What the GPU showed

| Disposable step | Loss or objective | Gradient norm | KL moving average |
| --- | ---: | ---: | ---: |
| Supervised text | 0.046687 | 2.352139 | — |
| Supervised vision | 0.949050 | 2.189206 | — |
| DPO with anchor | 0.696499 | 14.728903 | — |
| RL step 1 | 0.203287 | 0.487044 | 0.0006360 |
| RL step 2 | 0.200005 | 0.438111 | 0.0006613 |

Peak PyTorch allocation was 32.49 GiB, with 34.64 GiB reserved. The KL moving average limit was 0.012. These are measurements of a disposable run. Losses from different objectives are not comparable.

The first eight answers used the Axum upload and semaphore prompt from the training bank. Seven reached the 2,048-token cap. Five lacked a usable Rust block. The other three failed Cargo. Reward variation alone can arise from different kinds of wrong answers. It is insufficient to show that an agent can ship a fix.

The [rollout code](../rlvr_grpo_v3.py) and [rehearsal](../pipeline/v4_host_smoke.py) now share one prompt builder. For Rust at 2,048 tokens or less, it reserves the budget for the answer. Longer Rust budgets and other tracks follow their existing task flags. No prompt text, benchmark, grading threshold or reward was changed. The retry used the same prompt, base revision, group size, sampling settings and seeds. The Rust dependency pins also changed between runs. This is a small diagnostic sample with more than one change.

| Same Axum task | At 2,048 tokens | Rust blocks graded by Cargo | Passed the Rust grader |
| --- | ---: | ---: | ---: |
| Budget including reasoning | 7/8 | 3/8 | 0/8 |
| Answer-only budget | 4/8 | 4/8 | 0/8 |

The revised group ended 4 of eight sequences with the tokenizer’s end token. 4 lacked a Rust block. The change in completion rate is descriptive and needs replication on multiple tasks and seeds.

**Zero answers passed in both groups.** More answers finished on the second attempt. There was no measured increase in successful fixes. The relay kept outcome categories and scores only. It cannot distinguish individual compiler errors from failing assertions after the fact. Preserve bounded compiler diagnostic categories in a future evaluation. The optimizer can use an all-failure group when rewards differ. Review pass counts separately before committing to a training budget.

A Cargo pass requires compilation, executed tests and static requirements. The grader relies on the answer's own tests. Before claiming successful bug repair, replay independent tests for permit exhaustion during a blocked write, release after failure and successful retry. This single rollout cannot measure the other five tracks or establish superiority over GPT Astra 6.3. The [315-case comparison](v4_matched_manifest.json), unseen design briefs, independent defect tests and blind visual review remain post-training gates.

## Verifiable inputs

- The [992-file bundle](../exports/sakae-mini-v4-smoke.tar.gz) reproduced byte for byte. SHA-256 is `ef8d290c69609cec31c2f8e88f1ddb20602c6e5a8a48c6fea6c080f2320fe7a3`. The hash matched on the pod over SSH. [Release lock](../toolchains/v4/release.json) coverage is 490 paths. The separate [training receipt](../data/sakae_mini_v4_ready/V4_APEX_CORPUS_RECEIPT.json) is unchanged.
- The public Qwen3.5-9B revision is `c202236235762e1c871ad0ccb60c8ee5ba337b9a`. SHA-256 checks covered all four shards totaling 19,306,310,880 bytes. The [cache lock](v4_gpu_cache.json) includes nine configuration and processor files and 407 files in four specific kernel snapshots. All 420 files passed on the A100. A separate download into an empty cache reproduced the four kernel snapshots and removed the temporary copy.
- The [cache verifier](../pipeline/v4_gpu_cache.py) accepts repository files and the Hub client's shared blob directory. It rejects paths outside those locations, changes in content and unexpected kernel refs. The launcher sets Hub access to offline after verification. The offline loader warns that it skips publisher lookup. A separate online query returned `trustedKernelPublisher=true` for kernels-community.
- PEFT warned that its unversioned repository lookup was unavailable offline. Both base vocabulary matrices have shape 248,320 × 4,096, consistent with the pinned configuration. The largest tokenizer ID is 248,069. Both adapter headers contain exactly 496 LoRA tensors, with no embedding or vocabulary projection weights.
- The exact GPU tokenizer differs in file hash from the earlier local copy. Both the original and active corpora went through the GPU revision's processor again. All reported active counts and lengths matched the earlier audit. [Processor results](v4_ready_tokens.json) cover 5,143 training rows, 547 validation rows, 328 image positions, 1,881 preferences, 192 RL prompts and the held-out inputs.
- [December 31 registry metadata](v4_registry_versions.json) covers 47 npm packages, 20 Python packages, 29 Rust crates, stable Rust and Node LTS. Late releases raised the verifier pins to jiff 1.2.0 and thiserror 2.0.29. Dated example text still contains earlier jiff requirements. The GPU installation used the [hash-locked Python environment](../toolchains/v4/linux-cu.lock) and passed pip check. Transformers 5.27.1 requires tokenizers below 0.24, so the compatible pin is 0.23.3. Bootstrap used uv 0.13.8. The registry target for uv is 0.14.0. These results do not establish that every transitive package, installer or OS package was the latest available.

## Checks repeated

| Check | Evidence |
| --- | --- |
| Main tests and V4 graders | 147 and 21 passed. The unpacked bundle passed its 151 overlapping tests after installing the frozen web dependencies. |
| Negative controls | All 14 gold agentic cases accepted and all 14 negative cases rejected. Four isolated Rust and WASM compiler controls produced the expected outcomes. |
| Rust and WASM | [Source audit](v4_exhaustive_e2e_audit.json) covers 307 SFT Rust modules, 64 WASM modules and 144 preferred Rust modules with 170 tests. The [inherited audit](v4_inherited_rust.json) retained one quarantine. |
| Numerical grading | 72 native and 72 WASM cases plus 24 binding variants. All eight secondary APIs were covered. Replayed on macOS and Linux Docker. |
| Production application | Type checking, Svelte diagnostics, lint and production build passed. All eight Chromium combinations passed with the four stored screenshots byte-identical. See [mobile](v4_browser/rail-390.png) and [desktop](v4_browser/rail-1440.png). |
| Regenerated components | 41,524 implementation checks, 1,440 caught faults, 136 review cases, 215 [motion scenes](v4_browser/architecture.html) and 54 [interactive panels](v4_browser/panels.html). Rapid retargeting and remount results matched the locked evidence. |
| Shipping and backend | 256 patches applied and 256 defective variants caught. 3,584 Axum requests exercised 256 good handlers and 256 controls. An isolated PostgreSQL 18.7 instance passed 189 cases each for positive, negative, rollback, race, tenant, stale write and denial checks. |
| WebGPU and review | Chromium with SwiftShader and WebKit with the Apple adapter each verified 256 shaders and detected 256 faulty variants over 67 input samples. The review replay covered 16 reduced-motion, 16 animated and 16 defective cases. |
| Cross-browser layout | Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 passed 1,883 cases each, totaling 5,649. |

The three Mac dry runs reproduced byte for byte after extraction. Their A100 counterparts matched after normalizing the absolute image directory.

The [workspace inventory](workspace_files.json) covered 2,104 entries with no errors. It distinguishes parsing, syntax checks, PNG decoding, finite tensor checks and hashing. It excludes dependencies, temporary output, hidden metadata and skills.

The [local build record](v4_ready_runs.json) describes a prior local-only run. The host report records the newer checks. The broader legacy evaluation sweep had 33 passes, one failure because the historical Forge session JSON files were absent, and one skipped check because its external 44-task bundle was absent. No placeholder data or weakened assertions were used. Neither missing fixture belongs to the V4 package.

## Training host requirement

This host lacked bubblewrap and refused unprivileged user namespaces. Generated code was graded in disposable local Docker workers over the private SSH stream. Workers used an unprivileged account, read-only root, no network, no host mounts, dropped capabilities and bounded resources. The [launcher](../runpod_v4_apex_pipeline.sh) accepts this mode only for `--smoke-only` and rejects ambiguous commands. Full training still needs a Linux BF16 host with working native isolation. Repeat the native compiler checks and disposable rehearsal there before authorizing any training. See the [execution plan](../V4_PLAN.md).

### Reproducing the rehearsal

Start with the checksum in the exports directory. Unpack the archive on a clean Linux host. The native rehearsal requires Python 3.13, Node 26.15.1, pnpm 12.31.0, Rustup, working bubblewrap namespaces, build tools and a native BF16 CUDA GPU with at least 75 GiB capacity.

```sh
shasum -a 256 -c sakae-mini-v4-smoke.tar.gz.sha256
tar -xzf sakae-mini-v4-smoke.tar.gz
cd sakae-mini
export WORKSPACE="$PWD"
export HF_HOME="$PWD/../v4-hub"
bash runpod_v4_apex_pipeline.sh --verify-only
bash runpod_v4_apex_pipeline.sh --smoke-only
```

For smoke-only hosts without namespaces, first verify both copies of the archive. Run the following from the unpacked local copy with Docker Desktop running. It assumes a configured, authenticated SSH alias named `v4-smoke`, a verified host key and the remote project in `/workspace/sakae-mini`. The remote shell must have the required Python, Node and pnpm versions on PATH. This snippet never allocates or removes a GPU.

```python
import subprocess
from pipeline import v4_smoke_relay as wire

image = wire.build()
wire.controls(lambda task, answer: wire.evaluate(image, wire.payload(task, answer)))
command = (
    "cd /workspace/sakae-mini && WORKSPACE=$PWD HF_HOME=/workspace/v4-hub "
    "SAKAE_SMOKE_RELAY=1 bash runpod_v4_apex_pipeline.sh --smoke-only"
)
with subprocess.Popen(
    ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ForwardAgent=no",
     "-o", "StrictHostKeyChecking=yes", "v4-smoke", command],
    text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
) as process:
    try:
        wire.relay(image, process)
    finally:
        if process.poll() is None:
            process.terminate()
```

## Cleanup and cost

The launch and termination checks spanned 28 minutes. At the quoted $2.19 per hour the time-based estimate is $1.02 against a $5 ceiling. The pod was terminated and its absence was independently verified through the provider API. The provider had not returned any billing rows for this pod at the last check. The estimate is not a settled charge.
