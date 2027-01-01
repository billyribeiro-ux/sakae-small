#!/usr/bin/env bash
# ==============================================================================
# Sakae Mini V4 ("Apex-9B") 3-Stage Pipeline — Staged Launcher (NOT AUTO-EXECUTED)
# ==============================================================================
# Stage 1: Precision BF16 SFT (`sft.py`) on the audited `sakae_mini_v4_ready`
#          (Rust 2024 Canon, Svelte 5.64, SK3.7, Motion/WebGPU/Drizzle, Contrastive
#          Ship Auditor twins, and 20K+ Long-Context IDE Agentic trajectories;
#          LoRA r=64, alpha=128, max_seq_len=24576, 333 vision + 29 MTP frozen).
# Stage 2: Offline Compiler-Grounded DPO + NLL Anchor (`dpo_train_v4.py`) on
#          1,881 pairs (XML tool hygiene, Ship Auditor contrastive, Rust 2024,
#          Svelte 5.64 / SK3.7) with dual PEFT adapters (`sft_ref` frozen).
# Stage 3: Dense 6-Track Live-Compiler DAPO / GRPO v3 (`rlvr_grpo_v3.py`) on
#          192 disjoint prompts (`rust_2024`, `svelte5`, `sk35_ts`, `wasm32`,
#          `agentic_grounding`, `ship_auditor`), dense shaped rewards, `-2.0`
#          malformed-XML penalty, `-1.5` clean-PR FP penalty, `save_every=8`.
# ==============================================================================
set -euo pipefail

if (( $# != 1 )); then echo "An explicit mode is required" >&2; exit 2; fi
case "${1:-}" in
  --verify-only|--smoke-only|--train) ;;
  *) echo "Expected --verify-only, --smoke-only or --train" >&2; exit 2 ;;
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

WORKSPACE="${WORKSPACE:-/workspace/sakae-mini}"
DATA_DIR="${DATA_DIR:-${WORKSPACE}/data/sakae_mini_v4_ready}"
SFT_TRAIN_JSONL="${DATA_DIR}/sft_train.jsonl"
DPO_TRAIN_JSONL="${DATA_DIR}/dpo_v4_train.jsonl"
RL_PROMPTS_JSONL="${RL_PROMPTS_JSONL:-${DATA_DIR}/rlvr_v4_prompts.jsonl}"

SFT_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v4_apex_sft_r64_adapter"
DPO_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v4_apex_dpo_r64_adapter"
RLVR_OUT_DIR="${WORKSPACE}/exports/sakae_small_v1/v4_apex_dapo_v3_r64_adapter"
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
if [[ "$DATA_DIR" != "$WORKSPACE/data/sakae_mini_v4_ready" ]]; then
  python3 pipeline/v4_ready.py verify "$DATA_DIR"
fi
if [[ "${1:-}" == "--verify-only" ]]; then exit 0; fi
if [[ "$1" == "--train" ]]; then
  python3 pipeline/v4_firstpass_gate.py
fi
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
echo "=== [1/5] GPU & BF16 PREFLIGHT ==="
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
python3 sft.py --data-dir "$DATA_DIR" --dry-run --distinct-tail "$SFT_CORE" --epochs "${EPOCHS:-1.5}" --unified-jsonl "$SFT_TRAIN_JSONL" --image-root "$DATA_DIR/vlm_images" --grad-accum 16 --output-dir "$SFT_OUT_DIR"
python3 dpo_train_v4.py --dry-run --tokenizer "$TOKENIZER" --sft-adapter "$SFT_OUT_DIR" --dpo-jsonl "$DPO_TRAIN_JSONL" --output-dir "$DPO_OUT_DIR"
python3 rlvr_grpo_v3.py --dry-run --data-dir "$DATA_DIR" --group-size 8 --max-steps "${RL_STEPS:-64}" --init-adapter "$DPO_OUT_DIR" --prompts-jsonl "$RL_PROMPTS_JSONL" --output-dir "$RLVR_OUT_DIR"

echo "=== [2/5] DISPOSABLE BF16, ADAPTER RELOAD AND ROLLOUT TEST ==="
python3 -u pipeline/v4_host_smoke.py "$DATA_DIR" "$RL_PROMPTS_JSONL" "${LORA_R:-64}" "${LORA_ALPHA:-128}" \
  | python3 -u pipeline/v4_smoke_relay.py log "$WORKSPACE/exports/v4_host_smoke.log"
