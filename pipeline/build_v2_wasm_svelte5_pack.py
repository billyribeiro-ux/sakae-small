#!/usr/bin/env python3
"""Build 12 live `wasm32-unknown-unknown` + `svelte@5.61.0` (0-error, 0-warning) + `tsc@7.1.1-rc`
verified Rust/WASM + Svelte 5 rows for `sakae-small v2` (`data/v2_staging/v2_wasm_svelte5.jsonl`).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import rlvr_grpo

WASM_CANON = Path("/tmp/sakae_v19_wasm_canon")
VERIFIER_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
OUT_PATH = REPO_ROOT / "data/v2_staging/v2_wasm_svelte5.jsonl"

KERNELS: list[tuple[str, str, str, str, str]] = [
    (
        "v2_wasm_01_sepia_canvas",
        "think",
        "sepia tone RGBA image filter",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct SepiaFilter {
    intensity: f32,
}

#[wasm_bindgen]
impl SepiaFilter {
    #[wasm_bindgen(constructor)]
    pub fn new(intensity: f32) -> Self {
        Self { intensity: intensity.clamp(0.0, 1.0) }
    }

    pub fn set_intensity(&mut self, intensity: f32) {
        self.intensity = intensity.clamp(0.0, 1.0);
    }

    pub fn apply(&self, pixels: &mut [u8]) {
        let t = self.intensity;
        for px in pixels.chunks_exact_mut(4) {
            let r = f32::from(px[0]);
            let g = f32::from(px[1]);
            let b = f32::from(px[2]);
            let sr = (0.393 * r + 0.769 * g + 0.189 * b).min(255.0);
            let sg = (0.349 * r + 0.686 * g + 0.168 * b).min(255.0);
            let sb = (0.272 * r + 0.534 * g + 0.131 * b).min(255.0);
            px[0] = (r + (sr - r) * t).clamp(0.0, 255.0) as u8;
            px[1] = (g + (sg - g) * t).clamp(0.0, 255.0) as u8;
            px[2] = (b + (sb - b) * t).clamp(0.0, 255.0) as u8;
        }
    }
}
""",
        "Sepia intensity",
    ),
    (
        "v2_wasm_02_invert_contrast",
        "instruct",
        "contrast and color-inversion RGBA filter",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct ContrastInverter {
    contrast: f32,
    invert: bool,
}

#[wasm_bindgen]
impl ContrastInverter {
    #[wasm_bindgen(constructor)]
    pub fn new(contrast: f32, invert: bool) -> Self {
        Self { contrast: contrast.clamp(0.1, 3.0), invert }
    }

    pub fn set_contrast(&mut self, contrast: f32) {
        self.contrast = contrast.clamp(0.1, 3.0);
    }

    pub fn process(&self, rgba: &mut [u8]) {
        for px in rgba.chunks_exact_mut(4) {
            for ch in &mut px[0..3] {
                let centered = (f32::from(*ch) - 128.0) * self.contrast + 128.0;
                let mut v = centered.clamp(0.0, 255.0) as u8;
                if self.invert {
                    v = 255 - v;
                }
                *ch = v;
            }
        }
    }
}
""",
        "Contrast factor",
    ),
    (
        "v2_wasm_03_box_blur_buffer",
        "think",
        "stateful RGBA box-blur buffer processor",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct BlurBuffer {
    width: usize,
    height: usize,
    scratch: Vec<u8>,
}

#[wasm_bindgen]
impl BlurBuffer {
    #[wasm_bindgen(constructor)]
    pub fn new(width: usize, height: usize) -> Result<BlurBuffer, JsValue> {
        let len = width
            .checked_mul(height)
            .and_then(|n| n.checked_mul(4))
            .ok_or_else(|| JsValue::from_str("dimensions overflow"))?;
        Ok(Self { width, height, scratch: vec![0u8; len] })
    }

    pub fn blur_horizontal(&mut self, rgba: &mut [u8]) -> Result<(), JsValue> {
        if rgba.len() != self.scratch.len() {
            return Err(JsValue::from_str("buffer size mismatch"));
        }
        self.scratch.copy_from_slice(rgba);
        for y in 0..self.height {
            for x in 0..self.width {
                let x0 = x.saturating_sub(1);
                let x2 = (x + 1).min(self.width.saturating_sub(1));
                let dst = (y * self.width + x) * 4;
                for c in 0..3 {
                    let sum = u16::from(self.scratch[(y * self.width + x0) * 4 + c])
                        + u16::from(self.scratch[dst + c])
                        + u16::from(self.scratch[(y * self.width + x2) * 4 + c]);
                    rgba[dst + c] = (sum / 3) as u8;
                }
            }
        }
        Ok(())
    }
}
""",
        "Blur passes",
    ),
    (
        "v2_wasm_04_game_of_life_grid",
        "think",
        "Conway Game of Life cellular automaton RGBA renderer",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct LifeGrid {
    width: usize,
    height: usize,
    cells: Vec<u8>,
    next: Vec<u8>,
}

#[wasm_bindgen]
impl LifeGrid {
    #[wasm_bindgen(constructor)]
    pub fn new(width: usize, height: usize) -> Self {
        let size = width.saturating_mul(height);
        let mut cells = vec![0u8; size];
        for (i, c) in cells.iter_mut().enumerate() {
            if (i % 7 == 0) || (i % 11 == 0) {
                *c = 1;
            }
        }
        Self { width, height, cells, next: vec![0u8; size] }
    }

    pub fn step(&mut self) {
        if self.width == 0 || self.height == 0 {
            return;
        }
        for y in 0..self.height {
            for x in 0..self.width {
                let mut neighbors = 0u8;
                for dy in [self.height - 1, 0, 1] {
                    for dx in [self.width - 1, 0, 1] {
                        if dx == 0 && dy == 0 {
                            continue;
                        }
                        let nx = (x + dx) % self.width;
                        let ny = (y + dy) % self.height;
                        neighbors += self.cells[ny * self.width + nx];
                    }
                }
                let idx = y * self.width + x;
                self.next[idx] = match (self.cells[idx], neighbors) {
                    (1, 2 | 3) | (0, 3) => 1,
                    _ => 0,
                };
            }
        }
        std::mem::swap(&mut self.cells, &mut self.next);
    }

    pub fn render_rgba(&self, out: &mut [u8]) {
        for (i, &alive) in self.cells.iter().enumerate() {
            let off = i * 4;
            if off + 3 >= out.len() {
                break;
            }
            let v = if alive == 1 { 240 } else { 18 };
            out[off] = v;
            out[off + 1] = v;
            out[off + 2] = if alive == 1 { 255 } else { 26 };
            out[off + 3] = 255;
        }
    }
}
""",
        "Simulation speed",
    ),
    (
        "v2_wasm_05_refcell_palette_mapper",
        "think",
        "RefCell-backed heat-map RGBA palette mapper",
        """#![forbid(unsafe_code)]

use std::cell::RefCell;
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct HeatmapMapper {
    gain: RefCell<f32>,
}

#[wasm_bindgen]
impl HeatmapMapper {
    #[wasm_bindgen(constructor)]
    pub fn new(gain: f32) -> Self {
        Self { gain: RefCell::new(gain.clamp(0.25, 4.0)) }
    }

    pub fn set_gain(&self, gain: f32) {
        *self.gain.borrow_mut() = gain.clamp(0.25, 4.0);
    }

    pub fn colorize(&self, values: &[f32], rgba: &mut [u8]) {
        let gain = *self.gain.borrow();
        for (i, &v) in values.iter().enumerate() {
            let off = i * 4;
            if off + 3 >= rgba.len() {
                break;
            }
            let n = (v * gain).clamp(0.0, 1.0);
            rgba[off] = (n * 255.0) as u8;
            rgba[off + 1] = ((1.0 - (n - 0.5).abs() * 2.0).max(0.0) * 255.0) as u8;
            rgba[off + 2] = ((1.0 - n) * 255.0) as u8;
            rgba[off + 3] = 255;
        }
    }
}
""",
        "Thermal gain",
    ),
    (
        "v2_wasm_06_histogram_equalizer",
        "instruct",
        "luma histogram counter and brightness equalizer",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn compute_luma_histogram(rgba: &[u8]) -> Vec<u32> {
    let mut bins = vec![0u32; 256];
    for px in rgba.chunks_exact(4) {
        let luma = ((u16::from(px[0]) * 77 + u16::from(px[1]) * 150 + u16::from(px[2]) * 29) >> 8) as usize;
        bins[luma.min(255)] = bins[luma.min(255)].saturating_add(1);
    }
    bins
}

#[wasm_bindgen]
pub fn adjust_brightness(rgba: &mut [u8], delta: i16) {
    for px in rgba.chunks_exact_mut(4) {
        for ch in &mut px[0..3] {
            let next = (i16::from(*ch) + delta).clamp(0, 255);
            *ch = next as u8;
        }
    }
}
""",
        "Brightness delta",
    ),
    (
        "v2_wasm_07_white_balance_kelvin",
        "think",
        "color-temperature white-balance RGBA adjuster",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct WhiteBalance {
    warmth: f32,
    tint: f32,
}

#[wasm_bindgen]
impl WhiteBalance {
    #[wasm_bindgen(constructor)]
    pub fn new(warmth: f32, tint: f32) -> Self {
        Self { warmth: warmth.clamp(-1.0, 1.0), tint: tint.clamp(-1.0, 1.0) }
    }

    pub fn update(&mut self, warmth: f32, tint: f32) {
        self.warmth = warmth.clamp(-1.0, 1.0);
        self.tint = tint.clamp(-1.0, 1.0);
    }

    pub fn apply(&self, rgba: &mut [u8]) {
        let r_gain = 1.0 + self.warmth * 0.25;
        let g_gain = 1.0 + self.tint * 0.15;
        let b_gain = 1.0 - self.warmth * 0.25;
        for px in rgba.chunks_exact_mut(4) {
            px[0] = (f32::from(px[0]) * r_gain).clamp(0.0, 255.0) as u8;
            px[1] = (f32::from(px[1]) * g_gain).clamp(0.0, 255.0) as u8;
            px[2] = (f32::from(px[2]) * b_gain).clamp(0.0, 255.0) as u8;
        }
    }
}
""",
        "Color warmth",
    ),
    (
        "v2_wasm_08_particle_integrator",
        "think",
        "2D spring-damped particle integrator",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct ParticleField {
    positions: Vec<f32>,
    velocities: Vec<f32>,
    damping: f32,
}

#[wasm_bindgen]
impl ParticleField {
    #[wasm_bindgen(constructor)]
    pub fn new(count: usize, damping: f32) -> Self {
        let mut positions = Vec::with_capacity(count * 2);
        let velocities = vec![0.0; count * 2];
        for i in 0..count {
            let t = i as f32 * 0.37;
            positions.push(t.cos() * 80.0 + 160.0);
            positions.push(t.sin() * 60.0 + 100.0);
        }
        Self { positions, velocities, damping: damping.clamp(0.8, 0.999) }
    }

    pub fn step(&mut self, target_x: f32, target_y: f32, dt: f32) {
        let dt = dt.clamp(0.001, 0.05);
        for i in (0..self.positions.len()).step_by(2) {
            let dx = target_x - self.positions[i];
            let dy = target_y - self.positions[i + 1];
            self.velocities[i] = (self.velocities[i] + dx * 2.0 * dt) * self.damping;
            self.velocities[i + 1] = (self.velocities[i + 1] + dy * 2.0 * dt) * self.damping;
            self.positions[i] += self.velocities[i] * dt;
            self.positions[i + 1] += self.velocities[i + 1] * dt;
        }
    }

    pub fn snapshot(&self) -> Vec<f32> {
        self.positions.clone()
    }
}
""",
        "Spring damping",
    ),
    (
        "v2_wasm_09_chromatic_shift",
        "instruct",
        "horizontal RGB chromatic aberration shift kernel",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn apply_chromatic_shift(src: &[u8], dst: &mut [u8], width: usize, height: usize, offset: usize) -> Result<(), JsValue> {
    let expected = width
        .checked_mul(height)
        .and_then(|n| n.checked_mul(4))
        .ok_or_else(|| JsValue::from_str("dimension overflow"))?;
    if src.len() != expected || dst.len() != expected {
        return Err(JsValue::from_str("buffer length mismatch"));
    }
    for y in 0..height {
        for x in 0..width {
            let xr = (x + offset).min(width.saturating_sub(1));
            let xb = x.saturating_sub(offset);
            let out_i = (y * width + x) * 4;
            dst[out_i] = src[(y * width + xr) * 4];
            dst[out_i + 1] = src[out_i + 1];
            dst[out_i + 2] = src[(y * width + xb) * 4 + 2];
            dst[out_i + 3] = src[out_i + 3];
        }
    }
    Ok(())
}
""",
        "Shift offset",
    ),
    (
        "v2_wasm_10_bezier_tessellator",
        "think",
        "cubic Bezier curve tessellator for 2D canvas paths",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn tessellate_cubic_bezier(
    p0x: f32, p0y: f32,
    p1x: f32, p1y: f32,
    p2x: f32, p2y: f32,
    p3x: f32, p3y: f32,
    segments: usize,
) -> Vec<f32> {
    let n = segments.clamp(2, 512);
    let mut pts = Vec::with_capacity((n + 1) * 2);
    for i in 0..=n {
        let t = i as f32 / n as f32;
        let u = 1.0 - t;
        let x = u * u * u * p0x + 3.0 * u * u * t * p1x + 3.0 * u * t * t * p2x + t * t * t * p3x;
        let y = u * u * u * p0y + 3.0 * u * u * t * p1y + 3.0 * u * t * t * p2y + t * t * t * p3y;
        pts.push(x);
        pts.push(y);
    }
    pts
}
""",
        "Curve segments",
    ),
    (
        "v2_wasm_11_audio_peak_meter",
        "instruct",
        "PCM audio RMS and peak-level analyzer",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub struct PeakMeter {
    smoothing: f32,
    envelope: f32,
}

#[wasm_bindgen]
impl PeakMeter {
    #[wasm_bindgen(constructor)]
    pub fn new(smoothing: f32) -> Self {
        Self { smoothing: smoothing.clamp(0.05, 0.99), envelope: 0.0 }
    }

    pub fn analyze(&mut self, samples: &[f32]) -> f32 {
        if samples.is_empty() {
            return self.envelope;
        }
        let sum_sq: f32 = samples.iter().map(|s| s * s).sum();
        let rms = (sum_sq / samples.len() as f32).sqrt();
        self.envelope = self.envelope * self.smoothing + rms * (1.0 - self.smoothing);
        self.envelope
    }
}
""",
        "Meter smoothing",
    ),
    (
        "v2_wasm_12_vignette_mask",
        "think",
        "radial vignette RGBA canvas filter",
        """#![forbid(unsafe_code)]

use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn apply_vignette(rgba: &mut [u8], width: usize, height: usize, strength: f32) -> Result<(), JsValue> {
    let expected = width
        .checked_mul(height)
        .and_then(|n| n.checked_mul(4))
        .ok_or_else(|| JsValue::from_str("dimension overflow"))?;
    if rgba.len() != expected || width == 0 || height == 0 {
        return Err(JsValue::from_str("invalid buffer or dimensions"));
    }
    let s = strength.clamp(0.0, 1.0);
    let cx = width as f32 * 0.5;
    let cy = height as f32 * 0.5;
    let max_d = (cx * cx + cy * cy).sqrt().max(1.0);
    for y in 0..height {
        for x in 0..width {
            let dx = x as f32 - cx;
            let dy = y as f32 - cy;
            let norm = (dx * dx + dy * dy).sqrt() / max_d;
            let factor = (1.0 - norm * norm * s).clamp(0.0, 1.0);
            let off = (y * width + x) * 4;
            rgba[off] = (f32::from(rgba[off]) * factor) as u8;
            rgba[off + 1] = (f32::from(rgba[off + 1]) * factor) as u8;
            rgba[off + 2] = (f32::from(rgba[off + 2]) * factor) as u8;
        }
    }
    Ok(())
}
""",
        "Vignette strength",
    ),
]


def make_svelte_canvas(label: str, idx: int) -> str:
    return f"""<script lang="ts">
  interface Props {{
    initialLevel?: number;
    width?: number;
    height?: number;
  }}

  let {{ initialLevel = 0.6, width = 320, height = 180 }}: Props = $props();

  let overrideLevel = $state<number | null>(null);
  const level = $derived(overrideLevel ?? initialLevel);
  let paused = $state(false);
  let canvasEl = $state<HTMLCanvasElement | null>(null);

  $effect(() => {{
    if (!canvasEl) return;
    const ctx = canvasEl.getContext('2d');
    if (!ctx) return;

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let rafId = 0;
    let phase = 0;

    const renderFrame = () => {{
      ctx.clearRect(0, 0, width, height);
      ctx.fillStyle = 'oklch(0.16 0.02 250)';
      ctx.fillRect(0, 0, width, height);

      const bars = 24;
      const barW = width / bars;
      for (let i = 0; i < bars; i += 1) {{
        const h = (0.2 + 0.7 * level * (0.5 + 0.5 * Math.sin(phase + i * 0.45 + {idx}))) * height;
        ctx.fillStyle = 'oklch(0.72 0.16 210)';
        ctx.fillRect(i * barW + 2, height - h, barW - 4, h);
      }}

      if (!paused && !reducedMotion) {{
        phase += 0.04;
        rafId = requestAnimationFrame(renderFrame);
      }}
    }};

    renderFrame();
    return () => {{
      if (rafId) cancelAnimationFrame(rafId);
    }};
  }});
</script>

<section class="panel" aria-label="{label} preview">
  <canvas bind:this={{canvasEl}} {{width}} {{height}} aria-label="{label} output canvas"></canvas>
  <div class="controls">
    <label for="lvl-{idx}">{label}: {{level.toFixed(2)}}</label>
    <input
      id="lvl-{idx}"
      type="range"
      min="0"
      max="1"
      step="0.05"
      value={{level}}
      oninput={{(e) => (overrideLevel = Number(e.currentTarget.value))}}
    />
    <button type="button" onclick={{() => (paused = !paused)}}>
      {{paused ? 'Resume' : 'Pause'}}
    </button>
    <button type="button" onclick={{() => (overrideLevel = null)}}>Reset</button>
  </div>
</section>

<style>
  .panel {{
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(0.2 0.02 250);
    color: oklch(0.95 0.01 250);
  }}
  canvas {{
    width: 100%;
    height: auto;
    border-radius: 0.5rem;
  }}
  .controls {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.75rem;
  }}
  button {{
    min-height: 44px;
    padding: 0 1rem;
    border: 1px solid oklch(0.45 0.04 250);
    border-radius: 0.5rem;
    background: oklch(0.28 0.03 250);
    color: inherit;
    cursor: pointer;
  }}
