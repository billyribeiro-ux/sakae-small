#!/usr/bin/env bash
# Runs on an existing host only. Never provisions a Pod or changes serving.
set -euo pipefail

if (( $# != 1 )); then echo "An explicit mode is required" >&2; exit 2; fi
case "${1:-}" in
  --verify-only|--smoke-only|--train-sft|--train-dpo|--train-rl|--train) ;;
  *) echo "Expected an explicit verification, smoke or training mode" >&2; exit 2 ;;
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
DATA_DIR="$WORKSPACE/data/sakae_mini_v4_candidate8"
SFT_TRAIN_JSONL="${DATA_DIR}/sft_train.jsonl"
DPO_TRAIN_JSONL="${DATA_DIR}/dpo_v4_train.jsonl"
RL_PROMPTS_JSONL="$DATA_DIR/rlvr_v4_prompts.jsonl"

SFT_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v4_candidate8_sft_r64_adapter"
DPO_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v4_candidate8_dpo_r64_adapter"
RLVR_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v4_candidate8_rl_r64_adapter"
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
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
python3 evals/candidate8/lock8.py
python3 pipeline/v4_preflight.py --training-bank "$RL_PROMPTS_JSONL"
python3 evals/round6/release6.py verify "$WORKSPACE/data/sakae_mini_v4_round6" "$WORKSPACE/data/sakae_mini_v4_round6/rlvr_v4_prompts.jsonl"
if [[ "$1" == "--verify-only" ]]; then
  python3 evals/candidate8/rehearse8.py
  python3 evals/candidate8/verify8.py
  exit 0
fi
if [[ "$(uname -s)" != Linux ]] || ! command -v nvidia-smi >/dev/null; then
  echo "Host rehearsal requires Linux with an NVIDIA GPU" >&2
  exit 1
fi
if [[ -e "$WORKSPACE/exports/v4_candidate8_host_smoke.log" || -L "$WORKSPACE/exports/v4_candidate8_host_smoke.log" ]]; then
  echo "Use a fresh work directory and retain the earlier smoke receipt" >&2
  exit 1
fi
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
python3 evals/candidate8/rehearse8.py
python3 evals/candidate8/verify8.py
python3 evals/candidate8/stages.py check "$1"
(cd "$VERIFIER_DIR" && pnpm install --frozen-lockfile)
if [[ "${SAKAE_COMPILER:-bubblewrap}" == docker-relay ]]; then
  relay_mode=--train
  if [[ "$1" == --smoke-only ]]; then relay_mode=--smoke-only; fi
  python3 -u pipeline/v4_smoke_relay.py probe "$relay_mode"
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

python3 evals/candidate8/stages.py dry "$TOKENIZER"
echo "=== DISPOSABLE CANDIDATE 8 CUDA REHEARSAL ==="
python3 -u evals/candidate8/host8.py "$DATA_DIR" "$RL_PROMPTS_JSONL" 64 128 |
  python3 -u pipeline/v4_smoke_relay.py log "$WORKSPACE/exports/v4_candidate8_host_smoke.log"
python3 evals/candidate8/policy8.py smoke
if [[ "$1" == --smoke-only ]]; then exit 0; fi
python3 -u evals/candidate8/stages.py run "$1" 2>&1 |
  python3 -u pipeline/v4_smoke_relay.py log "$WORKSPACE/exports/v4_candidate8_${1#--}.log"
sync
