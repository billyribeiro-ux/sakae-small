#!/usr/bin/env bash
set -euo pipefail
cd /workspace/verify
export HF_HOME=/workspace/hub HF_HUB_CACHE=/workspace/hub/data KERNELS_CACHE=/workspace/hub/data
export PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1 TOKENIZERS_PARALLELISM=false
export PYTORCH_ALLOC_CONF=expandable_segments:True
export TRITON_DEFAULT_FP_FUSION=1
python3 -V
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
if ! command -v uv >/dev/null; then
  python3 -m pip install --no-cache-dir --target /workspace/uvtools --no-deps uv==0.13.8
  export PATH="/workspace/uvtools/bin:$PATH"
fi
uv --version
uv venv --seed --python 3.13.18 .venv
export PATH="$PWD/.venv/bin:$PATH"
python -m pip install --no-cache-dir -q --require-hashes -r linux-cu.lock
python -m pip check
python -u pipeline/v4_gpu_cache.py "$HF_HUB_CACHE" --fetch
export HF_HUB_OFFLINE=1
python -u gpu6.py
