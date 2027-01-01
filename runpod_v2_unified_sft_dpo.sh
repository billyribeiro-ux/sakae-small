#!/usr/bin/env bash
# ==============================================================================
# Sakae Mini v2 Unified Pipeline — Clean-Base LoRA r=64 SFT + DPO (RunPod RTX 6000)
# ==============================================================================
# Stage 2: Clean-base Qwen/Qwen3.5-9B -> LoRA r=64, alpha=128 SFT on 3,984 rows
#          (249 optimizer steps at grad_accum=16, lr=2.5e-5, pass_weight=1.4)
# Stage 3: Offline Compiler-Verified DPO (512 pairs, 32 optimizer steps,
#          beta=0.1, anchor_nll_weight=0.15, lr=3e-6) continuing from Stage 2.
# Both adapters + receipts + logs are preserved for local $0 MLX6 export & eval.
# ==============================================================================

set -euo pipefail

WORKSPACE="${WORKSPACE:-/workspace/sakae-mini}"
DATA_DIR="${WORKSPACE}/data/sakae_mini_v2_unified"
SFT_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v2_sft_r64_adapter"
DPO_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v2_dpo_r64_adapter"
SFT_LOG="${WORKSPACE}/exports/sakae_small_v1/v2_sft_r64.log"
DPO_LOG="${WORKSPACE}/exports/sakae_small_v1/v2_dpo_r64.log"

EXPECTED_SFT_TRAIN_SHA="c1ac7b40f7e7f6f83087a998b4b1b1297c57e0c511a4072526b3d7a1072e7035"
EXPECTED_SFT_VALID_SHA="9e72813f3b8f996010d6cb7d3372fe63f03807bf7c713597b5fc34f55290f4a4"
EXPECTED_DPO_TRAIN_SHA="cab21eab00d07a35909a1a6e58dc4647091ca87a75ff16937226abb9952ed33c"

export PIP_BREAK_SYSTEM_PACKAGES=1
export HF_HOME="${HF_HOME:-/workspace/hf_cache}"
export HF_XET_HIGH_PERFORMANCE=1
export TOKENIZERS_PARALLELISM=false
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"

mkdir -p "${SFT_OUT_DIR}" "${DPO_OUT_DIR}" "${HF_HOME}"

echo "=== [1/6] FAIL-FAST GPU & CUDA PREFLIGHT ==="
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
python3 - <<'PY'
import torch
assert torch.cuda.is_available(), "CUDA NOT AVAILABLE — ABORTING"
dev = torch.cuda.get_device_name(0)
cap = torch.cuda.get_device_capability(0)
vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
print(f"torch={torch.__version__} cuda={torch.version.cuda} device={dev} sm={cap} vram_gb={vram_gb:.1f}")
assert torch.cuda.is_bf16_supported(), "BF16 NOT SUPPORTED — ABORTING"
assert vram_gb >= 80.0, f"EXPECTED >=80GB VRAM FOR r=64 SFT+DPO, GOT {vram_gb:.1f}GB"
PY

echo "=== [2/6] SHA-256 CORPUS LOCK VERIFICATION ==="
ACTUAL_SFT_TRAIN_SHA="$(sha256sum "${DATA_DIR}/sft_train.jsonl" | awk '{print $1}')"
ACTUAL_SFT_VALID_SHA="$(sha256sum "${DATA_DIR}/sft_valid.jsonl" | awk '{print $1}')"
ACTUAL_DPO_TRAIN_SHA="$(sha256sum "${DATA_DIR}/dpo_train.jsonl" | awk '{print $1}')"
[[ "${ACTUAL_SFT_TRAIN_SHA}" == "${EXPECTED_SFT_TRAIN_SHA}" ]] || { echo "FATAL: sft_train SHA mismatch: ${ACTUAL_SFT_TRAIN_SHA}" >&2; exit 1; }
[[ "${ACTUAL_SFT_VALID_SHA}" == "${EXPECTED_SFT_VALID_SHA}" ]] || { echo "FATAL: sft_valid SHA mismatch: ${ACTUAL_SFT_VALID_SHA}" >&2; exit 1; }
[[ "${ACTUAL_DPO_TRAIN_SHA}" == "${EXPECTED_DPO_TRAIN_SHA}" ]] || { echo "FATAL: dpo_train SHA mismatch: ${ACTUAL_DPO_TRAIN_SHA}" >&2; exit 1; }
echo "SHA-256 OK: sft_train=${ACTUAL_SFT_TRAIN_SHA:0:12} sft_valid=${ACTUAL_SFT_VALID_SHA:0:12} dpo_train=${ACTUAL_DPO_TRAIN_SHA:0:12}"

echo "=== [3/6] INSTALL PINNED DEPENDENCIES + FLA KERNELS ==="
python3 -m pip install --quiet --upgrade \
  "transformers==5.23.0" \
  "peft>=0.15.0" \
  "accelerate>=1.5.0" \
  "safetensors>=0.5.0" \
  "Pillow>=11.0.0" \
  "sentencepiece>=0.2.0" \
  "hf_transfer>=0.1.9" \
  "flash-linear-attention==0.6.2" \
  "fla-core"

echo "=== [4/6] STAGE 2 — CLEAN-BASE LoRA r=64 SFT (3,984 ROWS / 249 STEPS) ==="
cd "${WORKSPACE}"
python3 -u "${WORKSPACE}/sft.py" \
  --unified-jsonl "${DATA_DIR}/sft_train.jsonl" \
  --output-dir "${SFT_OUT_DIR}" \
  --image-root "${DATA_DIR}/vlm_images" \
  --lock-path "${WORKSPACE}/SAKAE_LOCK_2026_12_14.json" \
  --lora-r 64 \
  --lora-alpha 128 \
  --epochs 1.0 \
  --lr 2.5e-5 \
  --grad-accum 16 \
  --auditor-pass-weight 1.4 \
  --multiturn-weight 1.0 \
  --max-seq-len 32768 \
  2>&1 | tee "${SFT_LOG}"

test -f "${SFT_OUT_DIR}/SFT_RECEIPT.json"
test -f "${SFT_OUT_DIR}/adapter_model.safetensors"
cat "${SFT_OUT_DIR}/SFT_RECEIPT.json"

echo "=== [5/6] STAGE 3 — COMPILER-VERIFIED DPO (512 PAIRS / 32 STEPS) ==="
python3 -u "${WORKSPACE}/dpo_train.py" \
  --sft-adapter "${SFT_OUT_DIR}" \
  --dpo-jsonl "${DATA_DIR}/dpo_train.jsonl" \
  --output-dir "${DPO_OUT_DIR}" \
  --beta 0.1 \
  --anchor-nll-weight 0.15 \
  --lr 3.0e-6 \
  --grad-accum 16 \
  --epochs 1.0 \
  --max-seq-len 4096 \
  2>&1 | tee "${DPO_LOG}"

echo "=== [6/6] FLUSH DISK & VERIFY BOTH ADAPTER ARTIFACTS ==="
sync
test -f "${DPO_OUT_DIR}/DPO_RECEIPT.json"
test -f "${DPO_OUT_DIR}/adapter_model.safetensors"
sha256sum \
  "${SFT_OUT_DIR}/SFT_RECEIPT.json" \
  "${SFT_OUT_DIR}/adapter_model.safetensors" \
  "${DPO_OUT_DIR}/DPO_RECEIPT.json" \
  "${DPO_OUT_DIR}/adapter_model.safetensors"
cat "${DPO_OUT_DIR}/DPO_RECEIPT.json"
echo "=== RUNPOD V2 UNIFIED SFT+DPO COMPLETE ==="
