#!/usr/bin/env bash
# ==============================================================================
# Sakae Mini V2.3 Controlled Champion — Exact v2_sft_r64 A/B + 69 Surgical Rows
# ==============================================================================
# Strictly controlled single-variable upgrade over v2_sft_r64:
#   - Exact v2_sft_r64 hyperparameters: LoRA r=64, alpha=128 (scale=2.0),
#     lr=2.5e-5, gdn_lr_mult=1.0, max_tokens_cap=1024, grad_accum=16,
#     weight_decay=0.05, auditor_pass_weight=1.4, epochs=1.0 (246 opt steps)
#   - Preserves 3,867 verbatim V2_UNIFIED rows (100% of winning Rust/Svelte gold
#     pools and 100% of v1_1_mt untouched; drops only 107 broken VLM warning rows
#     + 10 train-valid overlaps)
#   - Adds ONLY 69 hand-diverse, non-templated, live-compiler/grader-verified
#     surgical rows (1.75% of corpus): 32 strictly 1:1 balanced SAB70 rows
#     (16 FAIL + 16 PASS twins), 12 cargo-tested Rust 2024 (6 jwt12 + 6 Semaphore),
#     13 live svelte@5.61.0 + tsc@7.1.1-rc zero-warn Svelte 5.61 components, and
#     12 short native-XML grounding/scaffold rows.
# ==============================================================================
set -euo pipefail

WORKSPACE="${WORKSPACE:-/workspace/sakae-mini}"
DATA_DIR="${WORKSPACE}/data/sakae_mini_v2_3_controlled"
RECEIPT_JSON="${DATA_DIR}/V2_3_CORPUS_RECEIPT.json"
TRAIN_JSONL="${DATA_DIR}/sft_train.jsonl"
VALID_JSONL="${DATA_DIR}/sft_valid.jsonl"

SFT_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v2_3_controlled_r64_adapter"
SFT_LOG="${WORKSPACE}/exports/sakae_small_v1/v2_3_controlled_r64.log"
VERIFIER_DIR="${VERIFIER_DIR:-/workspace/svelte5_verifier}"

export PIP_BREAK_SYSTEM_PACKAGES=1
export HF_HOME="${HF_HOME:-/workspace/hf_cache}"
export HF_XET_HIGH_PERFORMANCE=1
export TOKENIZERS_PARALLELISM=false
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"

mkdir -p "${SFT_OUT_DIR}" "${HF_HOME}" "${VERIFIER_DIR}"

echo "=== [1/5] FAIL-FAST GPU & CUDA PREFLIGHT ==="
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
python3 - <<'PY'
import torch
assert torch.cuda.is_available(), "CUDA NOT AVAILABLE — ABORTING"
vram_gb = torch.cuda.get_device_properties(0).total_memory / (1024**3)
assert torch.cuda.is_bf16_supported(), "BF16 NOT SUPPORTED — ABORTING"
print(f"GPU OK: {torch.cuda.get_device_name(0)} ({vram_gb:.1f}GB)")
PY

echo "=== [2/5] SHA-256 CORPUS LOCK & REAL VLM PNG PREFLIGHT ==="
test -d "${DATA_DIR}/vlm_images" || { echo "FATAL: missing ${DATA_DIR}/vlm_images" >&2; exit 1; }
PNG_CNT=$(find "${DATA_DIR}/vlm_images" -name "*.png" | wc -l)
echo "VLM_PNG_COUNT=${PNG_CNT}"
[[ "${PNG_CNT}" -ge 85 ]] || { echo "FATAL: expected >=85 real VLM .png files, got ${PNG_CNT}" >&2; exit 1; }
python3 - "${RECEIPT_JSON}" "${TRAIN_JSONL}" "${VALID_JSONL}" <<'PY'
import hashlib, json, pathlib, sys
receipt = json.loads(pathlib.Path(sys.argv[1]).read_text())
for path_str in sys.argv[2:]:
    p = pathlib.Path(path_str)
    actual = hashlib.sha256(p.read_bytes()).hexdigest()
    expected = receipt["sha256"][p.name]
    assert actual == expected, f"FATAL SHA-256 mismatch for {p.name}: {actual} != {expected}"
    print(f"SHA-256 OK: {p.name} = {actual[:16]}...")
PY

echo "=== [3/5] INSTALL PINNED PYTHON DEPS + FLA KERNELS + BLACKWELL TRITON ==="
python3 -m pip install --quiet --upgrade \
  "transformers==5.23.0" \
  "peft>=0.15.0" \
  "accelerate>=1.5.0" \
  "safetensors>=0.5.0" \
  "bitsandbytes>=0.45.0" \
  "Pillow>=11.0.0" \
  "sentencepiece>=0.2.0" \
  "hf_transfer>=0.1.9" \
  "flash-linear-attention==0.6.2" \
  "fla-core"

python3 - <<'PY'
import subprocess, torch
major, minor = torch.cuda.get_device_capability(0)
if major >= 12:
    import triton
    print(f"Blackwell sm_{major}{minor} detected with triton={triton.__version__}; checking triton>=3.7.1...")
    ver = tuple(int(x) for x in triton.__version__.split(".")[:3] if x.isdigit())
    if ver < (3, 7, 1):
        subprocess.run(["python3", "-m", "pip", "install", "--quiet", "--upgrade", "triton>=3.7.1"], check=False)
PY
python3 -m pip install --quiet --only-binary=:all: "causal-conv1d>=1.5.0" 2>/dev/null || echo "INFO: no prebuilt causal-conv1d wheel for this torch/cuda; using reference conv1d"

echo "=== [4/5] PRE-WARM SVELTE 5.61 VERIFIER ==="
if ! command -v node >/dev/null 2>&1; then
  apt-get update -qq && apt-get install -y -qq curl ca-certificates gnupg
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
  apt-get install -y -qq nodejs
fi
cd "${VERIFIER_DIR}"
if [[ ! -d "${VERIFIER_DIR}/node_modules/svelte" ]]; then
  npm init -y >/dev/null 2>&1 || true
  npm install --no-audit --no-fund --silent "svelte@5.61.0"
fi

echo "=== [5/5] LAUNCH V2.3 CONTROLLED SFT (LoRA r=64, alpha=128, lr=2.5e-5, gdn_mult=1.0, cap=1024, 1.0 ep) ==="
cd "${WORKSPACE}"
python3 -u sft.py \
  --unified-jsonl "${TRAIN_JSONL}" \
  --image-root "${DATA_DIR}/vlm_images" \
  --verifier-dir "${VERIFIER_DIR}" \
  --output-dir "${SFT_OUT_DIR}" \
  --lora-r 64 \
  --lora-alpha 128 \
  --epochs "${EPOCHS:-1.0}" \
  --lr "${LR:-2.5e-5}" \
  --gdn-lr-mult 1.0 \
  --grad-accum 16 \
  --weight-decay 0.05 \
  --auditor-pass-weight 1.4 \
  --multiturn-weight 1.0 \
  --max-seq-len 32768 \
  --save-eval-checkpoints \
  2>&1 | tee "${SFT_LOG}"

sync
test -f "${SFT_OUT_DIR}/SFT_RECEIPT.json"
test -f "${SFT_OUT_DIR}/adapter_model.safetensors"
sha256sum "${SFT_OUT_DIR}/adapter_model.safetensors"
echo "=== V2.3 CONTROLLED SFT COMPLETE ==="
