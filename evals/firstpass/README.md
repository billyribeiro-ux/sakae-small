# Measuring unaided first responses

This directory evaluates the pinned BF16 base chosen for V4. It cannot authorize training. No weights or V4 training manifests are changed. The new tasks are project holdouts, screened for near copies in the accessible data. No claim about the contents of the base model's pretraining is possible.

## Test boundaries

- The fresh panel contains 32 single-turn work requests. Only the request and, for two actions, the available tool schema go to the tokenizer. The private criteria and references stay in the scoring process. No examples, tool outputs, compiler messages, retrieval, or corrections are supplied at generation time. Tool requests are scored without acting on them.
- The 300 frozen tasks and three stress cases retain their original instructions, including system messages and history where present. These previously established tests are reported separately. The 12 open briefs receive diagnostics without an artistic score. Some require multiple integrated files, fixtures or human judgment.
- Responses are generated greedily with thinking disabled and one attempt, using the repository model pin and Apple MLX. Maximum new tokens are 6,144 for fresh and open tasks and 4,096 for the rest. An answer reaching its limit is retained and counted. Never regenerate an answer to improve a score.
- The lock binds the fresh inputs, harness, grader sources, control reports and active receipt. The overlap screen uses normalized sets of five-token shingles and a Jaccard threshold of 0.80. It detects near copies, with no guarantee of semantic independence. The prompt screen does not include the very small differences between alternative code patches in the grading fixtures.
- New work requests, controls and references are evaluation material. Once seen, keep them out of training and use new private tasks for the next independent release decision. The original four guided failures and their archived corrections are replayed separately. Source repairs never earn model credit.

## What the checks cover

The new Rust and WASM exercises run mandatory external tests in fresh unprivileged network-disabled containers with the local pinned toolchain. They require warning-free builds and, for WASM, the expected binding. Additional standalone compiler diagnostics identify errors below the rubric. A successful WASM binary by itself cannot establish correct behavior.

The TypeScript tasks require a complete answer, strict type checking and behavior in Chromium. Defective changes require a correct replacement. Clean changes must be left alone. Browser checks run components in separate contexts with requests intercepted, the local pinned assets and a restrictive content security policy. The 3D scenes run in Chromium with software WebGL. Other fresh visual exercises use Chromium, Firefox and WebKit, at 360 and 1,280 pixels, plus reduced motion at 360. Keyboard input, some accessibility rules, state transitions, focus, scroll travel and captured frame differences are checked as applicable. These checks cannot establish aesthetic merit, hardware frame rate or compliance with every accessibility rule.

The original visible-text probe uses innerText. It can include text with zero opacity. The separate offline probe measures visible opacity and tests a local dependency substitution for diagnosis. It never updates the original grade. Post-score extractions, standalone files and browser probes receive no credit. Some frozen submissions may depend on props or application context missing from a standalone render.

## Local use

Run in the project root with the pinned macOS Python and web environment, verified local model snapshot, local compiler image and Playwright browsers. Set `VERIFIER_DIR` to the absolute `toolchains/v4/web` path. `RUN` is a private work directory, `MODEL` is the verified snapshot. Use only the existing sealed prompts for repeatability checks. Do not reseal them.

```sh
python evals/firstpass/seal.py --check
python -m pytest -q evals/firstpass/test_firstpass.py
python evals/firstpass/archive.py
```

The last command checks the saved evidence archive and gallery without loading the model. To recount saved grades, unpack the verified ZIP into an empty local directory. Treat candidate code as untrusted data. With the same repository revision, run the following checks.

```sh
python evals/firstpass/report.py "$RUN" --require-perfect
```

Exit code 2 means at least one machine-graded task missed the requested target. Data or integrity errors fail separately. The report checks coverage, file digests, prompt settings, response bindings, browser matrices and frame hashes. Without a local model snapshot the recount checks the prior scorecard, omitting fresh tokenization. The archive checksums detect file changes. They cannot independently attest to execution.

For an independent replay in a separate workspace, keep all saved evidence intact. Use a fresh directory and rerun the controls there. Local browser captures may differ slightly by host. The sealed control hashes record the original observations, so an independent replay must preserve the original control bundle for the original recount. The basic execution order follows.

```sh
python evals/firstpass/controls.py "$RUN/check-controls" rust
python evals/firstpass/controls.py "$RUN/check-controls" web
python evals/firstpass/infer.py "$MODEL" "$RUN/runs" fresh frozen long open
for suite in fresh frozen long
do
  python evals/firstpass/score.py "$RUN/runs" "$suite" --model "$MODEL"
done
python evals/firstpass/diagnose.py "$RUN/runs"
python evals/firstpass/fresh_extra.py "$RUN/runs"
python evals/firstpass/offline_probe.py "$RUN/runs"
for suite in frozen open
do
  python evals/firstpass/supplement.py "$RUN/runs" "$suite" --model "$MODEL"
done
```

The practice builders are independent. `lessons.py` tests Rust and mutations, `practice_test.cjs` exercises the two visual examples, `practice_pack.py` checks their types and training masks, and `shipping.py` validates TS fixes and negative controls. Candidates remain separate under `data/sakae_mini_v4_firstpass_candidate`. The final shipping verification covers overlap across all 16 items. None are inputs to the reported model run.

