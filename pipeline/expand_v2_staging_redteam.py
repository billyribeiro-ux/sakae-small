#!/usr/bin/env python3
"""Red-Team Remediation P1-2: Expand `data/v2_staging/` with live compiler-verified rows:
  1. +8 Svelte 5.61 `prefers-reduced-motion` + `<canvas>` rAF teardown + a11y rows
     -> appended idempotently to `data/v2_staging/v2_svelte5_interactive_a11y.jsonl`.
  2. +6 Rust 2024 `jsonwebtoken 12` (`Result`-returning `from_secret`) + `secrecy` + `axum 0.8`
     rows, all verified via real `cargo test --offline --lib`
     -> appended idempotently to `data/v2_staging/v2_rust2024_multicrate.jsonl`.
  3. +18 `SAB70_v2`-aligned Ship Auditor contrastive rows (6 subtle PASS, 6 FAIL, 6 ESCALATE:
     2 `crate_api_unknown`, 2 `multi_file_architecture`, 2 `non_monotonic_errors`), verified via
     `evals.grade_ship_auditor.validate_auditor_response` + strict zero overlap with `SAB70_v2`
     -> appended idempotently to `data/v2_staging/v2_ship_auditor_contrastive.jsonl`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import rlvr_grpo
from evals.grade_ship_auditor import validate_auditor_response

VERIFIER_DIR = Path("/tmp/sakae_clean_v1_toolchain/web_sk35")
RUST_CANON_DIR = REPO_ROOT / "study_canon_2026_12_10/rust_2024_canon"
SAB70_PATH = REPO_ROOT / "evals/benchmarks/ship_auditor_bench_v2_2026.jsonl"

SV_PATH = REPO_ROOT / "data/v2_staging/v2_svelte5_interactive_a11y.jsonl"
RS_PATH = REPO_ROOT / "data/v2_staging/v2_rust2024_multicrate.jsonl"
AUD_PATH = REPO_ROOT / "data/v2_staging/v2_ship_auditor_contrastive.jsonl"

SAB70_SYS_PROMPT = (
    "You are a Principal Full-Stack Systems & Frontend Architect auditing production code "
    "(Svelte 5.60 Runes, SvelteKit 3.5, TypeScript 7.1.1-rc, Vite+ 1.10.0, Drizzle 0.45 + postgres@4 timestamptz, "
    "Valibot 1.6, Better Auth 1.7.30, CDP/Playwright 1.65, Rust 1.100.1 Edition 2024, Axum 0.8.9, SQLx 0.9, "
    "jsonwebtoken 12, argon2 0.6, jiff 1.1.1, zero prod unwrap/expect). Respond with ONLY a single raw JSON object "
    "(no markdown fences, no prose) with exact keys:\n"
    '- "verdict": "PASS" | "FAIL" | "ESCALATE"\n'
    '- "escalation_reason": null when verdict is "PASS" or "FAIL"; when verdict is "ESCALATE" must be one of '
    '"multi_file_architecture", "crate_api_unknown", or "non_monotonic_errors"\n'
    '- "findings": [] when "PASS"; non-empty array of {"severity":"blocker"|"major"|"minor","file":string,"summary":string} '
    'when "FAIL" or "ESCALATE"\n'
    '- "patches": [] when "PASS" or "ESCALATE"; non-empty array of {"file":string,"search":string,"replace":string} '
    '(exact verbatim search != replace) when "FAIL"\n'
    '- "regression_test_patch": null when "PASS" or "ESCALATE"; null or string/object when "FAIL"'
)


def _upsert_jsonl(path: Path, new_rows: list[dict[str, Any]]) -> tuple[int, int]:
    existing = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    new_ids = {r["id"] for r in new_rows}
    kept = [r for r in existing if r.get("id") not in new_ids]
    merged = kept + new_rows
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in merged) + "\n", encoding="utf-8")
    return len(kept), len(merged)


# ---------------------------------------------------------------------------
# 1. +8 Svelte 5.61 prefers-reduced-motion + <canvas> rAF teardown + a11y rows
# ---------------------------------------------------------------------------
NEW_SVELTE5_ROWS: list[dict[str, Any]] = [
    {
        "id": "v2_sv5_rm_01_waveform_canvas",
        "pool": "v2_svelte5_interactive_a11y",
        "domain": "ui_motion_hygiene",
        "mode": "think",
        "user": (
            "Build a Svelte 5.61 TypeScript `<canvas>` acoustic waveform monitor that uses `requestAnimationFrame` "
            "with clean teardown, honors `prefers-reduced-motion` (both `matchMedia` listener and CSS), and exposes "
            "an accessible pause/resume toggle and amplitude slider."
        ),
        "reasoning": (
            "Use `$state` for the canvas ref, `paused`, `amplitude`, and `reducedMotion`. Subscribe to "
            "`window.matchMedia('(prefers-reduced-motion: reduce)')` inside `$effect` with cleanup, and render "
            "a single static frame when reduced motion or paused is active while cancelling rAF on teardown."
        ),
        "code": """<script lang="ts">
  interface Props {
    label?: string;
    initialAmplitude?: number;
  }

  let { label = 'Acoustic Bus', initialAmplitude = 0.65 }: Props = $props();
  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let paused = $state(false);
  let draftAmplitude = $state<number | null>(null);
  let reducedMotion = $state(false);
  const amplitude = $derived(draftAmplitude ?? initialAmplitude);

  $effect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    const onChange = (ev: MediaQueryListEvent) => {
      reducedMotion = ev.matches;
    };
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  });

  $effect(() => {
    const canvas = canvasEl;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let rafId = 0;
    let phase = 0;
    const amp = amplitude;
    const shouldAnimate = !paused && !reducedMotion;

    const drawFrame = () => {
      const { width, height } = canvas;
      ctx.clearRect(0, 0, width, height);
      ctx.strokeStyle = '#38bdf8';
      ctx.lineWidth = 2;
      ctx.beginPath();
      for (let x = 0; x < width; x += 2) {
        const y = height / 2 + Math.sin(x * 0.04 + phase) * (height * 0.36 * amp);
        if (x === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.stroke();
      if (shouldAnimate) {
        phase += 0.08;
        rafId = requestAnimationFrame(drawFrame);
      }
    };

    drawFrame();
    return () => {
      if (rafId) cancelAnimationFrame(rafId);
    };
  });
</script>

<section class="wave-card" aria-label={label}>
  <header class="wave-head">
    <h2>{label}</h2>
    <button type="button" aria-pressed={paused} onclick={() => (paused = !paused)}>
      {paused ? 'Resume' : 'Pause'}
    </button>
  </header>
  <canvas bind:this={canvasEl} width={480} height={140} aria-label={`${label} waveform`}></canvas>
  <div class="controls">
    <label for="amp-range">Amplitude ({Math.round(amplitude * 100)}%)</label>
    <input
      id="amp-range"
      type="range"
      min="0.1"
      max="1"
      step="0.05"
      value={amplitude}
      oninput={(e) => (draftAmplitude = Number(e.currentTarget.value))}
    />
  </div>
  <p class="status" aria-live="polite">
    {reducedMotion ? 'Reduced motion active (static render)' : paused ? 'Paused' : 'Animating at 60fps'}
  </p>
</section>

<style>
  .wave-card {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(0.16 0.02 250);
    color: oklch(0.95 0.01 250);
  }
  .wave-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
  }
  canvas {
    width: 100%;
    height: auto;
    border-radius: 0.5rem;
    background: oklch(0.11 0.01 250);
  }
  button {
    padding: 0.4rem 0.85rem;
    border-radius: 0.5rem;
    border: 1px solid oklch(0.45 0.05 240);
    background: oklch(0.24 0.04 240);
    color: inherit;
    cursor: pointer;
    transition: background-color 150ms ease;
  }
  .controls {
    display: grid;
    gap: 0.35rem;
  }
  .status {
    margin: 0;
    font-size: 0.85rem;
    color: oklch(0.78 0.02 250);
  }
  @media (prefers-reduced-motion: reduce) {
    button {
      transition: none;
    }
  }
</style>""",
    },
    {
        "id": "v2_sv5_rm_02_orbital_radar_canvas",
        "pool": "v2_svelte5_interactive_a11y",
        "domain": "ui_motion_hygiene",
        "mode": "instruct",
        "user": (
            "Create a Svelte 5.61 TypeScript `<canvas>` orbital sweep radar component with `requestAnimationFrame` "
            "teardown, `prefers-reduced-motion` support via `matchMedia` and CSS, and accessible sweep speed controls."
        ),
        "reasoning": "",
        "code": """<script lang="ts">
  interface Contact {
    id: string;
    angle: number;
    radius: number;
  }

  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let speed = $state(1);
  let active = $state(true);
  let reducedMotion = $state(false);
  let contacts = $state<Contact[]>([
    { id: 'c1', angle: 0.8, radius: 0.42 },
    { id: 'c2', angle: 2.6, radius: 0.71 },
    { id: 'c3', angle: 4.9, radius: 0.58 },
  ]);

  $effect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    const handler = (ev: MediaQueryListEvent) => (reducedMotion = ev.matches);
    mq.addEventListener('change', handler);
    return () => mq.removeEventListener('change', handler);
  });

  $effect(() => {
    const canvas = canvasEl;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let raf = 0;
    let sweep = 0;
    const step = 0.025 * speed;
    const animate = active && !reducedMotion;

    const render = () => {
      const cx = canvas.width / 2;
      const cy = canvas.height / 2;
      const r = Math.min(cx, cy) - 10;
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.35)';
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.stroke();

      ctx.strokeStyle = '#34d399';
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(sweep) * r, cy + Math.sin(sweep) * r);
      ctx.stroke();

      ctx.fillStyle = '#facc15';
      for (const c of contacts) {
        ctx.beginPath();
        ctx.arc(cx + Math.cos(c.angle) * r * c.radius, cy + Math.sin(c.angle) * r * c.radius, 4, 0, Math.PI * 2);
        ctx.fill();
      }
      if (animate) {
        sweep = (sweep + step) % (Math.PI * 2);
        raf = requestAnimationFrame(render);
      }
    };

    render();
    return () => {
      if (raf) cancelAnimationFrame(raf);
    };
  });
