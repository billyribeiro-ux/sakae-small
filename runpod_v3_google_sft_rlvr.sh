#!/usr/bin/env bash
# ==============================================================================
# Sakae Mini V3 Google-Rigor Pipeline — Staged Launcher (NOT AUTO-EXECUTED)
# ==============================================================================
# Stage 1 (SFT): Fixed sft.py (`count_stripped_assistant_turns` gated on
#   enable_thinking=True -> restores 655,611 wiped instruct tokens;
#   max_tokens_cap=1024; gdn_lr_mult=1.0; auditor_pass_weight=1.55 for exact
#   PASS:FAIL gradient parity under mask_empty_think_prefix_ids).
# Stage 2 (DAPO/GRPO v2 RLVR): Mixed-domain live-compiler RLVR (`rlvr_grpo_v2.py`)
#   with asymmetric -1.5 clean-PR FP penalty, DAPO clip-higher (0.20 / 0.28),
#   token-level normalization, k3 KL (beta=0.03), and KL circuit breaker (0.15).
# ==============================================================================
set -euo pipefail

WORKSPACE="${WORKSPACE:-/workspace/sakae-mini}"
SFT_DATA_DIR="${SFT_DATA_DIR:-${WORKSPACE}/data/sakae_mini_v3_google_clean}"
SFT_TRAIN_JSONL="${SFT_DATA_DIR}/sft_train.jsonl"
SFT_RECEIPT_JSON="${SFT_DATA_DIR}/V3_GOOGLE_CLEAN_RECEIPT.json"
RL_PROMPTS_JSONL="${RL_PROMPTS_JSONL:-${WORKSPACE}/data/rlvr_v2_prompts.jsonl}"
FROZEN_BENCH="${WORKSPACE}/evals/benchmarks/sakae_bench_200_v1.jsonl"

SFT_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v3_google_sft_r64_adapter"
RLVR_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v3_google_dapo_r64_adapter"
VERIFIER_DIR="${VERIFIER_DIR:-/workspace/svelte5_verifier}"

export PIP_BREAK_SYSTEM_PACKAGES=1
export HF_HOME="${HF_HOME:-/workspace/hf_cache}"
export HF_XET_HIGH_PERFORMANCE=1
export TOKENIZERS_PARALLELISM=false
export PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"

mkdir -p "${SFT_OUT_DIR}" "${RLVR_OUT_DIR}" "${HF_HOME}" "${VERIFIER_DIR}"

echo "=== [1/4] GPU & TOOLCHAIN PREFLIGHT ==="
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
python3 - <<'PY'
import torch
assert torch.cuda.is_available() and torch.cuda.is_bf16_supported(), "BF16 CUDA GPU required"
print(f"GPU OK: {torch.cuda.get_device_name(0)} ({torch.cuda.get_device_properties(0).total_memory/(1024**3):.1f}GB)")
PY

echo "=== [2/4] INSTALL PINNED DEPS + FLA + BLACKWELL TRITON + REAL COMPILER VERIFIERS ==="
python3 -m pip install --quiet --upgrade \
  "transformers==5.23.0" "peft>=0.15.0" "accelerate>=1.5.0" "safetensors>=0.5.0" \
  "Pillow>=11.0.0" "sentencepiece>=0.2.0" "hf_transfer>=0.1.9" \
  "flash-linear-attention==0.6.2" "fla-core"
python3 - <<'PY'
import subprocess, torch
if torch.cuda.get_device_capability(0)[0] >= 12:
    import triton
    ver = tuple(int(x) for x in triton.__version__.split(".")[:3] if x.isdigit())
    if ver < (3, 7, 1):
        subprocess.run(["python3", "-m", "pip", "install", "--quiet", "--upgrade", "triton>=3.7.1"], check=False)
PY

# Install Node 22 + real svelte@5.63 compiler in VERIFIER_DIR for live Svelte 5 verification (SFT + RLVR)
if ! command -v node >/dev/null 2>&1; then
  apt-get update -qq && apt-get install -y -qq curl ca-certificates gnupg >/dev/null 2>&1
  curl -fsSL https://deb.nodesource.com/setup_22.x | bash - >/dev/null 2>&1
  apt-get install -y -qq nodejs >/dev/null 2>&1
fi
if [[ ! -d "${VERIFIER_DIR}/node_modules/svelte" ]]; then
  (cd "${VERIFIER_DIR}" && npm init -y >/dev/null 2>&1 && npm install --no-audit --no-fund --silent "svelte@5.63.0" "typescript@7.1.2" >/dev/null 2>&1)
fi
node -e "require('${VERIFIER_DIR}/node_modules/svelte/compiler')" || { echo "FATAL: svelte@5.63 compiler missing in ${VERIFIER_DIR}"; exit 1; }
[[ -d "${SFT_DATA_DIR}/vlm_images" && ! -L "${SFT_DATA_DIR}/vlm_images" ]] || { echo "FATAL: ${SFT_DATA_DIR}/vlm_images must be a real portable directory"; exit 1; }

