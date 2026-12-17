#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WASM_CANON="${REPO_ROOT}/study_canon_2026_12_10/wasm32_canon"

rustup target add wasm32-unknown-unknown
CARGO_TARGET_DIR="${WASM_CANON}/target" cargo check --manifest-path "${WASM_CANON}/Cargo.toml" --target wasm32-unknown-unknown
CARGO_TARGET_DIR="${WASM_CANON}/target" cargo check --manifest-path "${WASM_CANON}/Cargo.toml" --target wasm32-unknown-unknown --offline
ln -sfn "${WASM_CANON}" /tmp/sakae_v19_wasm_canon
echo "[setup_wasm32_canon] Ready: ${WASM_CANON} (and /tmp/sakae_v19_wasm_canon)"