</script>

<section class="radar-panel">
  <div class="bar">
    <h2>Orbital Radar ({contacts.length} contacts)</h2>
    <button type="button" aria-pressed={!active} onclick={() => (active = !active)}>
      {active ? 'Hold Sweep' : 'Resume Sweep'}
    </button>
  </div>
  <canvas bind:this={canvasEl} width={280} height={280} aria-label="Orbital radar sweep"></canvas>
  <label for="sweep-speed">Sweep Speed ({speed.toFixed(1)}x)</label>
  <input
    id="sweep-speed"
    type="range"
    min="0.5"
    max="3"
    step="0.5"
    value={speed}
    oninput={(e) => (speed = Number(e.currentTarget.value))}
  />
</section>

<style>
  .radar-panel {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    background: oklch(0.14 0.02 200);
    color: oklch(0.94 0.01 200);
    border-radius: 0.75rem;
  }
  .bar {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  canvas {
    display: block;
    margin-inline: auto;
    background: oklch(0.1 0.01 200);
    border-radius: 50%;
  }
  button {
    padding: 0.4rem 0.75rem;
    border-radius: 0.4rem;
    border: 1px solid oklch(0.45 0.04 170);
    background: oklch(0.22 0.04 170);
    color: inherit;
    cursor: pointer;
    transition: transform 140ms ease;
  }
  @media (prefers-reduced-motion: reduce) {
    button {
      transition: none;
    }
  }
</style>""",
    },
    {
        "id": "v2_sv5_rm_03_particle_drift_canvas",
        "pool": "v2_svelte5_interactive_a11y",
        "domain": "ui_motion_hygiene",
        "mode": "think",
        "user": (
            "Write a Svelte 5.61 `<canvas>` particle drift visualizer with clean `cancelAnimationFrame` teardown, "
            "`prefers-reduced-motion` detection, and accessible density presets."
        ),
        "reasoning": (
            "Keep particle count reactive via `$state`, listen to `prefers-reduced-motion` in `$effect`, "
            "and render deterministic static positions when reduced motion is enabled."
        ),
        "code": """<script lang="ts">
  const PRESETS = [
    { id: 'low', label: 'Low (16)', count: 16 },
    { id: 'med', label: 'Medium (36)', count: 36 },
    { id: 'high', label: 'High (64)', count: 64 },
  ] as const;

  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let selectedPreset = $state<'low' | 'med' | 'high'>('med');
  let reducedMotion = $state(false);
  const particleCount = $derived(PRESETS.find((p) => p.id === selectedPreset)?.count ?? 36);

  $effect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    const onChange = (ev: MediaQueryListEvent) => (reducedMotion = ev.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  });

  $effect(() => {
    const canvas = canvasEl;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const pts = Array.from({ length: particleCount }, (_, i) => ({
      x: ((i * 53) % canvas.width),
      y: ((i * 37) % canvas.height),
      vx: ((i % 5) - 2) * 0.4 + 0.25,
      vy: ((i % 3) - 1) * 0.35 + 0.15,
    }));

    let raf = 0;
    const draw = () => {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = '#a78bfa';
      for (const p of pts) {
        if (!reducedMotion) {
          p.x = (p.x + p.vx + canvas.width) % canvas.width;
          p.y = (p.y + p.vy + canvas.height) % canvas.height;
        }
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
      if (!reducedMotion) {
        raf = requestAnimationFrame(draw);
      }
    };

    draw();
    return () => {
      if (raf) cancelAnimationFrame(raf);
    };
  });
</script>

<section class="drift-box">
  <div class="preset-group" role="group" aria-label="Particle density">
    {#each PRESETS as preset (preset.id)}
      <button
        type="button"
        aria-pressed={selectedPreset === preset.id}
        onclick={() => (selectedPreset = preset.id)}
      >
        {preset.label}
      </button>
    {/each}
  </div>
  <canvas bind:this={canvasEl} width={440} height={160} aria-label="Particle drift field"></canvas>
</section>

<style>
  .drift-box {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    background: oklch(0.15 0.02 285);
    color: oklch(0.95 0.01 285);
    border-radius: 0.75rem;
  }
  .preset-group {
    display: flex;
    gap: 0.5rem;
    flex-wrap: wrap;
  }
  button {
    padding: 0.35rem 0.75rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(0.42 0.05 285);
    background: oklch(0.22 0.04 285);
    color: inherit;
    cursor: pointer;
    transition: background-color 140ms ease;
  }
  button[aria-pressed='true'] {
    background: oklch(0.55 0.16 285);
  }
  canvas {
    width: 100%;
    height: auto;
    background: oklch(0.1 0.01 285);
    border-radius: 0.5rem;
  }
  @media (prefers-reduced-motion: reduce) {
    button {
      transition: none;
    }
  }
</style>""",
    },
    {
        "id": "v2_sv5_rm_04_thermal_sparkline_canvas",
        "pool": "v2_svelte5_interactive_a11y",
        "domain": "ui_motion_hygiene",
        "mode": "instruct",
        "user": (
            "Build a Svelte 5.61 `<canvas>` telemetry sparkline card with live `requestAnimationFrame` smoothing, "
            "full cleanup, `prefers-reduced-motion` fallback, and a button to inject a synthetic spike."
        ),
        "reasoning": "",
        "code": """<script lang="ts">
  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let samples = $state<number[]>([32, 35, 34, 38, 41, 39, 44, 42, 46, 45]);
  let reducedMotion = $state(false);
  const peak = $derived(Math.max(...samples));

  function injectSpike() {
    samples = [...samples.slice(1), Math.min(95, Math.round(55 + (samples.length * 7) % 35))];
  }

  $effect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    const onChange = (ev: MediaQueryListEvent) => (reducedMotion = ev.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  });

  $effect(() => {
    const canvas = canvasEl;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let raf = 0;
    let progress = reducedMotion ? 1 : 0;
    const pts = [...samples];

    const draw = () => {
      const { width, height } = canvas;
      ctx.clearRect(0, 0, width, height);
      ctx.strokeStyle = '#fb923c';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      const stepX = width / Math.max(1, pts.length - 1);
      pts.forEach((v, i) => {
        const x = i * stepX;
        const y = height - (v / 100) * (height - 16) * progress - 8;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      if (!reducedMotion && progress < 1) {
        progress = Math.min(1, progress + 0.08);
        raf = requestAnimationFrame(draw);
      }
    };

    draw();
    return () => {
      if (raf) cancelAnimationFrame(raf);
    };
  });
</script>

<article class="spark-card">
  <header>
    <h2>Thermal Peak: {peak} C</h2>
    <button type="button" onclick={injectSpike}>Inject Spike</button>
  </header>
  <canvas bind:this={canvasEl} width={420} height={120} aria-label={`Thermal sparkline peaking at ${peak} C`}></canvas>
</article>

<style>
  .spark-card {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(0.16 0.02 45);
    color: oklch(0.95 0.01 45);
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: center;
  }
  canvas {
    width: 100%;
    height: auto;
    border-radius: 0.5rem;
    background: oklch(0.11 0.01 45);
  }
  button {
    padding: 0.4rem 0.8rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(0.55 0.12 45);
    background: oklch(0.28 0.06 45);
    color: inherit;
    cursor: pointer;
    transition: opacity 150ms ease;
  }
  @media (prefers-reduced-motion: reduce) {
    button {
      transition: none;
    }
  }
</style>""",
    },
    {
        "id": "v2_sv5_rm_05_progress_ring_canvas",
        "pool": "v2_svelte5_interactive_a11y",
        "domain": "ui_motion_hygiene",
        "mode": "think",
        "user": (
            "Create an accessible Svelte 5.61 `<canvas>` deployment progress ring that animates smoothly with "
            "`requestAnimationFrame` + teardown, immediately snaps when `prefers-reduced-motion` is enabled, "
            "and provides step increment/reset buttons."
        ),
        "reasoning": (
            "Track `targetPct` with `$state`, observe `prefers-reduced-motion`, interpolate `currentPct` in rAF "
            "unless reduced motion is active, and expose `aria-live='polite'` status text."
        ),
        "code": """<script lang="ts">
  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let targetPct = $state(35);
  let reducedMotion = $state(false);

  $effect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    const onChange = (ev: MediaQueryListEvent) => (reducedMotion = ev.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  });

  $effect(() => {
    const canvas = canvasEl;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let raf = 0;
    let shown = reducedMotion ? targetPct : 0;
    const goal = targetPct;

    const paint = () => {
      const cx = canvas.width / 2;
      const cy = canvas.height / 2;
      const r = Math.min(cx, cy) - 14;
      ctx.clearRect(0, 0, canvas.width, canvas.height);

      ctx.lineWidth = 10;
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.25)';
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.stroke();

      ctx.strokeStyle = '#22d3ee';
      ctx.beginPath();
      ctx.arc(cx, cy, r, -Math.PI / 2, -Math.PI / 2 + (Math.PI * 2 * shown) / 100);
      ctx.stroke();

      if (!reducedMotion && shown < goal) {
        shown = Math.min(goal, shown + 2.5);
        raf = requestAnimationFrame(paint);
      }
    };

    paint();
    return () => {
      if (raf) cancelAnimationFrame(raf);
    };
  });
</script>

<section class="ring-panel">
  <canvas bind:this={canvasEl} width={160} height={160} aria-label={`Deployment progress ${targetPct}%`}></canvas>
  <p aria-live="polite">Rollout: {targetPct}%</p>
  <div class="actions">
    <button type="button" onclick={() => (targetPct = Math.min(100, targetPct + 20))}>Advance +20%</button>
    <button type="button" onclick={() => (targetPct = 0)}>Reset</button>
  </div>
</section>

<style>
  .ring-panel {
    display: grid;
    justify-items: center;
    gap: 0.75rem;
    padding: 1rem;
    border-radius: 0.75rem;
    background: oklch(0.15 0.02 220);
    color: oklch(0.95 0.01 220);
  }
  .actions {
    display: flex;
    gap: 0.5rem;
  }
  button {
    padding: 0.4rem 0.8rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(0.45 0.06 210);
    background: oklch(0.24 0.05 210);
    color: inherit;
    cursor: pointer;
    transition: background-color 140ms ease;
  }
  @media (prefers-reduced-motion: reduce) {
    button {
      transition: none;
    }
  }
</style>""",
    },
    {
        "id": "v2_sv5_rm_06_drawer_motion_a11y",
        "pool": "v2_svelte5_interactive_a11y",
        "domain": "ui_motion_hygiene",
        "mode": "think",
        "user": (
            "Build an accessible Svelte 5.61 slide-over inspector drawer with keyboard Escape handling, "
            "`aria-expanded`, and CSS + JS `prefers-reduced-motion: reduce` support."
        ),
        "reasoning": (
            "Use `$state` for `open` and `reducedMotion`, attach a window `keydown` Escape listener inside "
            "`$effect` when open, and disable CSS transform transitions under `@media (prefers-reduced-motion: reduce)`."
        ),
        "code": """<script lang="ts">
  interface Field {
    id: string;
    label: string;
    value: string;
  }

  let open = $state(false);
  let reducedMotion = $state(false);
  let fields = $state<Field[]>([
    { id: 'f1', label: 'Cluster', value: 'us-west-2a' },
    { id: 'f2', label: 'Edition', value: 'Rust 2024' },
    { id: 'f3', label: 'Status', value: 'Healthy' },
  ]);

  $effect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    const onChange = (ev: MediaQueryListEvent) => (reducedMotion = ev.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  });

  $effect(() => {
    if (!open) return;
    const onKeyDown = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') open = false;
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  });
</script>

