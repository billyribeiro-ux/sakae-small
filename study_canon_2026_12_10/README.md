# Sakae Clean v1 — Canonical Dec 10, 2026 Study Library

Every study project and surgical-fix receipt in this directory was compiled and verified live on **December 10, 2026** against the locked toolchains in `SAKAE_LOCK_2026_12_10.json`:
- **Node.js `v26.15.0` (LTS Lithium)**, **`pnpm@12.28.0`**, **`vite-plus@1.10.0` (`vp`, bundling `vite@8.4.2`, `vitest@5.1.2`, `oxlint@1.97.0`, `oxfmt@0.82.0`, `tsrs@7.1.0-rc.1`)**, **`typescript@7.1.1-rc`**, **`svelte@5.60.2`**, **`@sveltejs/kit@3.5.2`**
- **`rustc 1.100.1`** (Edition 2024), **`axum@0.8.9`**, **`tokio@1.54.1`**, **`tower-http@0.7.1`**, **`sqlx@0.9.1`**, **`tonic@0.14.10` + `tonic-prost`**, **`reqwest@0.13.5`**, **`jsonwebtoken@12.0.0`**, **`argon2@0.6.0`**, **`jiff@1.1.1`** (zero `chrono`), **`garde@0.23.0`**, **`ts-rs@12.0.1`**

## Inspectable Canonical Projects & Pillars
1. `rust_2024_canon/` — Real Rust 1.100.1 Edition 2024 crate passing `cargo clippy --all-targets -- -D warnings` (with `#![deny(clippy::unwrap_used, clippy::expect_used, clippy::panic)]`) and `cargo test` (6/6 passed).
2. `web_sveltekit35_canon/` — Real SvelteKit 3.5.2 + Svelte 5.60.2 + TypeScript 7.1.1-rc + Vite+ 1.10.0 (`import { defineConfig } from "vite-plus"`) app passing `pnpm exec svelte-kit sync`, `vp check` (all files formatted, 0 warnings / 0 lint errors), `pnpm exec tsc --noEmit`, `vp test run` (3/3 concurrent passed), and `vp build`.
3. `platform_canon/` — Verified Cloudflare Workers `@sveltejs/adapter-cloudflare@10.0.0` (`cloudflare.config.ts` verified under `tsc@7.1.1-rc --strict` + `cloudflare:workers`), `tauri@2.13.0`, `wasm-bindgen@0.2.130`, `wgpu@31.0.1`, and explicit version request policy.
4. `pillar_1_audit/audit_calibration_samples.json` — Balanced `PASS` / `FAIL` / `ESCALATE` 5-key JSON audits validated by `grade_benchmarks.validate_auditor_response`.
5. `pillar_2_surgical_fixes/real_compiler_surgical_receipts.json` — 8 real pre-seeded broken -> verbatim stderr -> surgical `edit_file` -> `exit_code: 0` receipts (4 Rust + 4 SvelteKit 3.5.2 / TS 7.1.1-rc / Vite+).
6. `pillar_3_stress_testing/stress_testing_samples.json` — `#[tokio::test]` + `tower::ServiceExt::oneshot`, `vp test run` (`vite-plus/test` `describe.concurrent`), and headless CDP `verify_browser` viewport audits.
7. `pillar_4_ship_hardening/hardening_and_honesty_samples.json` — Non-root multi-stage Dockerfiles, Cloudflare adapter 10, clippy & Vite+/TS7 hardening, and `tools=None` post-tool honesty.
8. `pillar_5_clean_greenfield/greenfield_and_direct_codegen_samples.json` — Full greenfield builds, concise direct Svelte 5.60 / Rust Axum 0.8 codegen, and explicit version honoring.