# Install Rust (Edition 2024 + wasm32 target) and pre-warm Cargo crate caches if Stage 2 RLVR is enabled
if [[ -f "${RL_PROMPTS_JSONL}" ]]; then
  export PATH="${HOME}/.cargo/bin:${PATH}"
  if ! command -v rustc >/dev/null 2>&1; then
    echo "Installing rustup stable + wasm32-unknown-unknown for Stage 2 RLVR..."
    curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain stable >/dev/null 2>&1
    export PATH="${HOME}/.cargo/bin:${PATH}"
    rustup target add wasm32-unknown-unknown >/dev/null 2>&1 || true
  fi
  command -v rustc >/dev/null 2>&1 || { echo "FATAL: rustc required for Stage 2 RLVR"; exit 1; }
  echo "Verifier toolchain OK: node=$(node --version) rustc=$(rustc --version)"
  if [[ -f "${WORKSPACE}/study_canon_2026_12_10/rust_2024_canon/Cargo.toml" ]]; then
    echo "Pre-warming rust_2024_canon Cargo offline cache..."
    (cd "${WORKSPACE}/study_canon_2026_12_10/rust_2024_canon" && cargo fetch && cargo test --lib --no-run) >/dev/null 2>&1 || true
  fi
  if [[ -f "${WORKSPACE}/study_canon_2026_12_10/wasm32_canon/Cargo.toml" ]]; then
    echo "Pre-warming wasm32_canon Cargo offline cache..."
    (cd "${WORKSPACE}/study_canon_2026_12_10/wasm32_canon" && cargo fetch && cargo check --target wasm32-unknown-unknown) >/dev/null 2>&1 || true
  fi
fi
export VERIFIER_DIR

echo "=== [3/4] STAGE 1: PRE-SFT RECEIPT LOCK & FIXED SFT (cap=1024, gdn_mult=1.0, pass_weight=1.55) ==="
cd "${WORKSPACE}"
python3 - "${SFT_TRAIN_JSONL}" "${SFT_RECEIPT_JSON}" <<'PY'
import hashlib, json, sys
from pathlib import Path
train_p, rec_p = Path(sys.argv[1]), Path(sys.argv[2])
assert train_p.is_file(), f"Missing train corpus: {train_p}"
if rec_p.is_file():
    rec = json.loads(rec_p.read_text())
    actual = hashlib.sha256(train_p.read_bytes()).hexdigest()
    assert actual == rec["train_sha256"], f"SHA mismatch: {actual} != {rec['train_sha256']}"
    aud = rec["post_audit_train"]
    assert aud["critical_row_count"] == 0 and aud["high_row_count"] == 0 and aud["medium_only_row_count"] == 0, aud
    assert aud["svelte_compile_err"] == 0 and aud["svelte_compile_warn"] == 0, aud
    print(f"V3 CLEAN CORPUS LOCK VERIFIED: {rec['final_train_rows']} rows, sha256={actual[:16]}..., 0 defects")
PY
python3 -u sft.py \
  --unified-jsonl "${SFT_TRAIN_JSONL}" \
  --image-root "${SFT_DATA_DIR}/vlm_images" \
  --verifier-dir "${VERIFIER_DIR}" \
  --output-dir "${SFT_OUT_DIR}" \
  --lora-r 64 \
  --lora-alpha 128 \
  --epochs "${EPOCHS:-1.0}" \
  --lr "${LR:-2.5e-5}" \
  --gdn-lr-mult 1.0 \
  --grad-accum 16 \
  --weight-decay 0.05 \
  --auditor-pass-weight 1.55 \
  --multiturn-weight 1.0 \
  --max-seq-len 32768 \
  --save-eval-checkpoints \
  2>&1 | tee "${SFT_OUT_DIR}.log"

if [[ -f "${RL_PROMPTS_JSONL}" ]]; then
  echo "=== [4/4] STAGE 2: MIXED-DOMAIN LIVE-COMPILER DAPO / GRPO V2 ==="
  python3 -u rlvr_grpo_v2.py \
    --sft-adapter "${SFT_OUT_DIR}" \
    --prompts-jsonl "${RL_PROMPTS_JSONL}" \
    --frozen-bench "${FROZEN_BENCH}" \
    --output-dir "${RLVR_OUT_DIR}" \
    --group-size 8 \
    --max-steps "${RL_STEPS:-64}" \
    --save-every 16 \
    --lr 3.0e-6 \
    --eps-low 0.20 \
    --eps-high 0.28 \
    --kl-beta 0.03 \
    --max-kl-ema 0.15 \
    2>&1 | tee "${RLVR_OUT_DIR}.log"
else
  echo "=== [4/4] SKIPPED STAGE 2 (set RL_PROMPTS_JSONL to enable mixed-domain DAPO/GRPO v2) ==="
fi

sync
echo "=== V3 GOOGLE-RIGOR PIPELINE COMPLETE ==="
