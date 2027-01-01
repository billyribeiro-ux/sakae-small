#!/usr/bin/env bash
# Disposable V4 candidate verification only. No training stage or pod creation.
set -euo pipefail

if (( $# != 1 )); then echo "An explicit mode is required" >&2; exit 2; fi
case "${1:-}" in
  --verify-only|--smoke-only) ;;
  *) echo "Expected --verify-only, or --smoke-only" >&2; exit 2 ;;
esac

if [[ "${SAKAE_SMOKE_RELAY:-0}" != 0 && ( "$1" != --smoke-only || "$SAKAE_SMOKE_RELAY" != 1 ) ]]; then
  echo "The legacy smoke relay flag is limited to --smoke-only" >&2
  exit 2
fi

case "${SAKAE_COMPILER:-bubblewrap}" in
  bubblewrap|docker-relay) ;;
  *) echo "Select bubblewrap or docker-relay explicitly" >&2; exit 2 ;;
esac
if [[ "${SAKAE_SMOKE_RELAY:-0}" == 1 ]]; then export SAKAE_COMPILER=docker-relay; fi

WORKSPACE="$(cd "$(dirname "$0")" && pwd)"
export WORKSPACE
DATA_DIR="$WORKSPACE/data/sakae_mini_v4_candidate7"
SFT_TRAIN_JSONL="${DATA_DIR}/sft_train.jsonl"
DPO_TRAIN_JSONL="${DATA_DIR}/dpo_v4_train.jsonl"
RL_PROMPTS_JSONL="$DATA_DIR/rlvr_v4_prompts.jsonl"

SFT_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v4_candidate7_sft_r64_adapter"
DPO_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v4_candidate7_dpo_r64_adapter"
RLVR_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v4_candidate7_dapo_v3_r64_adapter"
VERIFIER_DIR="$WORKSPACE/toolchains/v4/web"
cd "$WORKSPACE"
export VERIFIER_DIR
export SAKAE_V4_SIMILARITY="$DATA_DIR/similarity.json"
export PATH="$HOME/.cargo/bin:$PATH"
export RUSTUP_TOOLCHAIN=1.101.0
export HF_HOME="${HF_HOME:-/workspace/hf_cache}"
export HF_HUB_CACHE="$HF_HOME/hub"
export KERNELS_CACHE="$HF_HUB_CACHE"
export TRITON_DEFAULT_FP_FUSION=1
export TOKENIZERS_PARALLELISM=false
export PYTORCH_ALLOC_CONF="expandable_segments:True"
if [[ "${SAKAE_COMPILER:-bubblewrap}" == docker-relay ]]; then
  unset SAKAE_RUST_SANDBOX
else
  export SAKAE_RUST_SANDBOX=1
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info[:2]==(3,13) else "Python 3.13 required")'
python3 pipeline/v4_preflight.py --training-bank "$RL_PROMPTS_JSONL"
python3 evals/round6/release6.py verify "$WORKSPACE/data/sakae_mini_v4_round6" "$WORKSPACE/data/sakae_mini_v4_round6/rlvr_v4_prompts.jsonl"
python3 evals/candidate7/rehearse7.py
if [[ "$1" == "--verify-only" ]]; then exit 0; fi
if [[ "$(uname -s)" != Linux ]] || ! command -v nvidia-smi >/dev/null; then
  echo "Host rehearsal requires Linux with an NVIDIA GPU" >&2
  exit 1
fi
for output in "$SFT_OUT_DIR" "$DPO_OUT_DIR" "$RLVR_OUT_DIR"; do
  if [[ -e "$output" ]]; then echo "Output already exists $output" >&2; exit 1; fi
done
mkdir -p "$(dirname "$SFT_OUT_DIR")" "$HF_HOME"
if [[ -n "${SAKAE_RUST_SANDBOX:-}" ]]; then
  command -v bwrap
  bwrap --unshare-all --die-with-parent --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib64 /lib64 -- /usr/bin/true