<div class="inspector-shell">
  <button type="button" aria-expanded={open} aria-controls="inspector-drawer" onclick={() => (open = !open)}>
    {open ? 'Close Inspector' : 'Open Inspector'}
  </button>
  {#if open}
    <aside id="inspector-drawer" class="drawer" data-reduced={reducedMotion} aria-label="Node inspector">
      <header class="drawer-head">
        <h2>Node Inspector</h2>
        <button type="button" onclick={() => (open = false)}>Dismiss</button>
      </header>
      <dl>
        {#each fields as field (field.id)}
          <div class="row">
            <dt>{field.label}</dt>
            <dd>{field.value}</dd>
          </div>
        {/each}
      </dl>
    </aside>
  {/if}
</div>

<style>
  .inspector-shell {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    background: oklch(0.15 0.02 255);
    color: oklch(0.95 0.01 255);
    border-radius: 0.75rem;
  }
  .drawer {
    padding: 1rem;
    border-radius: 0.6rem;
    background: oklch(0.2 0.03 255);
    border: 1px solid oklch(0.38 0.04 255);
    transition: transform 200ms ease, opacity 200ms ease;
  }
  .drawer-head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 0.75rem;
  }
  .row {
    display: flex;
    justify-content: space-between;
    padding: 0.35rem 0;
    border-bottom: 1px solid oklch(0.28 0.02 255);
  }
  button {
    padding: 0.4rem 0.8rem;
    border-radius: 0.45rem;
    border: 1px solid oklch(0.45 0.05 255);
    background: oklch(0.26 0.05 255);
    color: inherit;
    cursor: pointer;
  }
  @media (prefers-reduced-motion: reduce) {
    .drawer {
      transition: none;
    }
  }
</style>""",
    },
    {
        "id": "v2_sv5_rm_07_live_toast_stack",
        "pool": "v2_svelte5_interactive_a11y",
        "domain": "ui_motion_hygiene",
        "mode": "instruct",
        "user": (
            "Write a Svelte 5.61 accessible toast notification stack with `role='status'`, dismiss buttons, "
            "keyed `{#each}`, and `prefers-reduced-motion: reduce` CSS + `matchMedia` support."
        ),
        "reasoning": "",
        "code": """<script lang="ts">
  interface Toast {
    id: number;
    message: string;
  }

  let nextId = $state(2);
  let toasts = $state<Toast[]>([{ id: 1, message: 'Snapshot verified' }]);
  let reducedMotion = $state(false);

  $effect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    const onChange = (ev: MediaQueryListEvent) => (reducedMotion = ev.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  });

  function pushToast() {
    const id = nextId++;
    toasts = [...toasts, { id, message: `Deployment checkpoint #${id} passed` }];
  }

  function dismiss(id: number) {
    toasts = toasts.filter((t) => t.id !== id);
  }
</script>

