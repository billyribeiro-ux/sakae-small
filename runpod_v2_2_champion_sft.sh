#!/usr/bin/env bash
# ==============================================================================
# Sakae Mini V2.2 Champion — SFT-Only (LoRA r=64, alpha=128, scale=2.0)
# ==============================================================================
# Hard-evidence architecture:
#   - Preserves ~95% of v2_sft_r64's winning corpus (zero domain cannibalization:
#     Rust/WASM >=40%, Svelte5 >=30%, Auditor instruct >=850, v1_1_mt incl. 66
#     oscillation rows, 89 spotless VLM PNGs)
#   - Adds 280 live-compiler/grader-verified surgical rows (~6.9% of corpus)
#     targeting v2_sft_r64's exact 6 verified misses (SAB70 Sv5/SK3.5/Drizzle+CDP,
#     Rust 2024 Semaphore/jsonwebtoken-12/garde, Sv5.61 zero-warn + Old->New,
#     short native-XML grounding + canonical Vite+ SK3.5 scaffold)
#   - Exact v2_sft_r64 update budget (r=64, alpha=128, lr=2.5e-5, 1.0 ep, ga=16,
#     auditor_pass_weight=1.4 on instruct PASS only) + --gdn-lr-mult 0.7
#     (weight-delta insight protecting Qwen3.5 GDN recurrent state)
#   - Saves 67%, 83%, best_val, and final checkpoints for local $0 eval selection
# ==============================================================================
set -euo pipefail

WORKSPACE="${WORKSPACE:-/workspace/sakae-mini}"
DATA_DIR="${WORKSPACE}/data/sakae_mini_v2_2_champion"
RECEIPT_JSON="${DATA_DIR}/V2_2_CORPUS_RECEIPT.json"
TRAIN_JSONL="${DATA_DIR}/sft_train.jsonl"
VALID_JSONL="${DATA_DIR}/sft_valid.jsonl"

SFT_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v2_2_champion_r64_adapter"
SFT_LOG="${WORKSPACE}/exports/sakae_small_v1/v2_2_champion_r64.log"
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

echo "=== [5/5] LAUNCH V2.2 CHAMPION SFT (LoRA r=64, alpha=128, lr=2.5e-5, gdn_mult=0.7, 1.0 ep) ==="
cd "${WORKSPACE}"
EXTRA_ARGS=()
if [[ "${QLORA_4BIT:-0}" == "1" ]]; then
  EXTRA_ARGS+=(--qlora-4bit)
fi

python3 -u sft.py \
  "${EXTRA_ARGS[@]}" \
  --unified-jsonl "${TRAIN_JSONL}" \
  --image-root "${DATA_DIR}/vlm_images" \
  --verifier-dir "${VERIFIER_DIR}" \
  --output-dir "${SFT_OUT_DIR}" \
  --lora-r 64 \
  --lora-alpha 128 \
  --epochs "${EPOCHS:-1.0}" \
  --lr "${LR:-2.5e-5}" \
  --gdn-lr-mult "${GDN_LR_MULT:-0.7}" \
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
echo "=== V2.2 CHAMPION SFT COMPLETE ==="
