# Sakae Mini V4 · Round 6

**Training is blocked.** The pinned Qwen3.5-9B BF16 base passed 12 of 38 fresh tasks, with 12/32 primary and 0/6 project results. The release requires 38/38 plus a successful host smoke test. No V4 weights were trained or promoted.

## Recovery on January 1, 2027

The initial RunPod A100 stopped during Python setup. The H100 completed the 38 fresh tasks. It then finished 21 of the 23 previous failures before the time limit, with one pass. The Mac replay stopped after saving one of the two remaining answers. A separate MLX rerun reproduced that saved answer byte for byte and completed the missing one. Both failed isolated Rust compilation. The [replay record](reports/round6/local-replay.json) stays separate from [the first-pass score](reports/round6/fresh.json).

The next hardware step is a disposable rehearsal of this exact release. The older `pipeline/v4_docker_runner.py` calls the Apex launcher. Use the versioned Round 6 launcher for this release. Keep later smoke results and assisted evaluations separate from this frozen record.

## Verified inputs

Use [the Round 6 manifest](data/sakae_mini_v4_round6.json), [training data](data/sakae_mini_v4_round6) and [versioned launcher](runpod_v4_round6_pipeline.sh) together. The previous manifest at `data/sakae_mini_v4_current.json` remains bound to the frozen Round 5 archive. The Q6 and Q8 V3 deployment directories have been removed on request. Their [receipts](reports/round6/retired) remain available.

The six supervised visual examples are active. The [four new preference pairs](data/sakae_mini_v4_round6_candidate) are separate candidates. No correction from either evaluation panel was added to the training set.

## Evidence

- [Scorecard and per-failure register](reports/round6/RESULTS.md)
- [Original model answers](reports/round6/submissions.html)
- [Visual index](reports/round6/index.html) and [interactive preview of 42 authored examples](reports/round6/preview.html)
- [Browser frames and source for the original 23 fixes](reports/round6/review.html)
- [Reproducibility archive](exports/v4-round6-local-evidence.zip)

Run from the project root with Python 3.13 and the pinned project dependencies. On the original Mac the environment is under `exports/.v4round6/.venv`. The recovery ZIP excludes environments and base weights. These commands run offline and leave the training gate in place.

```sh
if test -x exports/.v4round6/.venv/bin/python3; then
  export PATH="$PWD/exports/.v4round6/.venv/bin:$PATH"
fi
WORKSPACE="$PWD" bash runpod_v4_round6_pipeline.sh --verify-only
python3 evals/round6/evidence6.py
```

## Priorities before the next fresh run

1. Resolve the inference baseline. Corpus edits alone cannot change the untrained base. If the 38/38 requirement applies before any training, a different checkpoint would need its own evaluation under the same rules.
2. Check standalone offline packaging, Svelte 5 warnings and component boundaries, semantic motion, keyboard behavior and accessible modal focus. Use the additional subject-motion tests to detect background-only motion.
3. Test Rust library files independently of Cargo manifests. Exercise parser failure atomicity, exact public signatures and waveform edge cases in both native Rust and JavaScript.
4. Test shipping reviews against the stated contract. Require a reproducible in-domain counterexample before rejecting a working change.
5. Use new sealed tasks for any subsequent first-pass claim. Keep all work on these known failures in the regression suite. The optional [local diagnostics](runtime/v4_round6/contract_audit.py) have been tuned on these failures and provide only review hints.

