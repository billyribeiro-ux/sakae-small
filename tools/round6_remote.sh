#!/usr/bin/env bash
# Bootstrap a disposable CUDA host. Only the versioned rehearsal can run here.
set -euo pipefail
cd /workspace/sakae-mini
export WORKSPACE="$PWD" HF_HOME=/workspace/hf_cache
export SAKAE_COMPILER=docker-relay PYTHONDONTWRITEBYTECODE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
export PIP_NO_CACHE_DIR=1 PIP_PROGRESS_BAR=off PIP_QUIET=1
export PYTHONNOUSERSITE=1
mkdir -p /workspace/local
if ! command -v uv >/dev/null; then
  python3 -m pip install --no-deps --target /workspace/uvtools uv==0.13.8
  export PATH="/workspace/uvtools/bin:$PATH"
fi
uv venv --seed --python 3.13.18 /workspace/bootstrap
export PATH="/workspace/bootstrap/bin:/workspace/local/bin:$PATH"
# Ensure the pinned Python can create venvs on Ubuntu hosts without ensurepip.
if ! python3 -m venv .venv-v4; then
  uv python install 3.13.18
  python_bin="$(uv python find --managed-python 3.13.18)"
  export PATH="$(dirname "$python_bin"):$PATH"
  python3 -m venv .venv-v4
fi
(
  cd /workspace/local
  file=node-v26.15.1-linux-x64.tar.xz
  url=https://nodejs.org/dist/v26.15.1
  curl -fsSL --retry 2 --max-time 120 "$url/$file" -o "$file"
  curl -fsSL --retry 2 --max-time 45 "$url/SHASUMS256.txt" | grep -F "  $file" | sha256sum -c -
  tar -xJf "$file" --strip-components=1
  npm install --ignore-scripts --no-audit --no-fund --global --prefix /workspace/local pnpm@12.31.0
)
node --version
pnpm --version
python3 --version
# release6 imports the image grader before the launcher installs its training venv.
awk '/^pillow==/{read_pin=1} read_pin{print; if ($0 !~ /\\$/) exit}' toolchains/v4/linux-cu.lock > /workspace/pillow.lock
python3 -m pip install --require-hashes --no-deps -r /workspace/pillow.lock
python3 -c 'from PIL import Image; print("Pillow bootstrap ready")'
bash runpod_v4_round6_pipeline.sh --smoke-only
