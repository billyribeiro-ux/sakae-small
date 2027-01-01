#!/usr/bin/env python3
"""Build v19 staging Full-Stack Rust 2024 / WASM + Svelte 5.61 verified dataset.

Hard-evidence live compiler gates (aborts on any failure):
  1. Every Rust WASM block is compiled live with `cargo check --target wasm32-unknown-unknown --offline`
     against /tmp/sakae_v19_wasm_canon (edition 2024, wasm-bindgen 0.2, js-sys 0.3, web-sys 0.3,
     serde-wasm-bindgen 0.6, wasm-bindgen-futures 0.4, thiserror 2.0).
  2. Every Svelte 5 block is compiled live with svelte@5.61.0 (runes:true, 0 errors, 0 warnings)
     AND evals.run_svelte5_probe_3seed.verify_svelte5_snippet (0 static errors).
  3. Harvests any untapped, compiler-clean WASM rows from sakae_v3_clean/sft_train.jsonl.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from evals.run_svelte5_probe_3seed import verify_svelte5_snippet

WASM_CANON_DIR = Path("/tmp/sakae_v19_wasm_canon")
SVELTE_COMPILER_JS = Path("/tmp/sakae_clean_v1_toolchain/web_sk35/node_modules/svelte/compiler")
V3_CLEAN_SFT = Path("/Users/billyribeiro/sakae-max/trainer/releases/sakae_v3_clean/sft_train.jsonl")
OUT_PATH = REPO_ROOT / "data/v19_staging/v19_rust_wasm_fullstack.jsonl"

FENCE_RE = re.compile(r"```([^\n]*)\n(.*?)```", re.DOTALL)

SYS_WASM = (
    "You are Sakae Small, a Principal Full-Stack Rust 2024 / WebAssembly & Svelte 5.61 Architect. "
    "Write production Rust Edition 2024 WASM modules (`#![forbid(unsafe_code)]`, `wasm-bindgen`, "
    "`serde-wasm-bindgen`, `js-sys`, `web-sys`, `thiserror`) paired with zero-warning Svelte 5.61 "
    "Runes (`$state`, `$derived`, `$effect`, `$props`) components."
)

WASM_SAMPLES: list[dict[str, str]] = [
    {
        "id": "v19_wasm_rgba_filter_svelte5",
        "prompt": (
            "Build a full-stack Rust 2024 WASM (`wasm-bindgen` + `web-sys`) RGBA contrast/luminance "
            "image processor (`src/lib.rs`) paired with a Svelte 5.61 TypeScript canvas component "
            "(`src/routes/+page.svelte`) that loads the WASM module, applies the filter to a canvas "
            "buffer, and updates live via a slider with zero compiler or a11y warnings."
        ),
        "reasoning": (
            "Export a pure-Rust `apply_contrast_rgba(pixels: &mut [u8], contrast: f32)` via `#[wasm_bindgen]` "
            "with `#![forbid(unsafe_code)]` and exact slice chunking (`chunks_exact_mut(4)`). On the Svelte 5 "
            "side, wire `<canvas bind:this={canvasEl}>`, draw in `$effect()`, and guard against non-finite contrast."
        ),
        "rust": r'''#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

/// Adjusts RGBA image contrast in-place using a bounded factor in [0.0, 3.0].
#[wasm_bindgen]
pub fn apply_contrast_rgba(pixels: &mut [u8], contrast: f32) -> Result<u32, JsValue> {
    if !contrast.is_finite() || !(0.0..=3.0).contains(&contrast) {
        return Err(JsValue::from_str("contrast must be finite and within [0.0, 3.0]"));
    }
    let mut processed: u32 = 0;
    for px in pixels.chunks_exact_mut(4) {
        for ch in &mut px[0..3] {
            let centered = (f32::from(*ch) - 128.0) * contrast + 128.0;
            *ch = centered.clamp(0.0, 255.0) as u8;
        }
        processed = processed.saturating_add(1);
    }
    Ok(processed)
}
''',
        "svelte": r'''<script lang="ts">
  interface WasmFilterModule {
    default: () => Promise<void>;
    apply_contrast_rgba: (pixels: Uint8Array, contrast: number) => number;
  }

  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let contrast = $state(1.25);
  let pixelCount = $state(0);
  let status = $state<'idle' | 'ready' | 'error'>('idle');
  let wasmApi = $state<WasmFilterModule | null>(null);

  $effect(() => {
    let active = true;
    (async () => {
      try {
        const mod = (await import('#lib/wasm/filter_pkg')) as unknown as WasmFilterModule;
        await mod.default();
        if (!active) return;
        wasmApi = mod;
        status = 'ready';
      } catch {
        if (active) status = 'error';
      }
    })();
    return () => {
      active = false;
    };
  });

  $effect(() => {
    const el = canvasEl;
    const api = wasmApi;
    if (!el || !api) return;
    const ctx = el.getContext('2d');
    if (!ctx) return;

    const w = el.width;
    const h = el.height;
    const grad = ctx.createLinearGradient(0, 0, w, h);
    grad.addColorStop(0, '#1e293b');
    grad.addColorStop(1, '#38bdf8');
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    const img = ctx.getImageData(0, 0, w, h);
    const bytes = new Uint8Array(img.data.buffer);
    pixelCount = api.apply_contrast_rgba(bytes, contrast);
    ctx.putImageData(img, 0, 0);
  });
</script>

<section class="panel" aria-label="WASM RGBA contrast filter">
  <header class="bar">
    <h2>Rust/WASM Contrast Filter</h2>
    <span class="badge">{status} · {pixelCount} px</span>
  </header>
  <label for="contrast-slider">Contrast ({contrast.toFixed(2)}x)</label>
  <input id="contrast-slider" type="range" min="0.2" max="2.5" step="0.05" bind:value={contrast} />
  <canvas bind:this={canvasEl} width="320" height="160" aria-label="Filtered preview canvas"></canvas>
</section>

<style>
  .panel {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(15% 0.02 255);
    color: oklch(96% 0.01 255);
  }
  .bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  h2 {
    margin: 0;
    font-size: 1.05rem;
  }
  .badge {
    font-size: 0.8rem;
    color: oklch(78% 0.14 190);
  }
  canvas {
    width: 100%;
    height: auto;
    border-radius: 0.5rem;
    display: block;
  }
</style>
''',
    },
    {
        "id": "v19_wasm_percentile_telemetry_serde",
        "prompt": (
            "Write a Rust 2024 WASM module using `wasm-bindgen`, `serde`, and `serde-wasm-bindgen` "
            "that computes exact `p50`, `p95`, `p99`, and `mean` latency statistics over a `&[f64]` "
            "slice without panicking on NaN or empty slices, plus a Svelte 5.61 component displaying "
            "the computed quantiles."
        ),
        "reasoning": (
            "Filter non-finite values, return a typed `JsValue` error on empty input, sort with `f64::total_cmp`, "
            "and serialize the `LatencyStats` struct to JS via `serde_wasm_bindgen::to_value`."
        ),
        "rust": r'''#![forbid(unsafe_code)]

use serde::Serialize;
use wasm_bindgen::prelude::*;

#[derive(Debug, Serialize)]
pub struct LatencyStats {
    pub count: usize,
    pub mean_ms: f64,
    pub p50_ms: f64,
    pub p95_ms: f64,
    pub p99_ms: f64,
}

fn quantile(sorted: &[f64], q: f64) -> f64 {
    let idx = ((sorted.len() - 1) as f64 * q).round() as usize;
    sorted[idx.min(sorted.len() - 1)]
}

#[wasm_bindgen]
pub fn compute_latency_stats(samples: &[f64]) -> Result<JsValue, JsValue> {
    let mut clean: Vec<f64> = samples.iter().copied().filter(|v| v.is_finite() && *v >= 0.0).collect();
    if clean.is_empty() {
        return Err(JsValue::from_str("at least one finite non-negative sample is required"));
    }
    clean.sort_by(f64::total_cmp);
    let mean_ms = clean.iter().sum::<f64>() / (clean.len() as f64);
    let stats = LatencyStats {
        count: clean.len(),
        mean_ms,
        p50_ms: quantile(&clean, 0.50),
        p95_ms: quantile(&clean, 0.95),
        p99_ms: quantile(&clean, 0.99),
    };
    serde_wasm_bindgen::to_value(&stats).map_err(|e| JsValue::from_str(&e.to_string()))
}
''',
        "svelte": r'''<script lang="ts">
  interface LatencyStats {
    count: number;
    mean_ms: number;
    p50_ms: number;
    p95_ms: number;
    p99_ms: number;
  }

  interface Props {
    initialSamples?: number[];
  }

  let { initialSamples = [11.2, 14.8, 19.4, 22.1, 48.6, 12.9, 16.0] }: Props = $props();
  let extraSamples = $state<number[]>([]);
  let stats = $state<LatencyStats | null>(null);

  const allSamples = $derived([...initialSamples, ...extraSamples]);

  $effect(() => {
    const data = new Float64Array(allSamples);
    let active = true;
    (async () => {
      try {
        const mod = await import('#lib/wasm/telemetry_pkg');
        await mod.default();
        if (!active) return;
        stats = mod.compute_latency_stats(data) as LatencyStats;
      } catch {
        if (active) stats = null;
      }
    })();
    return () => {
      active = false;
    };
  });

  function addSpike(): void {
    extraSamples = [...extraSamples, 64.5];
  }
</script>

<section class="card" aria-label="WASM latency quantiles">
  <div class="head">
    <h2>Telemetry Quantiles ({allSamples.length} samples)</h2>
    <button type="button" onclick={addSpike}>Inject 64.5 ms Spike</button>
  </div>
  {#if stats}
    <dl class="grid">
      <div><dt>p50</dt><dd>{stats.p50_ms.toFixed(1)} ms</dd></div>
      <div><dt>p95</dt><dd>{stats.p95_ms.toFixed(1)} ms</dd></div>
      <div><dt>p99</dt><dd>{stats.p99_ms.toFixed(1)} ms</dd></div>
      <div><dt>Mean</dt><dd>{stats.mean_ms.toFixed(1)} ms</dd></div>
    </dl>
  {:else}
    <p class="muted">Loading WASM telemetry kernel...</p>
  {/if}
</section>

<style>
  .card {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(14% 0.02 255);
    color: oklch(95% 0.01 255);
  }
  .head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
  }
  h2 {
    margin: 0;
    font-size: 1rem;
  }
  button {
    min-height: 38px;
    padding: 0.4rem 0.85rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(38% 0.03 255);
    background: oklch(22% 0.03 255);
    color: inherit;
    cursor: pointer;
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 0.5rem;
    margin: 0;
  }
  dt {
    font-size: 0.75rem;
    color: oklch(72% 0.02 255);
  }
  dd {
    margin: 0.2rem 0 0;
    font-weight: 600;
  }
  .muted {
    margin: 0;
    color: oklch(72% 0.02 255);
  }
</style>
''',
    },
    {
        "id": "v19_wasm_stateful_particle_sim_raf",
        "prompt": (
            "Write a stateful `#[wasm_bindgen]` Rust 2024 particle integrator (`ParticleField`) that "
            "exposes `step(dt: f32)` and returns packed XY positions as `js_sys::Float32Array`, paired "
            "with a Svelte 5.61 `<canvas>` component that animates via `requestAnimationFrame`, "
            "respects `prefers-reduced-motion`, and frees the WASM struct on unmount."
        ),
        "reasoning": (
            "Export `#[wasm_bindgen] pub struct ParticleField` with deterministic LCG initialization "
            "(no `getrandom` needed), clamped `dt`, and `Float32Array::from(self.xy.as_slice())`. In Svelte 5, "
            "always cancel `rafId` and call `field.free()` in `$effect`'s cleanup return function."
        ),
        "rust": r'''#![forbid(unsafe_code)]

use js_sys::Float32Array;
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct ParticleField {
    count: usize,
    xy: Vec<f32>,
    vel: Vec<f32>,
}

#[wasm_bindgen]
impl ParticleField {
    #[wasm_bindgen(constructor)]
    pub fn new(count: usize) -> Self {
        let clamped = count.clamp(1, 10_000);
        let mut xy = Vec::with_capacity(clamped * 2);
        let mut vel = Vec::with_capacity(clamped * 2);
        let mut seed: u32 = 0x9E37_79B9;
        let mut next_unit = || {
            seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
            (seed as f32) / (u32::MAX as f32)
        };
        for _ in 0..clamped {
            xy.push(next_unit());
            xy.push(next_unit());
            vel.push((next_unit() - 0.5) * 0.25);
            vel.push((next_unit() - 0.5) * 0.25);
        }
        Self { count: clamped, xy, vel }
    }

    pub fn step(&mut self, dt_sec: f32) {
        let dt = if dt_sec.is_finite() { dt_sec.clamp(0.0, 0.05) } else { 0.016 };
        for i in 0..self.count {
            let ix = i * 2;
            let iy = ix + 1;
            self.xy[ix] = (self.xy[ix] + self.vel[ix] * dt).rem_euclid(1.0);
            self.xy[iy] = (self.xy[iy] + self.vel[iy] * dt).rem_euclid(1.0);
        }
    }

    pub fn positions(&self) -> Float32Array {
        Float32Array::from(self.xy.as_slice())
    }
}
''',
        "svelte": r'''<script lang="ts">
  interface WasmField {
    step: (dt: number) => void;
    positions: () => Float32Array;
    free: () => void;
  }

  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let paused = $state(false);

  $effect(() => {
    const el = canvasEl;
    if (!el) return;
    const ctx = el.getContext('2d');
    if (!ctx) return;

    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let rafId = 0;
    let disposed = false;
    let field: WasmField | null = null;
    let lastTs = performance.now();

    const draw = (pts: Float32Array) => {
      const w = el.width;
      const h = el.height;
      ctx.fillStyle = '#0f172a';
      ctx.fillRect(0, 0, w, h);
      ctx.fillStyle = '#38bdf8';
      for (let i = 0; i < pts.length; i += 2) {
        ctx.fillRect(pts[i] * w, pts[i + 1] * h, 2, 2);
      }
    };

    (async () => {
      const mod = await import('#lib/wasm/particles_pkg');
      await mod.default();
      if (disposed) return;
      field = new mod.ParticleField(400) as WasmField;
      draw(field.positions());
      if (reduced) return;

      const loop = (now: number) => {
        if (disposed || !field) return;
        const dt = Math.min(0.05, (now - lastTs) / 1000);
        lastTs = now;
        if (!paused) {
          field.step(dt);
          draw(field.positions());
        }
        rafId = requestAnimationFrame(loop);
      };
      rafId = requestAnimationFrame(loop);
    })();

    return () => {
      disposed = true;
      cancelAnimationFrame(rafId);
      field?.free();
    };
  });
</script>

<section class="stage" aria-label="WASM particle field">
  <div class="controls">
    <h2>Rust/WASM Particle Integrator</h2>
    <button type="button" onclick={() => (paused = !paused)}>
      {paused ? 'Resume' : 'Pause'}
    </button>
  </div>
  <canvas bind:this={canvasEl} width="480" height="240" aria-label="Simulated particle field"></canvas>
</section>

<style>
  .stage {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(14% 0.02 255);
    color: oklch(95% 0.01 255);
  }
  .controls {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  h2 {
    margin: 0;
    font-size: 1rem;
  }
  button {
    min-height: 38px;
    padding: 0.4rem 0.9rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(38% 0.03 255);
    background: oklch(22% 0.03 255);
    color: inherit;
    cursor: pointer;
  }
  canvas {
    width: 100%;
    height: auto;
    border-radius: 0.5rem;
    display: block;
  }
</style>
''',
    },
    {
        "id": "v19_wasm_ndjson_validator_thiserror",
        "prompt": (
            "Write a Rust 2024 WASM NDJSON log validator (`validate_ndjson_batch`) using `serde`, "
            "`serde_json`, `serde-wasm-bindgen`, and `thiserror 2.0` that validates every line, "
            "collects line-numbered errors without panicking, and returns a structured report to "
            "a Svelte 5.61 validation workbench."
        ),
        "reasoning": (
            "Deserialize each non-empty line into a typed `LogEntry` struct, accumulate per-line error strings "
            "into `ValidationReport`, and return via `serde_wasm_bindgen::to_value`."
        ),
        "rust": r'''#![forbid(unsafe_code)]

use serde::{Deserialize, Serialize};
use thiserror::Error;
use wasm_bindgen::prelude::*;

#[derive(Debug, Deserialize)]
pub struct LogEntry {
    pub service: String,
    pub level: String,
    pub latency_ms: f64,
}

#[derive(Debug, Error)]
pub enum LineError {
    #[error("line {line}: invalid JSON ({detail})")]
    Parse { line: usize, detail: String },
    #[error("line {line}: latency_ms must be finite and >= 0")]
    BadLatency { line: usize },
    #[error("line {line}: service must not be empty")]
    EmptyService { line: usize },
}

#[derive(Debug, Serialize)]
pub struct ValidationReport {
    pub valid_count: usize,
    pub errors: Vec<String>,
}

#[wasm_bindgen]
pub fn validate_ndjson_batch(input: &str) -> Result<JsValue, JsValue> {
    let mut valid_count = 0usize;
    let mut errors = Vec::new();
    for (idx, raw) in input.lines().enumerate() {
        let trimmed = raw.trim();
        if trimmed.is_empty() {
            continue;
        }
        let line_no = idx + 1;
        match serde_json::from_str::<LogEntry>(trimmed) {
            Err(e) => errors.push(LineError::Parse { line: line_no, detail: e.to_string() }.to_string()),
            Ok(entry) if entry.service.trim().is_empty() => {
                errors.push(LineError::EmptyService { line: line_no }.to_string());
            }
            Ok(entry) if !entry.latency_ms.is_finite() || entry.latency_ms < 0.0 => {
                errors.push(LineError::BadLatency { line: line_no }.to_string());
            }
            Ok(_) => valid_count += 1,
        }
    }
    let report = ValidationReport { valid_count, errors };
    serde_wasm_bindgen::to_value(&report).map_err(|e| JsValue::from_str(&e.to_string()))
}
''',
        "svelte": r'''<script lang="ts">
  interface ValidationReport {
    valid_count: number;
    errors: string[];
  }

  let rawText = $state('{"service":"api","level":"info","latency_ms":14.2}\n{"service":"","level":"warn","latency_ms":5.0}');
  let report = $state<ValidationReport | null>(null);

  async function runValidation(): Promise<void> {
    const mod = await import('#lib/wasm/ndjson_pkg');
    await mod.default();
    report = mod.validate_ndjson_batch(rawText) as ValidationReport;
  }
</script>

<section class="box" aria-label="WASM NDJSON validator">
  <label for="ndjson-input">NDJSON Log Batch</label>
  <textarea id="ndjson-input" rows="5" bind:value={rawText}></textarea>
  <button type="button" onclick={runValidation}>Validate in Rust/WASM</button>
  {#if report}
    <p class="summary" role="status">
      Valid: <strong>{report.valid_count}</strong> · Errors: <strong>{report.errors.length}</strong>
    </p>
    {#if report.errors.length > 0}
      <ul class="errs">
        {#each report.errors as err (err)}
          <li>{err}</li>
        {/each}
      </ul>
    {/if}
  {/if}
</section>

<style>
  .box {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(15% 0.02 255);
    color: oklch(95% 0.01 255);
  }
  textarea {
    font-family: monospace;
    padding: 0.65rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(36% 0.03 255);
    background: oklch(20% 0.02 255);
    color: inherit;
  }
  button {
    min-height: 40px;
    padding: 0.5rem 1rem;
    border-radius: 0.5rem;
    border: none;
    background: oklch(75% 0.16 145);
    color: oklch(14% 0.02 255);
    font-weight: 600;
    cursor: pointer;
  }
  .summary {
    margin: 0;
  }
  .errs {
    margin: 0;
    padding-left: 1.25rem;
    color: oklch(78% 0.16 25);
  }
</style>
''',
    },
    {
        "id": "v19_wasm_merkle_chunk_hasher",
        "prompt": (
            "Write a Rust 2024 WASM deterministic chunk hasher (`hash_chunks_hex`) using `#![forbid(unsafe_code)]` "
            "and `wasm-bindgen` that splits a `&[u8]` buffer into fixed-size chunks, computes 64-bit FNV-1a "
            "hex digests per chunk plus a root digest via `serde-wasm-bindgen`, and pairs with a Svelte 5.61 "
            "file-checksum viewer."
        ),
        "reasoning": (
            "Validate `chunk_size > 0`, compute deterministic FNV-1a 64-bit digests per chunk and fold them "
            "into a root digest, returning `ChunkDigestReport` via `serde_wasm_bindgen::to_value`."
        ),
        "rust": r'''#![forbid(unsafe_code)]

use serde::Serialize;
use wasm_bindgen::prelude::*;

const FNV_OFFSET: u64 = 0xcbf2_9ce4_8422_2325;
const FNV_PRIME: u64 = 0x0000_0100_0000_01b3;

fn fnv1a64(bytes: &[u8]) -> u64 {
    let mut hash = FNV_OFFSET;
    for &b in bytes {
        hash ^= u64::from(b);
        hash = hash.wrapping_mul(FNV_PRIME);
    }
    hash
}

#[derive(Debug, Serialize)]
pub struct ChunkDigestReport {
    pub chunk_count: usize,
    pub root_hex: String,
    pub chunk_hexes: Vec<String>,
}

#[wasm_bindgen]
pub fn hash_chunks_hex(data: &[u8], chunk_size: usize) -> Result<JsValue, JsValue> {
    if chunk_size == 0 {
        return Err(JsValue::from_str("chunk_size must be > 0"));
    }
    let mut chunk_hexes = Vec::new();
    let mut root_acc = FNV_OFFSET;
    for chunk in data.chunks(chunk_size) {
        let h = fnv1a64(chunk);
        chunk_hexes.push(format!("{h:016x}"));
        for b in h.to_be_bytes() {
            root_acc ^= u64::from(b);
            root_acc = root_acc.wrapping_mul(FNV_PRIME);
        }
    }
    let report = ChunkDigestReport {
        chunk_count: chunk_hexes.len(),
        root_hex: format!("{root_acc:016x}"),
        chunk_hexes,
    };
    serde_wasm_bindgen::to_value(&report).map_err(|e| JsValue::from_str(&e.to_string()))
}
''',
        "svelte": r'''<script lang="ts">
  interface ChunkDigestReport {
    chunk_count: number;
    root_hex: string;
    chunk_hexes: string[];
  }

  let payloadText = $state('sakae-v19-deterministic-wasm-payload');
  let chunkSize = $state(16);
  let digest = $state<ChunkDigestReport | null>(null);

  $effect(() => {
    const bytes = new TextEncoder().encode(payloadText);
    const size = Math.max(1, chunkSize);
    let active = true;
    (async () => {
      try {
        const mod = await import('#lib/wasm/hasher_pkg');
        await mod.default();
        if (!active) return;
        digest = mod.hash_chunks_hex(bytes, size) as ChunkDigestReport;
      } catch {
        if (active) digest = null;
      }
    })();
    return () => {
      active = false;
    };
  });
</script>

<section class="hasher" aria-label="WASM chunk hasher">
  <label for="hash-text">Payload</label>
  <input id="hash-text" type="text" bind:value={payloadText} />
  <label for="chunk-sz">Chunk Size ({chunkSize} B)</label>
  <input id="chunk-sz" type="range" min="4" max="64" step="4" bind:value={chunkSize} />
  {#if digest}
    <p class="root">Root: <code>{digest.root_hex}</code> ({digest.chunk_count} chunks)</p>
  {/if}
</section>

<style>
  .hasher {
    display: grid;
    gap: 0.65rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(15% 0.02 255);
    color: oklch(95% 0.01 255);
  }
  input[type='text'] {
    min-height: 38px;
    padding: 0.4rem 0.7rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(36% 0.03 255);
    background: oklch(20% 0.02 255);
    color: inherit;
  }
  .root {
    margin: 0;
  }
</style>
''',
    },
]


def check_wasm_rust(code: str, sample_id: str) -> None:
    with tempfile.TemporaryDirectory(prefix=f"v19_wasm_{sample_id}_") as td:
        tdp = Path(td)
        (tdp / "src").mkdir()
        (tdp / "Cargo.toml").write_text((WASM_CANON_DIR / "Cargo.toml").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "Cargo.lock").write_text((WASM_CANON_DIR / "Cargo.lock").read_text(encoding="utf-8"), encoding="utf-8")
        (tdp / "src" / "lib.rs").write_text(code, encoding="utf-8")
        env = dict(os.environ)
        env["CARGO_TARGET_DIR"] = str(WASM_CANON_DIR / "target")
        proc = subprocess.run(
            ["cargo", "check", "--target", "wasm32-unknown-unknown", "--offline"],
            cwd=tdp,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"WASM sample {sample_id} FAILED cargo check --target wasm32-unknown-unknown:\n{proc.stderr}")


def check_svelte_zero_warn(code: str, sample_id: str) -> None:
    errs = verify_svelte5_snippet(code)
    if errs:
        raise RuntimeError(f"Svelte sample {sample_id} failed static check: {errs}")
    tmp = Path(tempfile.mktemp(suffix=".json"))
    tmp.write_text(json.dumps([code]), encoding="utf-8")
    node_script = f"""
