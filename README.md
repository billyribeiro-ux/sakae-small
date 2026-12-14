# Sakae Small (9B VLM)

Clean, minimal, verifiable post-training & MLX 6-bit export pipeline for **Sakae Small** on pinned `Qwen/Qwen3.5-9B@c202236235762e1c871ad0ccb60c8ee5ba337b9a` and `SAKAE_LOCK_2026_12_14.json` (`svelte@5.61.0`, `@sveltejs/kit@3.5.3`, `typescript@7.1.1-rc`, `vite@8.4.3`, `tokio@1.54.2`, `axum@0.8.9`, `sqlx@0.9.1`, `jiff@1.1.1`, `tauri@2.13.1`).

## Pipeline (3 scripts)

1. **`sft.py`** — All-linear LoRA SFT (`r=16, lora_alpha=32, use_rslora=False`) targeting all **248** language-model linear layers (24 Gated DeltaNet `linear_attn` × 5 + 8 full `self_attn` × 4 + 32 MLP × 3 = 248 modules / 496 tensors), with the 333-tensor vision tower and MTP head frozen (`0` visual LoRA tensors, `0` MTP LoRA tensors).
2. **`rlvr_grpo.py`** — Online compiler-in-the-loop GRPO rewarding live rollouts with real `svelte@5.61.0` compilation (`0` errors, `0` warnings), zero React/Tailwind/Svelte-4/banned-CLI/legacy-SvelteKit leaks, Rust 2024 rules, Ship Auditor JSON schema, and `<think>`/tool-call discipline with exact KL to the frozen SFT adapter (`sft_ref`).
3. **`export_mlx6.py`** — Converts PEFT LoRA → MLX LoRA, fuses all 248 modules in BF16, quantizes LM to 6-bit affine (`bits=6, group_size=64`), enforces BF16-vs-Q6 KL parity (`mean_kl <= 0.015`, `max_kl <= 0.50`), preserves `333/333` frozen BF16 `vision_tower.*` tensors and `29/29` quantized `language_model.mtp.*` tensors, and emits `EXPORT_RECEIPT.json`.

## Verified Assets

- `SAKAE_LOCK_2026_12_14.json` — pinned toolchain & policy lock.
- `data/sakae_clean_v10/` — verified SFT (`1,891` train / `529` valid) & DivPO/RLVR (`783` train / `335` valid) datasets.
- `evals/` — real compiler & benchmark harness (`svelte5_3seed`, `holdout10`, `SAB70`, `truth5`, `tool_smoke`, `discovery_acp`, `greenfield_compile_probe`, `multistack_crate_probe`, `mlx_vlm_rgb`).
- `test_pipeline.py` — unit tests for `sft.py`, `rlvr_grpo.py`, and `export_mlx6.py`.

## Latest Hard-Evidence Run (`v12_all_linear`, 2026-12-14)

- **SFT** (`lr=5e-5`, 1.0 epoch, 136 steps, all 248 LM linear layers): `val_loss 0.8622 -> 0.6149`
- **RLVR-GRPO** (24 online steps, `G=4`, real `svelte@5.61.0` compiler): final KL `0.0050`, `0` policy leaks
- **MLX6 Export**: `248` LoRA modules fused, `333/333` frozen vision, `29/29` MTP, BF16-vs-Q6 KL `mean=0.012572`, `max=0.027953` (`PASSED`)
- **Real Evals (`mlx6_rlvr`)**:
  - `tool_smoke`: `4/4` | `discovery_acp`: `6/6` | `tool3`: `3/3`
  - `truth5_no_think`: `5/5 (t0)`, `5/5 (t1)` | `truth5_think`: `5/5 (t0)`, `5/5 (t1)`
  - `greenfield_compile`: `PASS` | `multistack_crate_probe`: `PASS` | `mlx_vlm_rgb`: `PASS`
  - `SAB70`: `json_parse=69/70 (98.57%)`, `blocker_tpr=0.90 (36/40)`, `fin_length=0/70`, `clean_pr_fpr=1.0` (needs calibration)
  - `svelte5_3seed`: `2/3` (`no_think_t0`), `3/3` (`think_t0`), `7/9` (`think_t1_3seed`) — gate `3/3, 3/3, >=8/9`
  - `holdout10`: `5/10` (`t0.3`), `4/10` (`t1.0`) — gate `>=8/10`