if [[ "${1:-}" == "--smoke-only" ]]; then exit 0; fi
echo "=== [3/5] SUPERVISED TRAINING ==="
python3 -u sft.py --data-dir "$DATA_DIR" \
  --distinct-tail "$SFT_CORE" --unified-jsonl "${SFT_TRAIN_JSONL}" \
  --image-root "${DATA_DIR}/vlm_images" \
  --verifier-dir "${VERIFIER_DIR}" \
  --output-dir "${SFT_OUT_DIR}" \
  --lora-r "${LORA_R:-64}" \
  --lora-alpha "${LORA_ALPHA:-128}" \
  --epochs "${EPOCHS:-1.5}" \
  --lr "${LR:-2.5e-5}" \
  --gdn-lr-mult 1.0 \
  --grad-accum 16 \
  --weight-decay 0.05 \
  --auditor-pass-weight 1.35 \
  --multiturn-weight 1.0 \
  --max-seq-len 24576 \
  --save-eval-checkpoints \
  2>&1 | tee "${SFT_OUT_DIR}.log"

python3 - "$SFT_OUT_DIR" <<'CHECK'
import json,sys,pathlib,math
r=json.loads((pathlib.Path(sys.argv[1])/'SFT_RECEIPT.json').read_text())
if (r['selection_rows'],r['density_adjusted_rows'])!=(424,0) or r["batch_conflicts"]["after"]: raise RuntimeError('SFT diversity profile not applied')
layout=r['batch_conflicts']
if layout['core_rows']!=5215 or layout['before'] or layout['tail_outside_core'] or layout['tail_edges']: raise RuntimeError('Unexpected repeated SFT neighbors')
if not all(math.isfinite(r[k]) for k in ('init_val_loss','best_val_loss')): raise RuntimeError('Invalid SFT losses')
if r['skipped_rows'] or r['best_val_loss']>=r['init_val_loss']: raise RuntimeError('No validated SFT gain')
CHECK
echo "=== [4/5] STAGE 2: OFFLINE COMPILER-GROUNDED DPO + NLL ANCHOR (1,881 PAIRS) ==="
python3 -u dpo_train_v4.py \
  --sft-adapter "${SFT_OUT_DIR}" \
  --dpo-jsonl "${DPO_TRAIN_JSONL}" \
  --output-dir "${DPO_OUT_DIR}" \
  --beta 0.1 \
  --anchor-nll-weight 0.10 \
  --lr "${DPO_LR:-1.5e-5}" \
  --grad-accum 16 \
  --epochs 1.0 \
  --max-seq-len 20480 \
  2>&1 | tee "${DPO_OUT_DIR}.log"

python3 - "$DPO_OUT_DIR" "$DPO_TRAIN_JSONL" <<'CHECK'
import hashlib,json,sys,pathlib,math
data=pathlib.Path(sys.argv[2]).read_bytes()
steps=math.ceil(len(data.splitlines())/16)
r=json.loads((pathlib.Path(sys.argv[1])/'DPO_V4_RECEIPT.json').read_text())
panels=r['intermediate_probes']
if ([p['step'] for p in panels]!=list(range(8,steps+1,8)) or len(r['sft_probe']['ids'])!=24
    or any(p['ids']!=r['sft_probe']['ids'] for p in panels+[r['dpo_probe']])
    or r['batch_conflicts']['after'] or r['density_adjusted_pairs']!=0 or r['steps_completed']!=steps or r['dpo_sha256']!=hashlib.sha256(data).hexdigest() or r['skipped_overlong']
    or any(not math.isfinite(p['mean_nll']) for p in panels+[r['sft_probe'],r['dpo_probe']])
    or r['dpo_probe']['mean_nll']>r['sft_probe']['mean_nll']):
    raise RuntimeError('Review DPO progress and validation before RL')
CHECK
echo "=== [5/5] STAGE 3: DENSE 6-TRACK LIVE-COMPILER DAPO / GRPO V3 ==="
python3 -u rlvr_grpo_v3.py \
  --data-dir "$DATA_DIR" \
  --init-adapter "${DPO_OUT_DIR}" \
  --prompts-jsonl "${RL_PROMPTS_JSONL}" \
  --output-dir "${RLVR_OUT_DIR}" \
  --group-size 8 \
  --max-steps "${RL_STEPS:-64}" \
  --save-every 8 \
  --lr "${RL_LR:-2.5e-6}" \
  --eps-low 0.20 \
  --eps-high 0.28 \
  --kl-beta 0.04 \
  --max-kl-ema 0.012 \
  2>&1 | python3 -u pipeline/v4_smoke_relay.py log "${RLVR_OUT_DIR}.log"

sync
echo "=== SAKAE MINI V4 APEX 3-STAGE PIPELINE COMPLETE ==="