</style>
"""


def main() -> int:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for idx, (pid, mode, desc, rs_code, label) in enumerate(KERNELS, start=1):
        ok_w, err_w = rlvr_grpo.check_wasm32_block(rs_code, WASM_CANON)
        if not ok_w:
            print(f"[FAIL-WASM] {pid}:\n{err_w}", file=sys.stderr)
            return 1
        sv_code = make_svelte_canvas(label, idx)
        sv_res = rlvr_grpo.compile_svelte5_blocks([sv_code], VERIFIER_DIR)
        if not sv_res or not sv_res[0].get("ok") or sv_res[0].get("warnings"):
            print(f"[FAIL-SVELTE] {pid}: {sv_res}", file=sys.stderr)
            return 1
        ts_errs = rlvr_grpo.check_typescript_blocks([sv_code], VERIFIER_DIR)
        if ts_errs:
            print(f"[FAIL-TS] {pid}: {ts_errs}", file=sys.stderr)
            return 1
        print(f"[PASS] {idx:2d}/{len(KERNELS)} {pid} (wasm32 + svelte5 0-warn + tsc)", flush=True)

        prompt = (
            f"Write a full-stack Rust Edition 2024 WASM (`wasm_bindgen`, `#![forbid(unsafe_code)]`) {desc} "
            "(```rust) paired with a Svelte 5.61 TypeScript `<canvas>` component (```svelte) using `$state`, "
            "`$derived`, `$effect`, `bind:this`, `getContext('2d')`, `prefers-reduced-motion`, and zero compiler "
            "or a11y warnings."
        )
        asst: dict[str, Any] = {
            "role": "assistant",
            "content": f"```rust\n{rs_code.strip()}\n```\n\n```svelte\n{sv_code.strip()}\n```",
        }
        if mode == "think":
            asst["reasoning_content"] = (
                "Keep WASM state directly owned inside the `#[wasm_bindgen]` struct with `&mut self` (or `RefCell` "
                "for interior mutability in single-threaded WASM — never mutate through `Arc<T>`). In Svelte 5.61, "
                "derive the effective level from `$props()` via `$derived` so `state_referenced_locally` never fires, "
                "and cancel `requestAnimationFrame` in the `$effect` cleanup."
            )
        rows.append({
            "id": pid,
            "pool": "v2_wasm_svelte5",
            "domain": "core_stack",
            "mode": mode,
            "messages": [{"role": "user", "content": prompt}, asst],
        })

    with OUT_PATH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"\n[v2-wasm] WROTE {len(rows)} live wasm32+svelte5 verified rows -> {OUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