fi
[[ "$(node --version)" == "v26.15.1" ]]
[[ "$(cd "$VERIFIER_DIR" && pnpm --version)" == "12.31.0" ]]
python3 -m venv "$WORKSPACE/.venv-v4"
export PATH="$WORKSPACE/.venv-v4/bin:$PATH"
python3 -m pip install --require-hashes -r toolchains/v4/linux-cu.lock
python3 -m pip check
(cd "$VERIFIER_DIR" && pnpm install --frozen-lockfile)
if [[ "${SAKAE_COMPILER:-bubblewrap}" == docker-relay ]]; then
  python3 -u pipeline/v4_smoke_relay.py probe "$1"
else
rustup toolchain install "$RUSTUP_TOOLCHAIN" --profile minimal --target wasm32-unknown-unknown
for canon in rust_2024_canon wasm32_canon; do
  cargo fetch --locked --manifest-path "toolchains/v4/$canon/Cargo.toml"
done
python3 - <<'CHECK'
import sys
sys.path.insert(0,'evals')
import sakae_bench_200_grader as b
for grade,source in [(b.grade_rust2024_task,'#[test] fn smoke(){assert_eq!(2+2,4)}'),
                     (b.grade_wasm32_task,'use wasm_bindgen::prelude::*;\n#[wasm_bindgen] pub fn smoke()->u32{4}')]:
    result=grade('```rust\n#![forbid(unsafe_code)]\n'+source+'\n```',{})
    if not result['passed']: raise RuntimeError(result)
CHECK
fi
echo "=== [1/2] GPU & BF16 PREFLIGHT ==="
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
python3 - <<'PY'
import torch
if not torch.cuda.is_available() or not torch.cuda.is_bf16_supported(including_emulation=False): raise RuntimeError("Native BF16 CUDA GPU required")
vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
print(f"GPU OK: {torch.cuda.get_device_name(0)} ({vram_gb:.1f}GB)")
if vram_gb < 75: raise RuntimeError(f"Expected at least 75 GiB for the 24K rehearsal, got {vram_gb:.1f}")
PY

# Verify each weight, tokenizer asset and Hub kernel before any model code runs.
python3 pipeline/v4_gpu_cache.py "$HF_HUB_CACHE" --fetch
export HF_HUB_OFFLINE=1
TOKENIZER=$(python3 -c 'from pathlib import Path; import os,sft; print(Path(os.environ["HF_HUB_CACHE"])/("models--"+sft.MODEL_ID.replace("/","--"))/"snapshots"/sft.MODEL_REV)')
SFT_CORE="$DATA_DIR/core.json"
python3 sft.py --data-dir "$DATA_DIR" --dry-run --distinct-tail "$SFT_CORE" --epochs 1.5 --unified-jsonl "$SFT_TRAIN_JSONL" --image-root "$DATA_DIR/vlm_images" --grad-accum 16 --output-dir "$SFT_OUT_DIR"
python3 dpo_train_v4.py --dry-run --tokenizer "$TOKENIZER" --sft-adapter "$SFT_OUT_DIR" --dpo-jsonl "$DPO_TRAIN_JSONL" --output-dir "$DPO_OUT_DIR"
python3 rlvr_grpo_v3.py --dry-run --data-dir "$DATA_DIR" --group-size 8 --max-steps 64 --init-adapter "$DPO_OUT_DIR" --prompts-jsonl "$RL_PROMPTS_JSONL" --output-dir "$RLVR_OUT_DIR"

echo "=== [2/2] DISPOSABLE BF16, ADAPTER RELOAD AND ROLLOUT TEST ==="
python3 -u evals/candidate7/host7.py "$DATA_DIR" "$RL_PROMPTS_JSONL" 64 128 \
  | python3 -u pipeline/v4_smoke_relay.py log "$WORKSPACE/exports/v4_candidate7_host_smoke.log"
