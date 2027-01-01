# V4 Rust regression replay

This directory preserves the frozen staging inputs. The active builder integrates their verified patches into the training split. Every case was derived from an existing V4 training file. Use it for training review and regression checks only. It overlaps training data by construction.

- [cases.jsonl](cases.jsonl) stores the defective Rust code, observed diagnostic, intended single-line change, original source ID and exact patch. An edit can include unchanged context to keep the search unique.
- [cargo.json](cargo.json) records the independent compiler location, type label when available and the number of passing tests after repair. A diagnostic can point to a later use of a value.
- [candidate_patches.jsonl](candidate_patches.jsonl) contains 44 instruction rows with patch targets. The builder expands six edit anchors and narrows ten overlapping prompts to diagnostic excerpts. Every reconstructed source must still match the original hash.
- [receipt.json](receipt.json) locks the files, parent training file and processor. The eight observed compiler codes come from the failed A100 rehearsal.

## Reproduce locally

Run from the repository root with the pinned Python environment active, Docker available and `PROCESSOR_DIR` pointing to the verified local Qwen processor. The first command prints a local image digest. Set `IMAGE` to that digest for the remaining commands. The worker checks run offline.

```bash
python3 pipeline/v4_docker_runner.py --self-test
scratch="$(mktemp -d)"
python3 tools/build_rust_repair_replay.py "$IMAGE" "$scratch/cases.jsonl"
python3 tools/verify_rust_repair_replay.py "$IMAGE" "$scratch/cases.jsonl" "$scratch/cargo.json"
python3 tools/stage_rust_repair_cases.py "$scratch/cases.jsonl" "$scratch/cargo.json" "$PROCESSOR_DIR" "$scratch/staged"
cmp "$scratch/staged/candidate_patches.jsonl" data/sakae_mini_v4_rust_repair_replay/candidate_patches.jsonl
```

A rebuild of the Docker image can change its manifest digest. Compare the compiler outcomes separately from the image metadata. The active receipt records parent IDs and any context changes. The staging receipt remains immutable. Its inactive flag describes the original review step.