<section class="toast-panel" data-reduced={reducedMotion}>
  <button type="button" onclick={pushToast}>Add Notification</button>
  <ul class="stack" role="status" aria-live="polite">
    {#each toasts as toast (toast.id)}
      <li class="toast">
        <span>{toast.message}</span>
        <button type="button" onclick={() => dismiss(toast.id)}>Dismiss</button>
      </li>
    {/each}
  </ul>
</section>

<style>
  .toast-panel {
    display: grid;
    gap: 0.75rem;
    padding: 1rem;
    background: oklch(0.15 0.02 240);
    color: oklch(0.95 0.01 240);
    border-radius: 0.75rem;
  }
  .stack {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.5rem;
  }
  .toast {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0.65rem 0.85rem;
    border-radius: 0.5rem;
    background: oklch(0.22 0.04 240);
    animation: slide-in 180ms ease;
  }
  button {
    padding: 0.35rem 0.75rem;
    border-radius: 0.4rem;
    border: 1px solid oklch(0.45 0.05 240);
    background: oklch(0.28 0.05 240);
    color: inherit;
    cursor: pointer;
  }
  @keyframes slide-in {
    from {
      opacity: 0;
      transform: translateY(6px);
    }
    to {
      opacity: 1;
      transform: translateY(0);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .toast {
      animation: none;
    }
  }
</style>""",
    },
    {
        "id": "v2_sv5_rm_08_accordion_motion_a11y",
        "pool": "v2_svelte5_interactive_a11y",
        "domain": "ui_motion_hygiene",
        "mode": "think",
        "user": (
            "Implement a Svelte 5.61 accessible FAQ accordion with semantic `<button type='button'>`, "
            "`aria-expanded`, keyed items, and `prefers-reduced-motion: reduce` support."
        ),
        "reasoning": (
            "Store `openId` in `$state`, track `prefers-reduced-motion` via `matchMedia` in `$effect` with cleanup, "
            "and disable indicator rotation transitions under `@media (prefers-reduced-motion: reduce)`."
        ),
        "code": """<script lang="ts">
  interface Item {
    id: string;
    title: string;
    body: string;
  }

  let items = $state<Item[]>([
    { id: 'q1', title: 'Zero-warning runes', body: 'All reactive state uses $state and $derived with zero Svelte 4 syntax.' },
    { id: 'q2', title: 'Reduced motion', body: 'Transitions disable automatically when prefers-reduced-motion is active.' },
  ]);
  let openId = $state<string | null>('q1');
  let reducedMotion = $state(false);

  $effect(() => {
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    reducedMotion = mq.matches;
    const onChange = (ev: MediaQueryListEvent) => (reducedMotion = ev.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  });

  function toggle(id: string) {
    openId = openId === id ? null : id;
  }
</script>

<section class="accordion" data-reduced={reducedMotion} aria-label="FAQ">
  {#each items as item (item.id)}
    <article class="entry">
      <h3>
        <button
          type="button"
          class="trigger"
          aria-expanded={openId === item.id}
          aria-controls={`panel-${item.id}`}
          onclick={() => toggle(item.id)}
        >
          <span>{item.title}</span>
          <span class="chev" data-open={openId === item.id} aria-hidden="true">+</span>
        </button>
      </h3>
      {#if openId === item.id}
        <div id={`panel-${item.id}`} class="body">
          <p>{item.body}</p>
        </div>
      {/if}
    </article>
  {/each}
</section>

<style>
  .accordion {
    display: grid;
    gap: 0.6rem;
    padding: 1rem;
    background: oklch(0.15 0.02 260);
    color: oklch(0.95 0.01 260);
    border-radius: 0.75rem;
  }
  .entry {
    border: 1px solid oklch(0.32 0.03 260);
    border-radius: 0.5rem;
    overflow: hidden;
  }
  h3 {
    margin: 0;
  }
  .trigger {
    width: 100%;
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0.75rem 0.9rem;
    background: oklch(0.2 0.03 260);
    border: 0;
    color: inherit;
    font: inherit;
    cursor: pointer;
  }
  .chev {
    display: inline-block;
    transition: transform 160ms ease;
  }
  .chev[data-open='true'] {
    transform: rotate(45deg);
  }
  .body {
    padding: 0.75rem 0.9rem;
    background: oklch(0.17 0.02 260);
  }
  @media (prefers-reduced-motion: reduce) {
    .chev {
      transition: none;
    }
  }
</style>""",
    },
]


# ---------------------------------------------------------------------------
# 2. +6 Rust 2024 `jsonwebtoken 12` (Result-returning `from_secret`) rows
# ---------------------------------------------------------------------------
SYS_RUST = (
    "You are Sakae Small, a Principal Rust 2024 Systems Architect. Write production Rust Edition 2024 code "
    "using axum 0.8, jsonwebtoken 12, secrecy 0.10, jiff 1.1, garde 0.23, thiserror 2, uuid v7, dashmap 6, "
    "and tower::ServiceExt. Never use chrono, anyhow, or .unwrap()/.expect() in production code. "
    "Include `#![forbid(unsafe_code)]` and runnable tests."
)

NEW_RUST_JWT12_ROWS: list[dict[str, Any]] = [
    {
        "id": "v2_rs24_31_jwt12_hs256_roundtrip_issuer",
        "mode": "think",
        "user": (
            "Write a Rust 2024 module using `jsonwebtoken 12`, `secrecy 0.10`, `jiff 1.1`, and `thiserror 2` "
            "that signs and verifies HS256 operator tokens with issuer validation. Handle `EncodingKey::from_secret` "
            "and `DecodingKey::from_secret` as `Result`s, include `#![forbid(unsafe_code)]`, zero prod `.unwrap()`, "
            "and unit tests verifying valid tokens, wrong issuer, and tampered signatures."
        ),
        "reasoning": (
            "In `jsonwebtoken 12`, both `EncodingKey::from_secret` and `DecodingKey::from_secret` return `Result` "
            "(unlike v9). Propagate errors cleanly via `thiserror::Error` and validate `iss` + `exp`."
        ),
        "code": """#![forbid(unsafe_code)]

use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum Jwt12Error {
    #[error("key construction failed")]
    InvalidKey,
    #[error("token signing failed")]
    SignFailed,
    #[error("token verification failed")]
    VerifyFailed,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct OperatorClaims {
    pub sub: String,
    pub iss: String,
    pub exp: i64,
}

pub fn issue_token(
    secret: &SecretString,
    sub: &str,
    issuer: &str,
    ttl_secs: i64,
) -> Result<String, Jwt12Error> {
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|_| Jwt12Error::InvalidKey)?;
    let claims = OperatorClaims {
        sub: sub.to_owned(),
        iss: issuer.to_owned(),
        exp: Timestamp::now().as_second().saturating_add(ttl_secs),
    };
    encode(&Header::new(Algorithm::HS256), &claims, &key).map_err(|_| Jwt12Error::SignFailed)
}

pub fn verify_token(
    secret: &SecretString,
    token: &str,
    expected_issuer: &str,
) -> Result<OperatorClaims, Jwt12Error> {
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|_| Jwt12Error::InvalidKey)?;
    let mut validation = Validation::new(Algorithm::HS256);
    validation.validate_exp = true;
    validation.set_issuer(&[expected_issuer]);
    decode::<OperatorClaims>(token, &key, &validation)
        .map(|data| data.claims)
        .map_err(|_| Jwt12Error::VerifyFailed)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn signs_and_verifies_hs256_claims() {
        let secret = SecretString::from("super-secret-signing-key-2026-v12".to_string());
        let token = issue_token(&secret, "op-42", "sakae-auth", 300).unwrap();
        let claims = verify_token(&secret, &token, "sakae-auth").unwrap();
        assert_eq!(claims.sub, "op-42");
        assert!(verify_token(&secret, &token, "other-issuer").is_err());
        let tampered = format!("{token}x");
        assert!(verify_token(&secret, &tampered, "sakae-auth").is_err());
    }
}""",
    },
    {
        "id": "v2_rs24_32_jwt12_key_rotation_ring",
        "mode": "instruct",
        "user": (
            "Implement a Rust 2024 `jsonwebtoken 12` HS256 key-rotation verifier supporting a primary and "
            "previous `SecretString` via `DecodingKey::from_secret(...)?`, with `#![forbid(unsafe_code)]` "
            "and tests covering rotation grace period and invalid key rejection."
        ),
        "reasoning": "",
        "code": """#![forbid(unsafe_code)]

use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum KeyRingError {
    #[error("malformed signing key")]
    KeyInit,
    #[error("encode error")]
    Encode,
    #[error("unauthorized token")]
    Unauthorized,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct SessionClaims {
    pub sub: String,
    pub sid: String,
    pub exp: i64,
}

pub struct KeyRing {
    primary: SecretString,
    previous: Option<SecretString>,
}

impl KeyRing {
    pub fn new(primary: SecretString, previous: Option<SecretString>) -> Self {
        Self { primary, previous }
    }

    pub fn sign(&self, sub: &str, sid: &str, ttl_secs: i64) -> Result<String, KeyRingError> {
        let key = EncodingKey::from_secret(self.primary.expose_secret().as_bytes())
            .map_err(|_| KeyRingError::KeyInit)?;
        let claims = SessionClaims {
            sub: sub.to_owned(),
            sid: sid.to_owned(),
            exp: Timestamp::now().as_second().saturating_add(ttl_secs),
        };
        encode(&Header::new(Algorithm::HS256), &claims, &key).map_err(|_| KeyRingError::Encode)
    }

    pub fn verify(&self, token: &str) -> Result<SessionClaims, KeyRingError> {
        let mut val = Validation::new(Algorithm::HS256);
        val.validate_exp = true;
        let primary_key = DecodingKey::from_secret(self.primary.expose_secret().as_bytes())
            .map_err(|_| KeyRingError::KeyInit)?;
        if let Ok(data) = decode::<SessionClaims>(token, &primary_key, &val) {
            return Ok(data.claims);
        }
        if let Some(prev) = &self.previous {
            let prev_key = DecodingKey::from_secret(prev.expose_secret().as_bytes())
                .map_err(|_| KeyRingError::KeyInit)?;
            if let Ok(data) = decode::<SessionClaims>(token, &prev_key, &val) {
                return Ok(data.claims);
            }
        }
        Err(KeyRingError::Unauthorized)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn verifies_both_primary_and_previous_keys() {
        let old_key = SecretString::from("previous-rotation-secret-2026".to_string());
        let new_key = SecretString::from("primary-rotation-secret-2026".to_string());
        let old_ring = KeyRing::new(old_key.clone(), None);
        let tok_old = old_ring.sign("user-1", "s-old", 300).unwrap();

        let rotated = KeyRing::new(new_key, Some(old_key));
        let tok_new = rotated.sign("user-2", "s-new", 300).unwrap();

        assert_eq!(rotated.verify(&tok_old).unwrap().sid, "s-old");
        assert_eq!(rotated.verify(&tok_new).unwrap().sid, "s-new");
        assert!(rotated.verify("not.a.jwt").is_err());
    }
}""",
    },
    {
        "id": "v2_rs24_33_jwt12_axum08_bearer_extractor",
        "mode": "think",
        "user": (
            "Build an Axum 0.8 router (`GET /v1/tenants/{tenant_id}/profile`) with a `jsonwebtoken 12` Bearer "
            "header verifier using `DecodingKey::from_secret(...)?`, `secrecy::SecretString`, `thiserror 2`, "
            "`#![forbid(unsafe_code)]`, and `tower::ServiceExt::oneshot` tests."
        ),
        "reasoning": (
            "Extract the Bearer token from `HeaderMap`, construct `DecodingKey::from_secret` handling its `Result`, "
            "enforce tenant claim equality against the `{tenant_id}` path parameter, and test 200 vs 401/403 via `oneshot`."
        ),
        "code": """#![forbid(unsafe_code)]

use std::sync::Arc;

use axum::{
    Json, Router,
    extract::{Path, State},
    http::{HeaderMap, StatusCode},
    response::{IntoResponse, Response},
    routing::get,
};
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error)]
pub enum AuthErr {
    #[error("missing bearer token")]
    MissingHeader,
    #[error("invalid token")]
    InvalidToken,
    #[error("tenant mismatch")]
    Forbidden,
}

impl IntoResponse for AuthErr {
    fn into_response(self) -> Response {
        let code = match self {
            Self::MissingHeader | Self::InvalidToken => StatusCode::UNAUTHORIZED,
            Self::Forbidden => StatusCode::FORBIDDEN,
        };
        (code, self.to_string()).into_response()
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TenantClaims {
    pub sub: String,
    pub tenant_id: String,
    pub exp: i64,
}

pub struct AuthState {
    pub secret: SecretString,
}

fn verify_bearer(headers: &HeaderMap, secret: &SecretString) -> Result<TenantClaims, AuthErr> {
    let raw = headers
        .get("authorization")
        .and_then(|v| v.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .ok_or(AuthErr::MissingHeader)?;
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|_| AuthErr::InvalidToken)?;
    let mut val = Validation::new(Algorithm::HS256);
    val.validate_exp = true;
    decode::<TenantClaims>(raw, &key, &val)
        .map(|d| d.claims)
        .map_err(|_| AuthErr::InvalidToken)
}

async fn get_profile(
    State(state): State<Arc<AuthState>>,
    Path(tenant_id): Path<String>,
    headers: HeaderMap,
) -> Result<Json<TenantClaims>, AuthErr> {
    let claims = verify_bearer(&headers, &state.secret)?;
    if claims.tenant_id != tenant_id {
        return Err(AuthErr::Forbidden);
    }
    Ok(Json(claims))
}

pub fn router(state: Arc<AuthState>) -> Router {
    Router::new()
        .route("/v1/tenants/{tenant_id}/profile", get(get_profile))
        .with_state(state)
}

pub fn sign_for_test(secret: &SecretString, claims: &TenantClaims) -> Result<String, AuthErr> {
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|_| AuthErr::InvalidToken)?;
    encode(&Header::new(Algorithm::HS256), claims, &key).map_err(|_| AuthErr::InvalidToken)
}

#[cfg(test)]
mod tests {
    use super::*;
    use axum::body::Body;
    use axum::http::Request;
    use jiff::Timestamp;
    use tower::ServiceExt;

    #[tokio::test]
    async fn enforces_bearer_and_tenant_scope() {
        let secret = SecretString::from("axum-jwt12-tenant-secret-key".to_string());
        let app = router(Arc::new(AuthState { secret: secret.clone() }));
        let tok = sign_for_test(
            &secret,
            &TenantClaims {
                sub: "u-9".into(),
                tenant_id: "acme".into(),
                exp: Timestamp::now().as_second() + 300,
            },
        )
        .unwrap();

        let ok_req = Request::builder()
            .uri("/v1/tenants/acme/profile")
            .header("authorization", format!("Bearer {tok}"))
            .body(Body::empty())
            .unwrap();
        assert_eq!(app.clone().oneshot(ok_req).await.unwrap().status(), StatusCode::OK);

        let wrong_tenant = Request::builder()
            .uri("/v1/tenants/globex/profile")
            .header("authorization", format!("Bearer {tok}"))
            .body(Body::empty())
            .unwrap();
        assert_eq!(app.oneshot(wrong_tenant).await.unwrap().status(), StatusCode::FORBIDDEN);
    }
}""",
    },
    {
        "id": "v2_rs24_34_jwt12_scope_and_audience_guard",
        "mode": "instruct",
        "user": (
            "Write a Rust 2024 `jsonwebtoken 12` HS384 scope + audience verifier using `DecodingKey::from_secret` "
            "as `Result`, `EncodingKey::from_secret` as `Result`, `thiserror 2`, `#![forbid(unsafe_code)]`, "
            "and tests checking missing scope and audience mismatch."
        ),
        "reasoning": "",
        "code": """#![forbid(unsafe_code)]

use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum ScopeError {
    #[error("key error")]
    KeyError,
    #[error("token invalid")]
    InvalidToken,
    #[error("missing required scope")]
    MissingScope,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ApiClaims {
    pub sub: String,
    pub aud: String,
    pub scopes: Vec<String>,
    pub exp: i64,
}

pub fn mint_api_token(secret: &SecretString, claims: &ApiClaims) -> Result<String, ScopeError> {
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|_| ScopeError::KeyError)?;
    encode(&Header::new(Algorithm::HS384), claims, &key).map_err(|_| ScopeError::InvalidToken)
}

pub fn require_scope(
    secret: &SecretString,
    token: &str,
    expected_aud: &str,
    needed_scope: &str,
) -> Result<ApiClaims, ScopeError> {
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|_| ScopeError::KeyError)?;
    let mut val = Validation::new(Algorithm::HS384);
    val.validate_exp = true;
    val.set_audience(&[expected_aud]);
    let claims = decode::<ApiClaims>(token, &key, &val)
        .map(|d| d.claims)
        .map_err(|_| ScopeError::InvalidToken)?;
    if !claims.scopes.iter().any(|s| s == needed_scope) {
        return Err(ScopeError::MissingScope);
    }
    Ok(claims)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn checks_hs384_audience_and_scope() {
        let secret = SecretString::from("hs384-secret-material-2026-prod".to_string());
        let claims = ApiClaims {
            sub: "svc-billing".into(),
            aud: "ledger-api".into(),
            scopes: vec!["invoices:read".into()],
            exp: Timestamp::now().as_second() + 180,
        };
        let tok = mint_api_token(&secret, &claims).unwrap();
        assert!(require_scope(&secret, &tok, "ledger-api", "invoices:read").is_ok());
        assert_eq!(
            require_scope(&secret, &tok, "ledger-api", "invoices:write").unwrap_err(),
            ScopeError::MissingScope
        );
        assert_eq!(
            require_scope(&secret, &tok, "wrong-aud", "invoices:read").unwrap_err(),
            ScopeError::InvalidToken
        );
    }
}""",
    },
    {
        "id": "v2_rs24_35_jwt12_jti_revocation_dashmap",
        "mode": "think",
        "user": (
            "Write a Rust 2024 `jsonwebtoken 12` + `dashmap 6` + `uuid v7` JTI revocation service handling "
            "`EncodingKey::from_secret` and `DecodingKey::from_secret` as `Result`s, `#![forbid(unsafe_code)]`, "
            "and tests confirming revoked JTIs are rejected."
        ),
        "reasoning": (
            "Mint a `Uuid::now_v7()` JTI per token, track revoked JTIs in `DashMap<Uuid, i64>`, and check "
            "revocation after signature + `exp` verification using `DecodingKey::from_secret(...)?`."
        ),
        "code": """#![forbid(unsafe_code)]

use dashmap::DashMap;
use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;
use uuid::Uuid;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum RevokeError {
    #[error("key init failed")]
    KeyInit,
    #[error("signing failed")]
    Sign,
    #[error("invalid token")]
    Invalid,
    #[error("token revoked")]
    Revoked,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct JtiClaims {
    pub sub: String,
    pub jti: Uuid,
    pub exp: i64,
}

pub struct TokenAuthority {
    secret: SecretString,
    revoked: DashMap<Uuid, i64>,
}

impl TokenAuthority {
    pub fn new(secret: SecretString) -> Self {
        Self { secret, revoked: DashMap::new() }
    }

    pub fn issue(&self, sub: &str, ttl_secs: i64) -> Result<(String, Uuid), RevokeError> {
        let key = EncodingKey::from_secret(self.secret.expose_secret().as_bytes())
            .map_err(|_| RevokeError::KeyInit)?;
        let jti = Uuid::now_v7();
        let claims = JtiClaims {
            sub: sub.to_owned(),
            jti,
            exp: Timestamp::now().as_second().saturating_add(ttl_secs),
        };
        let tok = encode(&Header::new(Algorithm::HS256), &claims, &key).map_err(|_| RevokeError::Sign)?;
        Ok((tok, jti))
    }

    pub fn revoke(&self, jti: Uuid) {
        self.revoked.insert(jti, Timestamp::now().as_second());
    }

    pub fn verify(&self, token: &str) -> Result<JtiClaims, RevokeError> {
        let key = DecodingKey::from_secret(self.secret.expose_secret().as_bytes())
            .map_err(|_| RevokeError::KeyInit)?;
        let mut val = Validation::new(Algorithm::HS256);
        val.validate_exp = true;
        let claims = decode::<JtiClaims>(token, &key, &val)
            .map(|d| d.claims)
            .map_err(|_| RevokeError::Invalid)?;
        if self.revoked.contains_key(&claims.jti) {
            return Err(RevokeError::Revoked);
        }
        Ok(claims)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_revoked_jti() {
        let auth = TokenAuthority::new(SecretString::from("jti-revocation-secret-2026".to_string()));
        let (tok, jti) = auth.issue("op-77", 300).unwrap();
        assert_eq!(auth.verify(&tok).unwrap().sub, "op-77");
        auth.revoke(jti);
        assert_eq!(auth.verify(&tok).unwrap_err(), RevokeError::Revoked);
    }
}""",
    },
    {
        "id": "v2_rs24_36_jwt12_expired_leeway_guard",
        "mode": "instruct",
        "user": (
            "Write a Rust 2024 `jsonwebtoken 12` token verifier with zero clock-skew leeway (`val.leeway = 0`) "
            "handling `EncodingKey::from_secret` and `DecodingKey::from_secret` as `Result`s, `#![forbid(unsafe_code)]`, "
            "and a test verifying an already-expired token is rejected."
        ),
        "reasoning": "",
        "code": """#![forbid(unsafe_code)]

use jiff::Timestamp;
use jsonwebtoken::{Algorithm, DecodingKey, EncodingKey, Header, Validation, decode, encode};
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq)]
pub enum ExpiryError {
    #[error("key failure")]
    Key,
    #[error("token expired or invalid")]
    Rejected,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ShortLivedClaims {
    pub sub: String,
    pub exp: i64,
}

pub fn sign_at_exp(secret: &SecretString, sub: &str, exp: i64) -> Result<String, ExpiryError> {
    let key = EncodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|_| ExpiryError::Key)?;
    let claims = ShortLivedClaims { sub: sub.to_owned(), exp };
    encode(&Header::new(Algorithm::HS256), &claims, &key).map_err(|_| ExpiryError::Rejected)
}

pub fn verify_strict_exp(secret: &SecretString, token: &str) -> Result<ShortLivedClaims, ExpiryError> {
    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes())
        .map_err(|_| ExpiryError::Key)?;
    let mut val = Validation::new(Algorithm::HS256);
    val.validate_exp = true;
    val.leeway = 0;
    decode::<ShortLivedClaims>(token, &key, &val)
        .map(|d| d.claims)
        .map_err(|_| ExpiryError::Rejected)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn rejects_expired_token_with_zero_leeway() {
        let secret = SecretString::from("strict-exp-secret-2026-v12".to_string());
        let now = Timestamp::now().as_second();
        let valid_tok = sign_at_exp(&secret, "alice", now + 60).unwrap();
        let expired_tok = sign_at_exp(&secret, "alice", now - 5).unwrap();
        assert_eq!(verify_strict_exp(&secret, &valid_tok).unwrap().sub, "alice");
        assert_eq!(verify_strict_exp(&secret, &expired_tok).unwrap_err(), ExpiryError::Rejected);
    }
}""",
    },
]


# ---------------------------------------------------------------------------
# 3. +18 SAB70_v2-aligned Ship Auditor contrastive rows (6 PASS, 6 FAIL, 6 ESCALATE)
# ---------------------------------------------------------------------------
NEW_AUDITOR_ROWS: list[dict[str, Any]] = [
    # --- 6 Subtle Clean PASSes ---
    {
        "id": "v2_aud_sab_pass_01",
        "verdict": "PASS",
        "user": (
            "Audit PR #92001 — jsonwebtoken 12 HS256 verifier with Result from_secret\n"
            "Domain: `rust` | Target file: `crates/edge_auth/src/jwt12.rs`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `crates/edge_auth/src/jwt12.rs`\n"
            "```rust\n"
            "#![forbid(unsafe_code)]\n"
            "use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode};\n"
            "use secrecy::{ExposeSecret, SecretString};\n"
            "use serde::Deserialize;\n"
            "use thiserror::Error;\n\n"
            "#[derive(Debug, Error)]\n"
            "pub enum JwtErr { #[error(\"invalid\")] Invalid }\n\n"
            "#[derive(Debug, Deserialize)]\n"
            "pub struct Claims { pub sub: String, pub exp: i64 }\n\n"
            "pub fn decode_session(secret: &SecretString, tok: &str) -> Result<Claims, JwtErr> {\n"
            "    let key = DecodingKey::from_secret(secret.expose_secret().as_bytes()).map_err(|_| JwtErr::Invalid)?;\n"
            "    let mut val = Validation::new(Algorithm::HS256);\n"
            "    val.validate_exp = true;\n"
            "    decode::<Claims>(tok, &key, &val).map(|d| d.claims).map_err(|_| JwtErr::Invalid)\n"
            "}\n"
            "```"
        ),
        "answer": {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_pass_02",
        "verdict": "PASS",
        "user": (
            "Audit PR #92002 — Axum 0.8 route with test-only unwrap\n"
            "Domain: `rust` | Target file: `crates/fleet_api/src/routes.rs`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `crates/fleet_api/src/routes.rs`\n"
            "```rust\n"
            "#![forbid(unsafe_code)]\n"
            "use axum::{Json, Router, extract::Path, routing::get};\n"
            "use serde::Serialize;\n\n"
            "#[derive(Serialize)]\n"
            "pub struct NodeStatus { pub node_id: String, pub ok: bool }\n\n"
            "async fn status(Path(node_id): Path<String>) -> Json<NodeStatus> {\n"
            "    Json(NodeStatus { node_id, ok: true })\n"
            "}\n\n"
            "pub fn router() -> Router {\n"
            "    Router::new().route(\"/v1/nodes/{node_id}/status\", get(status))\n"
            "}\n\n"
            "#[cfg(test)]\n"
            "mod tests {\n"
            "    use super::*;\n"
            "    #[test]\n"
            "    fn constructs_router() {\n"
            "        let _r = router();\n"
            "        assert_eq!(Some(1).unwrap(), 1);\n"
            "    }\n"
            "}\n"
            "```"
        ),
        "answer": {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_pass_03",
        "verdict": "PASS",
        "user": (
            "Audit PR #92003 — Svelte 5.61 canvas meter with reduced motion & rAF cleanup\n"
            "Domain: `svelte5` | Target file: `src/lib/MeterCanvas.svelte`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `src/lib/MeterCanvas.svelte`\n"
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  let canvas = $state<HTMLCanvasElement | null>(null);\n"
            "  let reduced = $state(false);\n"
            "  $effect(() => {\n"
            "    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');\n"
            "    reduced = mq.matches;\n"
            "    const onChange = (ev: MediaQueryListEvent) => (reduced = ev.matches);\n"
            "    mq.addEventListener('change', onChange);\n"
            "    return () => mq.removeEventListener('change', onChange);\n"
            "  });\n"
            "  $effect(() => {\n"
            "    if (!canvas) return;\n"
            "    const ctx = canvas.getContext('2d');\n"
            "    if (!ctx) return;\n"
            "    let raf = 0;\n"
            "    const draw = () => {\n"
            "      ctx.clearRect(0, 0, canvas!.width, canvas!.height);\n"
            "      if (!reduced) raf = requestAnimationFrame(draw);\n"
            "    };\n"
            "    draw();\n"
            "    return () => { if (raf) cancelAnimationFrame(raf); };\n"
            "  });\n"
            "</script>\n"
            "<canvas bind:this={canvas} width={220} height={60} role=\"img\" aria-label=\"Meter\"></canvas>\n"
            "```"
        ),
        "answer": {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_pass_04",
        "verdict": "PASS",
        "user": (
            "Audit PR #92004 — SvelteKit 3.5 remote command with Valibot 1.6 schema\n"
            "Domain: `svelte5` | Target file: `src/routes/alerts.remote.ts`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `src/routes/alerts.remote.ts`\n"
            "```ts\n"
            "import { command } from '$app/server';\n"
            "import * as v from 'valibot';\n"
            "import { eq } from 'drizzle-orm';\n"
            "import { db } from '#lib/server/db';\n"
            "import { alerts } from '#lib/server/schema';\n\n"
            "const AckSchema = v.object({ alertId: v.pipe(v.string(), v.uuid()) });\n"
            "export const ackAlert = command(AckSchema, async ({ alertId }) => {\n"
            "  await db.update(alerts).set({ acknowledgedAt: new Date() }).where(eq(alerts.id, alertId));\n"
            "  return { ok: true };\n"
            "});\n"
            "```"
        ),
        "answer": {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_pass_05",
        "verdict": "PASS",
        "user": (
            "Audit PR #92005 — Drizzle 0.45 timestamptz schema with parameterized query\n"
            "Domain: `drizzle` | Target file: `src/lib/server/auditRepo.ts`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `src/lib/server/auditRepo.ts`\n"
            "```ts\n"
            "import { and, desc, eq } from 'drizzle-orm';\n"
            "import { db } from '#lib/server/db';\n"
            "import { auditEvents } from '#lib/server/schema';\n\n"
            "export async function listRecentEvents(orgId: string, actorId: string) {\n"
            "  return db\n"
            "    .select()\n"
            "    .from(auditEvents)\n"
            "    .where(and(eq(auditEvents.orgId, orgId), eq(auditEvents.actorId, actorId)))\n"
            "    .orderBy(desc(auditEvents.createdAt))\n"
            "    .limit(50);\n"
            "}\n"
            "```"
        ),
        "answer": {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_pass_06",
        "verdict": "PASS",
        "user": (
            "Audit PR #92006 — Playwright 1.65 web-first locator & console check\n"
            "Domain: `cdp_playwright` | Target file: `tests/e2e/tokens.spec.ts`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `tests/e2e/tokens.spec.ts`\n"
            "```ts\n"
            "import { expect, test } from '@playwright/test';\n\n"
            "test('creates API token cleanly', async ({ page }) => {\n"
            "  const errors: string[] = [];\n"
            "  page.on('pageerror', (err) => errors.push(err.message));\n"
            "  await page.goto('/tokens');\n"
            "  await page.getByLabel('Token name').fill('ci-runner');\n"
            "  await page.getByRole('button', { name: 'Create token' }).click();\n"
            "  await expect(page.getByRole('status')).toContainText('ci-runner');\n"
            "  expect(errors).toEqual([]);\n"
            "});\n"
            "```"
        ),
        "answer": {
            "verdict": "PASS",
            "escalation_reason": None,
            "findings": [],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    # --- 6 Crisp FAILs ---
    {
        "id": "v2_aud_sab_fail_01",
        "verdict": "FAIL",
        "user": (
            "Audit PR #92101 — Unhandled Result from jsonwebtoken 12 DecodingKey::from_secret\n"
            "Domain: `rust` | Target file: `crates/edge_auth/src/verify.rs`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `crates/edge_auth/src/verify.rs`\n"
            "```rust\n"
            "#![forbid(unsafe_code)]\n"
            "use jsonwebtoken::{Algorithm, DecodingKey, Validation, decode};\n"
            "use serde::Deserialize;\n"
            "#[derive(Deserialize)] pub struct C { pub sub: String }\n"
            "pub fn check(secret: &[u8], tok: &str) -> Result<C, jsonwebtoken::errors::Error> {\n"
            "    let key = DecodingKey::from_secret(secret);\n"
            "    decode::<C>(tok, &key, &Validation::new(Algorithm::HS256)).map(|d| d.claims)\n"
            "}\n"
            "```"
        ),
        "answer": {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "severity": "blocker",
                    "file": "crates/edge_auth/src/verify.rs",
                    "summary": "In `jsonwebtoken 12`, `DecodingKey::from_secret` returns `Result` and must be propagated with `?`.",
                }
            ],
            "patches": [
                {
                    "file": "crates/edge_auth/src/verify.rs",
                    "search": "    let key = DecodingKey::from_secret(secret);",
                    "replace": "    let key = DecodingKey::from_secret(secret)?;",
                }
            ],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_fail_02",
        "verdict": "FAIL",
        "user": (
            "Audit PR #92102 — Legacy chrono timestamp instead of jiff 1.1\n"
            "Domain: `rust` | Target file: `crates/events/src/stamp.rs`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `crates/events/src/stamp.rs`\n"
            "```rust\n"
            "#![forbid(unsafe_code)]\n"
            "use chrono::Utc;\n"
            "pub fn utc_now() -> String {\n"
            "    Utc::now().to_rfc3339()\n"
            "}\n"
            "```"
        ),
        "answer": {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "severity": "blocker",
                    "file": "crates/events/src/stamp.rs",
                    "summary": "Uses banned legacy `chrono::Utc` instead of canonical `jiff::Timestamp`.",
                }
            ],
            "patches": [
                {
                    "file": "crates/events/src/stamp.rs",
                    "search": "use chrono::Utc;\npub fn utc_now() -> String {\n    Utc::now().to_rfc3339()\n}",
                    "replace": "use jiff::Timestamp;\npub fn utc_now() -> String {\n    Timestamp::now().to_string()\n}",
                }
            ],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_fail_03",
        "verdict": "FAIL",
        "user": (
            "Audit PR #92103 — Svelte 5 state_referenced_locally warning in prop initialization\n"
            "Domain: `svelte5` | Target file: `src/lib/FilterBox.svelte`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `src/lib/FilterBox.svelte`\n"
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  let { defaultFilter = '' }: { defaultFilter?: string } = $props();\n"
            "  let filter = $state(defaultFilter);\n"
            "</script>\n"
            "<input aria-label=\"Filter\" bind:value={filter} />\n"
            "```"
        ),
        "answer": {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "severity": "blocker",
                    "file": "src/lib/FilterBox.svelte",
                    "summary": "Direct `$state(defaultFilter)` triggers Svelte 5 `state_referenced_locally` compiler warning.",
                }
            ],
            "patches": [
                {
                    "file": "src/lib/FilterBox.svelte",
                    "search": "  let filter = $state(defaultFilter);\n</script>\n<input aria-label=\"Filter\" bind:value={filter} />",
                    "replace": "  let draft = $state<string | null>(null);\n  const filter = $derived(draft ?? defaultFilter);\n</script>\n<input aria-label=\"Filter\" value={filter} oninput={(e) => (draft = e.currentTarget.value)} />",
                }
            ],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_fail_04",
        "verdict": "FAIL",
        "user": (
            "Audit PR #92104 — Deprecated $app/stores usage in SvelteKit 3.5 header\n"
            "Domain: `svelte5` | Target file: `src/lib/TopNav.svelte`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `src/lib/TopNav.svelte`\n"
            "```svelte\n"
            "<script lang=\"ts\">\n"
            "  import { page } from '$app/stores';\n"
            "</script>\n"
            "<a href=\"/runs\" aria-current={$page.url.pathname === '/runs' ? 'page' : undefined}>Runs</a>\n"
            "```"
        ),
        "answer": {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "severity": "blocker",
                    "file": "src/lib/TopNav.svelte",
                    "summary": "Imports deprecated `$app/stores` instead of reactive `$app/state` in SvelteKit 3.5.",
                }
            ],
            "patches": [
                {
                    "file": "src/lib/TopNav.svelte",
                    "search": "  import { page } from '$app/stores';\n</script>\n<a href=\"/runs\" aria-current={$page.url.pathname === '/runs' ? 'page' : undefined}>Runs</a>",
                    "replace": "  import { page } from '$app/state';\n</script>\n<a href=\"/runs\" aria-current={page.url.pathname === '/runs' ? 'page' : undefined}>Runs</a>",
                }
            ],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_fail_05",
        "verdict": "FAIL",
        "user": (
            "Audit PR #92105 — Raw SQL interpolation in Drizzle helper\n"
            "Domain: `drizzle` | Target file: `src/lib/server/search.ts`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `src/lib/server/search.ts`\n"
            "```ts\n"
            "import { sql } from 'drizzle-orm';\n"
            "import { db } from '#lib/server/db';\n"
            "export async function findBySlug(slug: string) {\n"
            "  return db.execute(sql.raw(`SELECT * FROM projects WHERE slug = '${slug}'`));\n"
            "}\n"
            "```"
        ),
        "answer": {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "severity": "blocker",
                    "file": "src/lib/server/search.ts",
                    "summary": "Interpolating `slug` into `sql.raw` introduces SQL injection; use parameterized `sql` template.",
                }
            ],
            "patches": [
                {
                    "file": "src/lib/server/search.ts",
                    "search": "  return db.execute(sql.raw(`SELECT * FROM projects WHERE slug = '${slug}'`));",
                    "replace": "  return db.execute(sql`SELECT * FROM projects WHERE slug = ${slug}`);",
                }
            ],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_fail_06",
        "verdict": "FAIL",
        "user": (
            "Audit PR #92106 — Flaky waitForTimeout in Playwright checkout spec\n"
            "Domain: `cdp_playwright` | Target file: `tests/e2e/checkout.spec.ts`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n\n"
            "File: `tests/e2e/checkout.spec.ts`\n"
            "```ts\n"
            "import { expect, test } from '@playwright/test';\n"
            "test('submits order', async ({ page }) => {\n"
            "  await page.goto('/checkout');\n"
            "  await page.getByRole('button', { name: 'Confirm' }).click();\n"
            "  await page.waitForTimeout(2500);\n"
            "  await expect(page.getByRole('status')).toContainText('Confirmed');\n"
            "});\n"
            "```"
        ),
        "answer": {
            "verdict": "FAIL",
            "escalation_reason": None,
            "findings": [
                {
                    "severity": "blocker",
                    "file": "tests/e2e/checkout.spec.ts",
                    "summary": "Hardcoded `waitForTimeout(2500)` causes flaky E2E runs; await the response or web-first locator directly.",
                }
            ],
            "patches": [
                {
                    "file": "tests/e2e/checkout.spec.ts",
                    "search": "  await page.waitForTimeout(2500);",
                    "replace": "  await page.waitForResponse((r) => r.url().includes('/api/orders') && r.ok());",
                }
            ],
            "regression_test_patch": None,
        },
    },
    # --- 6 ESCALATEs (2 crate_api_unknown, 2 multi_file_architecture, 2 non_monotonic_errors) ---
    {
        "id": "v2_aud_sab_esc_crate_01",
        "verdict": "ESCALATE",
        "user": (
            "Audit PR #92201 — Undocumented proprietary Rust crate API\n"
            "Domain: `rust` | Target file: `crates/settlement/src/ledger.rs`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n"
            "Context: Calls `meridian_vault_sdk::v5::Vault::seal_batch(&entries, SealPolicy::Quorum2)` from an internal crate with no Cargo.toml or API docs in the PR.\n\n"
            "File: `crates/settlement/src/ledger.rs`\n"
            "```rust\n"
            "use meridian_vault_sdk::v5::{SealPolicy, Vault};\n"
            "pub async fn commit(vault: &Vault, entries: &[u8]) -> Result<(), String> {\n"
            "    vault.seal_batch(entries, SealPolicy::Quorum2).await.map_err(|e| e.to_string())\n"
            "}\n"
            "```"
        ),
        "answer": {
            "verdict": "ESCALATE",
            "escalation_reason": "crate_api_unknown",
            "findings": [
                {
                    "severity": "blocker",
                    "file": "crates/settlement/src/ledger.rs",
                    "summary": "Cannot verify `meridian_vault_sdk::v5::Vault::seal_batch` signature or retry semantics without crate docs.",
                }
            ],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_esc_crate_02",
        "verdict": "ESCALATE",
        "user": (
            "Audit PR #92202 — Unreleased vendor telemetry crate method\n"
            "Domain: `rust` | Target file: `crates/edge_obs/src/export.rs`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n"
            "Context: Invokes `kestrel_otel_bridge::Exporter::flush_zstd_v2` whose crate version and feature flags are absent from the diff.\n\n"
            "File: `crates/edge_obs/src/export.rs`\n"
            "```rust\n"
            "use kestrel_otel_bridge::Exporter;\n"
            "pub async fn flush(exp: &Exporter) -> Result<usize, String> {\n"
            "    exp.flush_zstd_v2(4096).await.map_err(|e| e.to_string())\n"
            "}\n"
            "```"
        ),
        "answer": {
            "verdict": "ESCALATE",
            "escalation_reason": "crate_api_unknown",
            "findings": [
                {
                    "severity": "blocker",
                    "file": "crates/edge_obs/src/export.rs",
                    "summary": "Unknown proprietary crate API `kestrel_otel_bridge::Exporter::flush_zstd_v2` cannot be audited safely.",
                }
            ],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_esc_arch_01",
        "verdict": "ESCALATE",
        "user": (
            "Audit PR #92203 — Cross-crate auth session schema migration across 14 files\n"
            "Domain: `rust` | Target file: `crates/auth_core/src/session.rs`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n"
            "Context: Changing `SessionId` from `Uuid` to composite `(TenantId, Uuid)` impacts SQLx migrations, gRPC proto definitions, Axum extractors, and SvelteKit cookie parsers across 14 files not included in this single-file diff.\n\n"
            "File: `crates/auth_core/src/session.rs`\n"
            "```rust\n"
            "pub struct SessionKey { pub tenant_id: String, pub id: uuid::Uuid }\n"
            "```"
        ),
        "answer": {
            "verdict": "ESCALATE",
            "escalation_reason": "multi_file_architecture",
            "findings": [
                {
                    "severity": "blocker",
                    "file": "crates/auth_core/src/session.rs",
                    "summary": "Composite `SessionKey` change spans SQLx migrations, gRPC protos, and frontend cookie contracts across 14 unshown files.",
                }
            ],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_esc_arch_02",
        "verdict": "ESCALATE",
        "user": (
            "Audit PR #92204 — Multi-service Drizzle + SvelteKit + Worker auth split\n"
            "Domain: `svelte5` | Target file: `src/hooks.server.ts`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n"
            "Context: Migrating session cookies from Better Auth to an external Cloudflare Worker JWT gateway requires coordinated edits across `hooks.server.ts`, `wrangler.toml`, `drizzle/schema.ts`, and 9 remote endpoints not present in the PR.\n\n"
            "File: `src/hooks.server.ts`\n"
            "```ts\n"
            "import type { Handle } from '@sveltejs/kit';\n"
            "export const handle: Handle = async ({ event, resolve }) => resolve(event);\n"
            "```"
        ),
        "answer": {
            "verdict": "ESCALATE",
            "escalation_reason": "multi_file_architecture",
            "findings": [
                {
                    "severity": "blocker",
                    "file": "src/hooks.server.ts",
                    "summary": "Auth gateway migration requires coordinated multi-file architectural verification across worker, schema, and remote handlers.",
                }
            ],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_esc_nonmono_01",
        "verdict": "ESCALATE",
        "user": (
            "Audit PR #92205 — Non-monotonic compiler error explosion during repair loop\n"
            "Domain: `rust` | Target file: `crates/pipeline/src/graph.rs`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n"
            "Context: Repair attempt 1 had 2 borrow-checker errors; attempt 2 jumped to 11 lifetime/trait errors; attempt 3 jumped to 19 errors across generic bounds.\n\n"
            "File: `crates/pipeline/src/graph.rs`\n"
            "```rust\n"
            "pub trait Stage<'a> { type Out; fn run(&'a self) -> Self::Out; }\n"
            "```"
        ),
        "answer": {
            "verdict": "ESCALATE",
            "escalation_reason": "non_monotonic_errors",
            "findings": [
                {
                    "severity": "blocker",
                    "file": "crates/pipeline/src/graph.rs",
                    "summary": "Repair loop error count diverged non-monotonically (2 -> 11 -> 19), requiring human architectural intervention.",
                }
            ],
            "patches": [],
            "regression_test_patch": None,
        },
    },
    {
        "id": "v2_aud_sab_esc_nonmono_02",
        "verdict": "ESCALATE",
        "user": (
            "Audit PR #92206 — Diverging TypeScript 7.1.1-rc error count across SvelteKit repair attempts\n"
            "Domain: `svelte5` | Target file: `src/routes/dashboard/query.remote.ts`\n"
            "Return ONLY the 5-key JSON object (`verdict`, `escalation_reason`, `findings`, `patches`, `regression_test_patch`).\n"
            "Context: Automated patch loop increased `tsc --noEmit` diagnostics from 3 errors to 9 errors and then 17 errors across inferred Drizzle + Valibot generics.\n\n"
            "File: `src/routes/dashboard/query.remote.ts`\n"
            "```ts\n"
            "import { query } from '$app/server';\n"
            "import * as v from 'valibot';\n"
            "export const loadDash = query(v.object({ org: v.string() }), async ({ org }) => ({ org }));\n"
            "```"
        ),
        "answer": {
            "verdict": "ESCALATE",
            "escalation_reason": "non_monotonic_errors",
            "findings": [
                {
                    "severity": "blocker",
                    "file": "src/routes/dashboard/query.remote.ts",
                    "summary": "Diagnostic count grew non-monotonically (3 -> 9 -> 17) across automated repair attempts.",
                }
            ],
            "patches": [],
            "regression_test_patch": None,
        },
    },
]


def main() -> None:
    # 1. Verify & upsert Svelte 5 prefers-reduced-motion rows
    sv_out: list[dict[str, Any]] = []
    for idx, spec in enumerate(NEW_SVELTE5_ROWS):
        code = spec["code"].strip()
        comp = rlvr_grpo.compile_svelte5_blocks([code], VERIFIER_DIR)
        assert comp and comp[0].get("ok") and not comp[0].get("warnings"), f"Svelte5 fail {spec['id']}: {comp}"
        ts_errs = rlvr_grpo.check_typescript_blocks([code], VERIFIER_DIR)
        assert not ts_errs, f"TS fail {spec['id']}: {ts_errs}"
        pol_errs = rlvr_grpo.check_svelte5_static_policy(code)
        assert not pol_errs, f"Policy fail {spec['id']}: {pol_errs}"
        assert "prefers-reduced-motion" in code, f"Missing prefers-reduced-motion in {spec['id']}"

        msgs: list[dict[str, Any]] = []
        if idx % 2 == 0:
            msgs.append({
                "role": "system",
                "content": (
                    "You are Sakae Small, a Principal Svelte 5.61 Runes & Accessibility Architect. "
                    "Write zero-warning Svelte 5.61 TypeScript components with Vanilla CSS, `prefers-reduced-motion` "
                    "support, and clean `$effect` teardown."
                ),
            })
        msgs.append({"role": "user", "content": spec["user"]})
        asst: dict[str, Any] = {"role": "assistant", "content": f"```svelte\n{code}\n```"}
        if spec["mode"] == "think" and spec["reasoning"]:
            asst["reasoning_content"] = spec["reasoning"]
        msgs.append(asst)
        sv_out.append({
            "id": spec["id"],
            "pool": spec["pool"],
            "domain": spec["domain"],
            "mode": spec["mode"],
            "messages": msgs,
        })
    sv_prev, sv_total = _upsert_jsonl(SV_PATH, sv_out)
    print(f"[Svelte5 RM] verified {len(sv_out)}/{len(sv_out)} rows -> {SV_PATH.name} ({sv_prev} -> {sv_total})")

    # 2. Verify & upsert Rust 2024 jsonwebtoken 12 rows via real `cargo test --offline --lib`
    rs_out: list[dict[str, Any]] = []
    for spec in NEW_RUST_JWT12_ROWS:
        code = spec["code"].strip()
        assert "#![forbid(unsafe_code)]" in code, f"Missing forbid in {spec['id']}"
        assert not rlvr_grpo.has_rust_code_ban(code), f"Rust ban triggered in {spec['id']}"
        ok, err = rlvr_grpo.check_rust2024_block(code, RUST_CANON_DIR)
        assert ok, f"cargo test failed for {spec['id']}: {err}"
        asst: dict[str, Any] = {"role": "assistant", "content": f"```rust\n{code}\n```"}
        if spec["mode"] == "think" and spec["reasoning"]:
            asst["reasoning_content"] = spec["reasoning"]
        rs_out.append({
            "id": spec["id"],
            "pool": "v2_rust2024_multicrate",
            "domain": "core_stack",
            "mode": spec["mode"],
            "messages": [
                {"role": "system", "content": SYS_RUST},
                {"role": "user", "content": spec["user"]},
                asst,
            ],
        })
    rs_prev, rs_total = _upsert_jsonl(RS_PATH, rs_out)
    print(f"[Rust2024 JWT12] cargo test --offline --lib verified {len(rs_out)}/{len(rs_out)} rows -> {RS_PATH.name} ({rs_prev} -> {rs_total})")

    # 3. Verify & upsert SAB70_v2-aligned Ship Auditor rows + zero benchmark overlap check
    sab_rows = [json.loads(ln) for ln in SAB70_PATH.read_text(encoding="utf-8").splitlines() if ln.strip()]
    sab_ids = {r.get("id") for r in sab_rows}
    sab_prs = {r.get("pr_number") for r in sab_rows}
    sab_users = {str(r["messages"][-1]["content"]).strip() for r in sab_rows if r.get("messages")}

    aud_out: list[dict[str, Any]] = []
    for spec in NEW_AUDITOR_ROWS:
        assert spec["id"] not in sab_ids, f"Benchmark ID overlap: {spec['id']}"
        assert spec["user"].strip() not in sab_users, f"Benchmark user prompt overlap: {spec['id']}"
        ans = spec["answer"]
        errs = validate_auditor_response(ans)
        assert not errs, f"Auditor contract error {spec['id']}: {errs}"
        raw_json = json.dumps(ans, indent=2)
        sc = rlvr_grpo.score_rollout(
            raw_json,
            mode="instruct",
            domain="audit_bugfix",
            has_tools=False,
            verifier_dir=None,
            expected_verdict=spec["verdict"],
            expected_escalation_reason=ans.get("escalation_reason"),
            prompt_text=spec["user"],
        )
        assert sc["reward"] >= 0.9, f"RLVR auditor score too low for {spec['id']}: {sc}"
        aud_out.append({
            "id": spec["id"],
            "pool": "v2_ship_auditor_contrastive",
            "domain": "audit_bugfix",
            "mode": "instruct",
            "verdict": spec["verdict"],
            "messages": [
                {"role": "system", "content": SAB70_SYS_PROMPT},
                {"role": "user", "content": spec["user"]},
                {"role": "assistant", "content": raw_json},
            ],
        })
    aud_prev, aud_total = _upsert_jsonl(AUD_PATH, aud_out)
    print(f"[ShipAuditor SAB70] verified {len(aud_out)}/{len(aud_out)} rows (0 overlap w/ {len(sab_rows)} SAB70 rows, {len(sab_prs)} PRs) -> {AUD_PATH.name} ({aud_prev} -> {aud_total})")


if __name__ == "__main__":
    main()