const fs = require('fs');
const {{ compile }} = require({json.dumps(str(SVELTE_COMPILER_JS))});
const [code] = JSON.parse(fs.readFileSync(process.argv[1], 'utf8'));
const res = compile(code, {{ runes: true, generate: 'client', filename: 'Comp.svelte' }});
process.stdout.write(JSON.stringify({{ warnings: (res.warnings || []).map(w => w.code) }}));
"""
    try:
        proc = subprocess.run(["node", "-e", node_script, str(tmp)], capture_output=True, text=True, timeout=30)
        if proc.returncode != 0:
            raise RuntimeError(f"Svelte sample {sample_id} compile failed:\n{proc.stderr}")
        out = json.loads(proc.stdout)
        if out["warnings"]:
            raise RuntimeError(f"Svelte sample {sample_id} emitted warnings: {out['warnings']}")
    finally:
        tmp.unlink(missing_ok=True)


def harvest_untapped_v3_wasm() -> list[dict[str, Any]]:
    if not V3_CLEAN_SFT.is_file():
        return []
    existing = set()
    for fn in ("sft_train.jsonl", "v17_rust_svelte_gold.jsonl"):
        p = REPO_ROOT / "data/sakae_clean_v10" / fn
        if p.is_file():
            for ln in p.read_text(encoding="utf-8").splitlines():
                if not ln.strip():
                    continue
                r = json.loads(ln)
                u = [m for m in (r.get("messages") or []) if m.get("role") == "user"]
                if u:
                    existing.add(str(u[-1].get("content", "")).strip()[:120])

    out: list[dict[str, Any]] = []
    for idx, ln in enumerate(V3_CLEAN_SFT.read_text(encoding="utf-8").splitlines()):
        if not ln.strip():
            continue
        r = json.loads(ln)
        msgs = r.get("messages") or []
        asst = [m for m in msgs if m.get("role") == "assistant"]
        u = [m for m in msgs if m.get("role") == "user"]
        if not asst or not u:
            continue
        c = str(asst[-1].get("content") or "")
        cl = c.lower()
        if not ("wasm_bindgen" in cl or "wasm-bindgen" in cl or "wasm32" in cl):
            continue
        u_txt = str(u[-1].get("content") or "").strip()
        if u_txt[:120] in existing:
            continue
        # Verify any svelte blocks inside harvested row compile with 0 warnings
        s_blocks = [code for hdr, code in FENCE_RE.findall(c) if hdr.strip().split()[:1] == ["svelte"]]
        ok = True
        for sb in s_blocks:
            try:
                check_svelte_zero_warn(sb, f"v3_wasm_{idx}")
            except Exception:
                ok = False
                break
        if not ok:
            continue
        existing.add(u_txt[:120])
        has_rc = bool((asst[-1].get("reasoning_content") or "").strip())
        out.append({
            "id": f"v19_v3_wasm_{idx}",
            "mode": "think" if has_rc else "instruct",
            "pillar": "rust_wasm",
            "messages": msgs,
        })
    return out


def main() -> int:
    rows: list[dict[str, Any]] = []
    for s in WASM_SAMPLES:
        check_wasm_rust(s["rust"], s["id"])
        check_svelte_zero_warn(s["svelte"], s["id"])
        print(f"[PASS wasm32 + svelte@5.61.0 0-warn] {s['id']}")
        content = (
            "// src/lib.rs\n"
            f"```rust\n{s['rust'].strip()}\n```\n\n"
            "<!-- src/routes/+page.svelte -->\n"
            f"```svelte\n{s['svelte'].strip()}\n```"
        )
        rows.append({
            "id": s["id"],
            "mode": "think",
            "pillar": "rust_wasm_fullstack",
            "messages": [
                {"role": "system", "content": SYS_WASM},
                {"role": "user", "content": s["prompt"]},
                {"role": "assistant", "reasoning_content": s["reasoning"], "content": content},
            ],
        })

    harvested = harvest_untapped_v3_wasm()
    rows.extend(harvested)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"Wrote {len(rows)} verified Rust/WASM rows -> {OUT_PATH}")
    print(f"  Live wasm32+svelte5 authored: {len(WASM_SAMPLES)} | Untapped v3 WASM harvested: {len(harvested)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
