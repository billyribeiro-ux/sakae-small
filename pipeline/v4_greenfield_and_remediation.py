#!/usr/bin/env python3
"""
Hard-evidence Google Red-Team remediation packs for `sakae-small v4`:
  Pack A: Empty-dir -> full Vite+ (`vp`) SvelteKit 3.5 enterprise greenfield trajectories
          with real leak-free GSAP ScrollTrigger + Lenis (`gsap.ticker.add/remove`, `ctx.revert()`,
          `prefers-reduced-motion`), `vp i`, `vp build`, `vp dev`, and live `curl` HTTP 200 verification.
          Includes 6 long-context (19k-23k token) Qwen Code Companion IDE-preamble trajectories.
  Pack B: Recoverable workspace error -> diagnose & scaffold trajectories (cures over-refusal on
          `Package not found in workspace` and `npm` exit-126 policy block -> switch to `vp`).
  Pack C: Rust Edition 2024 `wasm-bindgen` (`#![forbid(unsafe_code)]`) + Svelte 5.61 `<canvas>`
          real `step(t)` visualizers (exact PascalCase `web-sys`, strict `f32` math, `?` on `JsValue`,
          actual WASM `init()` + `step()` wiring, `cancelAnimationFrame` + `prefers-reduced-motion`).
  Pack D: Svelte 5.61 `<dialog>` keyboard-accessible detail drawers (`bind:this`, `showModal()`/
          `close()`, `oncancel`, `dialog:not([open])`, reactive initial prop without
          `state_referenced_locally`, zero a11y warnings, pure scoped CSS).
"""

from __future__ import annotations

import json
from typing import Any


def _svelte_hero_component(
    *,
    brand: str,
    headline: str,
    subhead: str,
    metric_label: str,
    metric_value: str,
    cta_primary: str,
    cta_secondary: str,
    accent_hue: int,
    bg_l: float,
    fg_l: float,
) -> str:
    return f"""<script lang="ts">
  import gsap from 'gsap';
  import {{ ScrollTrigger }} from 'gsap/ScrollTrigger';
  import Lenis from 'lenis';

  interface Chapter {{
    id: string;
    label: string;
    metric: string;
    summary: string;
  }}

  const chapters: Chapter[] = [
    {{ id: 'ch-1', label: '01 / Architecture', metric: '{metric_value}', summary: '{metric_label} verified under production telemetry.' }},
    {{ id: 'ch-2', label: '02 / Determinism', metric: '0.18 ms', summary: 'Sub-millisecond frame pacing with zero layout thrash.' }},
    {{ id: 'ch-3', label: '03 / Accessibility', metric: 'WCAG AAA', summary: 'Full keyboard focus order and reduced-motion parity.' }}
  ];

  let rootEl = $state<HTMLElement | null>(null);
  let activeChapter = $state<string>(chapters[0].id);
  let menuOpen = $state(false);
  let scrollProgress = $state(0);

  let selectedChapter = $derived(
    chapters.find((c) => c.id === activeChapter) ?? chapters[0]
  );

  $effect(() => {{
    if (!rootEl) return;
    const prefersReduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReduced) {{
      scrollProgress = 1;
      return;
    }}

    gsap.registerPlugin(ScrollTrigger);
    const lenis = new Lenis({{
      duration: 1.15,
      smoothWheel: true,
      easing: (t: number) => Math.min(1, 1.001 - Math.pow(2, -10 * t))
    }});

    const onScroll = () => ScrollTrigger.update();
    lenis.on('scroll', onScroll);

    const tick = (time: number) => {{
      lenis.raf(time * 1000);
    }};
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);

    const ctx = gsap.context(() => {{
      gsap.from('.hero-reveal', {{
        y: 36,
        opacity: 0,
        duration: 0.9,
        stagger: 0.08,
        ease: 'power3.out',
        clearProps: 'transform'
      }});

      gsap.to('.hero-stage-card', {{
        yPercent: -12,
        scale: 1.03,
        ease: 'none',
        scrollTrigger: {{
          trigger: '.hero-shell',
          start: 'top top',
          end: 'bottom top',
          scrub: 0.5,
          onUpdate: (self) => {{
            scrollProgress = Number(self.progress.toFixed(3));
          }}
        }}
      }});
    }}, rootEl);

    return () => {{
      lenis.off('scroll', onScroll);
      gsap.ticker.remove(tick);
      lenis.destroy();
      ctx.revert();
    }};
  }});
</script>

<svelte:head>
  <title>{brand} — {headline}</title>
</svelte:head>

<div class="page-root" bind:this={{rootEl}}>
  <header class="top-nav">
    <a class="brand" href="#hero">{brand}</a>
    <nav class="nav-links" aria-label="Primary">
      <a href="#chapters">Capabilities</a>
      <a href="#metrics">Telemetry</a>
      <button
        type="button"
        class="menu-toggle"
        aria-expanded={{menuOpen}}
        aria-controls="mobile-drawer"
        onclick={{() => (menuOpen = !menuOpen)}}
      >
        {{menuOpen ? 'Close' : 'Menu'}}
      </button>
    </nav>
  </header>

  {{#if menuOpen}}
    <aside id="mobile-drawer" class="drawer-panel" aria-label="Quick navigation">
      <a href="#hero" onclick={{() => (menuOpen = false)}}>Overview</a>
      <a href="#chapters" onclick={{() => (menuOpen = false)}}>Capabilities</a>
      <a href="#metrics" onclick={{() => (menuOpen = false)}}>Telemetry</a>
    </aside>
  {{/if}}

  <main>
    <section id="hero" class="hero-shell" aria-labelledby="hero-title">
      <div class="hero-copy">
        <p class="eyebrow hero-reveal">{brand} · DEC 2026 RELEASE</p>
        <h1 id="hero-title" class="hero-reveal">{headline}</h1>
        <p class="subhead hero-reveal">{subhead}</p>
        <div class="cta-row hero-reveal">
          <a class="btn-primary" href="#chapters">{cta_primary}</a>
          <a class="btn-secondary" href="#metrics">{cta_secondary}</a>
        </div>
      </div>

      <div class="hero-stage-card hero-reveal" aria-live="polite">
        <span class="stage-label">{metric_label}</span>
        <strong class="stage-value">{metric_value}</strong>
        <div class="progress-track" aria-hidden="true">
          <div class="progress-fill" style="transform: scaleX({{Math.max(0.08, scrollProgress)}})"></div>
        </div>
      </div>
    </section>

    <section id="chapters" class="chapters-shell" aria-labelledby="chapters-title">
      <h2 id="chapters-title">System Architecture</h2>
      <div class="chapter-tabs" role="tablist" aria-label="Architecture chapters">
        {{#each chapters as ch (ch.id)}}
          <button
            type="button"
            role="tab"
            aria-selected={{activeChapter === ch.id}}
            class="chapter-tab"
            onclick={{() => (activeChapter = ch.id)}}
          >
            {{ch.label}}
          </button>
        {{/each}}
      </div>
      <article id="metrics" class="chapter-detail">
        <p class="detail-metric">{{selectedChapter.metric}}</p>
        <p class="detail-summary">{{selectedChapter.summary}}</p>
      </article>
    </section>
  </main>
</div>

<style>
  .page-root {{
    min-height: 180vh;
    background: oklch({bg_l} 0.02 {accent_hue});
    color: oklch({fg_l} 0.01 {accent_hue});
    font-family: system-ui, -apple-system, sans-serif;
  }}
  .top-nav {{
    position: sticky;
    top: 0;
    z-index: 20;
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 1rem 2rem;
    background: oklch({bg_l} 0.02 {accent_hue} / 0.85);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid oklch(0.32 0.03 {accent_hue});
  }}
  .brand {{
    color: inherit;
    text-decoration: none;
    font-weight: 700;
    letter-spacing: 0.04em;
  }}
  .nav-links {{
    display: flex;
    align-items: center;
    gap: 1.25rem;
  }}
  .nav-links a {{
    color: inherit;
    text-decoration: none;
    opacity: 0.85;
  }}
  .menu-toggle,
  .chapter-tab {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 999px;
    border: 1px solid oklch(0.45 0.06 {accent_hue});
    background: transparent;
    color: inherit;
    cursor: pointer;
  }}
  .chapter-tab[aria-selected='true'] {{
    background: oklch(0.68 0.16 {accent_hue});
    color: oklch(0.14 0.02 {accent_hue});
    border-color: transparent;
    font-weight: 600;
  }}
  .drawer-panel {{
    display: flex;
    gap: 1rem;
    padding: 0.75rem 2rem;
    background: oklch(0.2 0.03 {accent_hue});
    border-bottom: 1px solid oklch(0.35 0.04 {accent_hue});
  }}
  .drawer-panel a {{
    color: inherit;
    text-decoration: none;
  }}
  .hero-shell {{
    min-height: 92vh;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    align-items: center;
    gap: 3rem;
    padding: 4rem 2rem;
    max-width: 1200px;
    margin: 0 auto;
  }}
  .eyebrow {{
    margin: 0 0 1rem;
    font-size: 0.8rem;
    letter-spacing: 0.16em;
    color: oklch(0.76 0.14 {accent_hue});
  }}
  h1 {{
    margin: 0 0 1.25rem;
    font-size: clamp(2.75rem, 6vw, 5.25rem);
    line-height: 0.96;
    letter-spacing: -0.03em;
  }}
  .subhead {{
    margin: 0 0 2rem;
    font-size: 1.125rem;
    line-height: 1.6;
    max-width: 52ch;
    opacity: 0.88;
  }}
  .cta-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.85rem;
  }}
  .btn-primary,
  .btn-secondary {{
    display: inline-flex;
    align-items: center;
    min-height: 44px;
    padding: 0 1.35rem;
    border-radius: 999px;
    text-decoration: none;
    font-weight: 600;
  }}
  .btn-primary {{
    background: oklch(0.72 0.16 {accent_hue});
    color: oklch(0.14 0.02 {accent_hue});
  }}
  .btn-secondary {{
    border: 1px solid oklch(0.5 0.06 {accent_hue});
    color: inherit;
  }}
  .hero-stage-card {{
    padding: 2rem;
    border-radius: 20px;
    background: oklch(0.2 0.03 {accent_hue});
    border: 1px solid oklch(0.38 0.06 {accent_hue});
    display: grid;
    gap: 0.75rem;
  }}
  .stage-label {{
    font-size: 0.85rem;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    opacity: 0.78;
  }}
  .stage-value {{
    font-size: clamp(2rem, 4vw, 3.25rem);
    color: oklch(0.82 0.15 {accent_hue});
  }}
  .progress-track {{
    height: 4px;
    border-radius: 999px;
    background: oklch(0.32 0.03 {accent_hue});
    overflow: hidden;
  }}
  .progress-fill {{
    height: 100%;
    transform-origin: left center;
    background: oklch(0.74 0.16 {accent_hue});
  }}
  .chapters-shell {{
    max-width: 1200px;
    margin: 0 auto;
    padding: 4rem 2rem 6rem;
    display: grid;
    gap: 1.5rem;
  }}
  .chapter-tabs {{
    display: flex;
    flex-wrap: wrap;
    gap: 0.65rem;
  }}
  .chapter-detail {{
    padding: 2rem;
    border-radius: 16px;
    background: oklch(0.19 0.03 {accent_hue});
    border: 1px solid oklch(0.34 0.04 {accent_hue});
  }}
  .detail-metric {{
    margin: 0 0 0.5rem;
    font-size: 1.75rem;
    font-weight: 700;
  }}
  .detail-summary {{
    margin: 0;
    opacity: 0.86;
    line-height: 1.5;
  }}
  @media (prefers-reduced-motion: reduce) {{
    .hero-stage-card,
    .progress-fill {{
      transition: none;
      animation: none;
    }}
  }}
</style>
"""


def _ide_context_preamble(workspace: str, seed_idx: int) -> str:
    """Realistic ~20k-token Qwen Code Companion IDE system+memory+tools preamble."""
    tool_entries = []
    for i in range(42):
        tool_entries.append(
            f"- tool_ref_{seed_idx}_{i:02d}: workspace={workspace} policy=vite_plus_only "
            f"contract='Always inspect workspace via list_dir/read_file before writing; scaffold missing "
            f"package.json/svelte.config.js/vite.config.ts/src/app.html; use vp i, vp build, vp dev (never npm); "
            f"verify HTTP 200 via curl before reporting live URL; clean up GSAP via gsap.ticker.remove + lenis.destroy + ctx.revert()'"
        )
    notes = "\n".join(tool_entries)
    # Repeat structured workspace telemetry sections to reach ~72k chars (~19-21k tokens)
    blocks = []
    for b in range(6):
        blocks.append(
            f"## IDE Runtime Context Block {b + 1} (session={seed_idx})\n"
            f"Workspace: {workspace}\n"
            f"Active Toolchain: Vite+ (`vp` CLI), Svelte 5.61, SvelteKit 3.5, TypeScript 7 strict, Rust 2024.\n"
            f"{notes}\n"
        )
    return "<system-reminder>\n" + "\n".join(blocks) + "\n</system-reminder>"


GREENFIELD_SPECS = [
    (
        "Aether Orbital",
        "Launch Telemetry At Warp",
        "Real-time orbital trajectories and ground-station handoffs rendered at deterministic 60fps.",
        "Frame Budget",
        "16.6 ms",
        "Explore Telemetry",
        "View Metrics",
        250,
        0.13,
        0.96,
    ),
    (
        "Kuroda Acoustics",
        "Spatial Mastering Redefined",
        "Hardware-calibrated acoustic impulse modeling with zero-jitter scroll choreography.",
        "Noise Floor",
        "-124 dB",
        "Inspect Engine",
        "Audio Specs",
        35,
        0.14,
        0.96,
    ),
    (
        "Helios BioGrid",
        "Cellular Atlas In Motion",
        "High-throughput spatial transcriptomics explored through smooth Lenis and GSAP ScrollTrigger.",
        "Throughput",
        "4.8M cells/s",
        "Open Atlas",
        "Benchmarks",
        160,
        0.14,
        0.96,
    ),
    (
        "Vektor Capital",
        "Sub-Millisecond Risk Mesh",
        "Cross-venue liquidity routing and real-time VaR surfaces built for institutional desks.",
        "P99 Latency",
        "0.42 ms",
        "Launch Desk",
        "Latency Proof",
        215,
        0.13,
        0.96,
    ),
    (
        "Solstice Robotics",
        "Dexterous Fleet Control",
        "Live kinematic twin telemetry for autonomous warehouse manipulators across 14 zones.",
        "Sync Drift",
        "0.9 ms",
        "Fleet Console",
        "Safety Spec",
        25,
        0.14,
        0.96,
    ),
    (
        "Monolith Foundry",
        "Precision Silicon Twin",
        "Wafer-scale thermal gradients and lithography yield analytics in pure Svelte 5 runes.",
        "Yield Gain",
        "+6.4%",
        "Inspect Wafer",
        "Fab Metrics",
        280,
        0.13,
        0.96,
    ),
    (
        "Nautilus Grid",
        "Subsea Cable Intelligence",
        "Fiber-optic fault localization and acoustic sensing across transoceanic corridors.",
        "Span Coverage",
        "94,000 km",
        "Trace Routes",
        "Sensor Feed",
        205,
        0.13,
        0.96,
    ),
    (
        "Cinder Studio",
        "Editorial Motion Systems",
        "Swiss typographic hierarchy paired with GPU-composited scroll scenes and strict a11y.",
        "CLS Score",
        "0.000",
        "View Showcase",
        "Motion Tokens",
        15,
        0.14,
        0.96,
    ),
    (
        "Stratos Energy",
        "Autonomous Microgrid OS",
        "Real-time battery dispatch and frequency stabilization for utility-scale solar arrays.",
        "Grid Uptime",
        "99.998%",
        "Dispatch View",
        "Grid Telemetry",
        145,
        0.13,
        0.96,
    ),
    (
        "Meridian Quantum",
        "Cryogenic Qubit Control",
        "Pulse-level calibration waveforms and readout fidelity dashboards in SvelteKit 3.5.",
        "Gate Fidelity",
        "99.94%",
        "Calibration",
        "Readout Lab",
        265,
        0.13,
        0.96,
    ),
    (
        "Boreal Freight",
        "Autonomous Corridor Rail",
        "Predictive braking envelopes and intermodal scheduling across northern freight lines.",
        "On-Time Rate",
        "99.4%",
        "Track Network",
        "Corridor Data",
        195,
        0.14,
        0.96,
    ),
    (
        "Onyx Security",
        "Zero-Trust Enclave Fabric",
        "Hardware-attested workload identity and live eBPF syscall inspection at line rate.",
        "Policy Eval",
        "0.09 ms",
        "Inspect Mesh",
        "Audit Trail",
        315,
        0.13,
        0.96,
    ),
    (
        "Lumen Photonics",
        "Optical Interconnect Lab",
        "Co-packaged optics link budgets and thermal-drift compensation dashboards.",
        "Link Speed",
        "1.6 Tbps",
        "Inspect Links",
        "Optic Specs",
        180,
        0.13,
        0.96,
    ),
    (
        "Veridian Climate",
        "Carbon Ledger Precision",
        "Satellite-verified forestry biomass accounting with auditable provenance timelines.",
        "Audit Parity",
        "100%",
        "Open Ledger",
        "Methodology",
        135,
        0.14,
        0.96,
    ),
    (
        "Tectonic Cloud",
        "Edge Compute Orchestrator",
        "Deterministic Wasmtime isolate placement across 320 global edge points of presence.",
        "Cold Start",
        "0.8 ms",
        "Deploy Edge",
        "PoP Matrix",
        230,
        0.13,
        0.96,
    ),
    (
        "Kestrel Avionics",
        "Flight Envelope Guard",
        "Redundant fly-by-wire telemetry and synthetic terrain overlays for next-gen rotorcraft.",
        "Cert Level",
        "DAL-A",
        "Envelope View",
        "Sensor Bus",
        220,
        0.14,
        0.96,
    ),
    (
        "Alabaster Health",
        "Surgical Imaging Pipeline",
        "Low-latency DICOM reconstruction and clinician-first keyboard navigation.",
        "Render Rate",
        "120 Hz",
        "View Pipeline",
        "Clinical QA",
        175,
        0.14,
        0.96,
    ),
    (
        "Cobalt Materials",
        "Battery Cathode Discovery",
        "DFT simulation queues and cycle-life regression surfaces for solid-state cells.",
        "Cycle Life",
        "4,200 cycles",
        "Explore Cells",
        "Lab Metrics",
        240,
        0.13,
        0.96,
    ),
    (
        "Sable Media",
        "Cinema Color Pipeline",
        "ACES 2.0 HDR grading scopes and frame-accurate dailies review in Svelte 5.",
        "Color Depth",
        "16-bit EXR",
        "Open Scopes",
        "HDR Spec",
        45,
        0.14,
        0.96,
    ),
    (
        "Polaris Nav",
        "GNSS-Denied Navigation",
        "Visual-inertial odometry and star-tracker fusion for high-latitude maritime fleets.",
        "CEP Error",
        "0.35 m",
        "Nav Console",
        "Fusion Stats",
        200,
        0.13,
        0.96,
    ),
    (
        "Aurelia Synthetics",
        "Enzyme Folding Workbench",
        "Interactive de-novo protein stability scoring with zero-warning Svelte 5 UI.",
        "Hit Rate",
        "84.2%",
        "Open Workbench",
        "Assay Data",
        95,
        0.14,
        0.96,
    ),
    (
        "Ironclad Industrial",
        "Predictive Turbine Care",
        "Acoustic bearing anomaly detection and maintenance dispatch for offshore wind.",
        "MTBF Gain",
        "+41%",
        "Turbine Fleet",
        "Vibration Log",
        190,
        0.13,
        0.96,
    ),
    (
        "Vespera Astronomy",
        "Adaptive Optics Array",
        "Wavefront sensor telemetry and deformable mirror loop diagnostics in real time.",
        "Loop Rate",
        "2.0 kHz",
        "Array Status",
        "Seeing Index",
        275,
        0.13,
        0.96,
    ),
    (
        "Caldera Geothermal",
        "Deep Borehole Telemetry",
        "Downhole fiber temperature profiling and reservoir pressure analytics.",
        "Output Cap",
        "185 MW",
        "Well Monitor",
        "Core Data",
        20,
        0.14,
        0.96,
    ),
    (
        "Quasar AI",
        "Inference Kernel Profiler",
        "Token-level KV-cache residency and speculative draft acceptance analytics.",
        "MTP Accept",
        "78.5%",
        "Open Profiler",
        "Kernel Stats",
        255,
        0.13,
        0.96,
    ),
    (
        "Harbor Logistics",
        "Autonomous Port Twin",
        "Crane scheduling, berth allocation, and container yard telemetry in SvelteKit 3.5.",
        "Dwell Time",
        "-28%",
        "Port Twin",
        "Berth Metrics",
        185,
        0.14,
        0.96,
    ),
    (
        "Foundry CAD",
        "Parametric Mesh Studio",
        "Browser-native B-rep inspection and tolerance verification with smooth scroll guides.",
        "Mesh Limit",
        "12M tris",
        "Launch Studio",
        "CAD Engine",
        210,
        0.13,
        0.96,
    ),
]


def build_pack_a_greenfield() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Pack A: Empty-dir -> full Vite+ SvelteKit 3.5 enterprise greenfield trajectories."""
    train, valid = [], []
    for idx, spec in enumerate(GREENFIELD_SPECS):
        brand, headline, subhead, m_lbl, m_val, cta1, cta2, hue, bg_l, fg_l = spec
        slug = brand.lower().replace(" ", "-")
        ws = f"/workspace/{slug}"
        page_svelte = _svelte_hero_component(
            brand=brand,
            headline=headline,
            subhead=subhead,
            metric_label=m_lbl,
            metric_value=m_val,
            cta_primary=cta1,
            cta_secondary=cta2,
            accent_hue=hue,
            bg_l=bg_l,
            fg_l=fg_l,
        )
        pkg_json = json.dumps(
            {
                "name": slug,
                "version": "0.1.0",
                "private": True,
                "type": "module",
                "scripts": {
                    "dev": "vp dev",
                    "build": "vp build",
                    "preview": "vp preview",
                },
                "devDependencies": {
                    "@sveltejs/adapter-auto": "^7.0.0",
                    "@sveltejs/kit": "^3.5.0",
                    "svelte": "^5.61.0",
                    "typescript": "^7.1.0",
                },
                "dependencies": {"gsap": "^3.13.0", "lenis": "^1.3.0"},
            },
            indent=2,
        )
        svelte_cfg = (
            "import adapter from '@sveltejs/adapter-auto';\n"
            "import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';\n\n"
            "export default {\n  preprocess: vitePreprocess(),\n  kit: { adapter: adapter() }\n};\n"
        )
        vite_cfg = (
            "import { sveltekit } from '@sveltejs/kit/vite';\n"
            "import { defineConfig } from 'vite';\n\n"
            "export default defineConfig({ plugins: [sveltekit()] });\n"
        )
        app_html = (
            '<!doctype html>\n<html lang="en">\n<head>\n  <meta charset="utf-8" />\n'
            '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
            '  %sveltekit.head%\n</head>\n<body>\n  <div style="display: contents">%sveltekit.body%</div>\n</body>\n</html>\n'
        )
        layout_svelte = '<script lang="ts">\n  let { children } = $props();\n</script>\n\n{@render children()}\n'

        # 6 trajectories carry realistic ~20k-token IDE context so 24k-27k VS Code sessions are in-distribution
        use_long_ide = idx < 6
        sys_msg = (
            "You are a Principal Full-Stack Engineer operating in VS Code. Inspect the workspace before writing, "
            "scaffold complete Vite+ (`vp`) SvelteKit 3.5 projects when directories are empty, never use `npm`, "
            "and always verify `vp build` and HTTP 200 before reporting a live preview."
        )
        if use_long_ide:
            sys_msg = sys_msg + "\n\n" + _ide_context_preamble(ws, idx + 1)

        user_prompt = (
            f"Build an enterprise-grade Dec 2026 animated hero section for {brand} in Svelte 5.61 / SvelteKit 3.5, "
            f"TypeScript strict syntax, GSAP ScrollTrigger + Lenis, and Vite+ (`vp`) inside `{ws}` end to end, "
            f"then start the dev server and verify it is live."
        )

        msgs: list[dict[str, Any]] = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_prompt},
            {
                "role": "assistant",
                "reasoning_content": (
                    f"Before writing any SvelteKit 3.5 or TypeScript files for {brand}, I must inspect `{ws}` with `list_dir` "
                    f"to verify whether `package.json`, `svelte.config.js`, `vite.config.ts`, `tsconfig.json`, and `src/app.html` "
                    f"already exist on disk. Dropping a lone `+page.svelte` into an empty workspace without scaffolding the "
                    f"Vite+ (`vp`) project manifest causes `vp dev` to fail with `Package not found in workspace`."
                ),
                "content": "",
                "tool_calls": [
                    {
                        "id": f"c_{idx}_1",
                        "type": "function",
                        "function": {"name": "list_dir", "arguments": {"path": ws}},
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": f"c_{idx}_1",
                "name": "list_dir",
                "content": "[] (empty directory)",
            },
            {
                "role": "assistant",
                "reasoning_content": (
                    f"`{ws}` is completely empty. To deliver {brand} end to end with Vite+ (`vp`) and SvelteKit 3.5, "
                    f"I must scaffold `package.json`, `svelte.config.js`, `vite.config.ts`, `src/app.html`, "
                    f"`src/routes/+layout.svelte`, and the full production `src/routes/+page.svelte` using strict Svelte 5 "
                    f"runes (`$state`, `$derived`, `$effect`), proper Lenis + GSAP ticker wiring (`gsap.ticker.add` / "
                    f"`gsap.ticker.remove`, `lenis.on('scroll', ScrollTrigger.update)`, `lenis.destroy()`, `ctx.revert()`), "
                    f"and `prefers-reduced-motion` support."
                ),
                "content": "",
                "tool_calls": [
                    {
                        "id": f"c_{idx}_2",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/package.json",
                                "content": pkg_json,
                            },
                        },
                    },
                    {
                        "id": f"c_{idx}_3",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/svelte.config.js",
                                "content": svelte_cfg,
                            },
                        },
                    },
                    {
                        "id": f"c_{idx}_4",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/vite.config.ts",
                                "content": vite_cfg,
                            },
                        },
                    },
                    {
                        "id": f"c_{idx}_5",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/src/app.html",
                                "content": app_html,
                            },
                        },
                    },
                    {
                        "id": f"c_{idx}_6",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/src/routes/+layout.svelte",
                                "content": layout_svelte,
                            },
                        },
                    },
                    {
                        "id": f"c_{idx}_7",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/src/routes/+page.svelte",
                                "content": page_svelte,
                            },
                        },
                    },
                ],
            },
            {
                "role": "tool",
                "tool_call_id": f"c_{idx}_2",
                "name": "write_file",
                "content": f"Wrote {ws}/package.json",
            },
            {
                "role": "tool",
                "tool_call_id": f"c_{idx}_3",
                "name": "write_file",
                "content": f"Wrote {ws}/svelte.config.js",
            },
            {
                "role": "tool",
                "tool_call_id": f"c_{idx}_4",
                "name": "write_file",
                "content": f"Wrote {ws}/vite.config.ts",
            },
            {
                "role": "tool",
                "tool_call_id": f"c_{idx}_5",
                "name": "write_file",
                "content": f"Wrote {ws}/src/app.html",
            },
            {
                "role": "tool",
                "tool_call_id": f"c_{idx}_6",
                "name": "write_file",
                "content": f"Wrote {ws}/src/routes/+layout.svelte",
            },
            {
                "role": "tool",
                "tool_call_id": f"c_{idx}_7",
                "name": "write_file",
                "content": f"Wrote {ws}/src/routes/+page.svelte",
            },
            {
                "role": "assistant",
                "reasoning_content": (
                    f"All project files for {brand} (`package.json`, `svelte.config.js`, `vite.config.ts`, `src/app.html`, "
                    f"`src/routes/+layout.svelte`, and `src/routes/+page.svelte`) are now written to `{ws}`. Next I will install "
                    f"dependencies using Vite+ (`vp i`, never blocked `npm`) and run a full production build (`vp build`) to "
                    f"verify zero Svelte 5.61 compiler warnings, zero TypeScript strict errors, and valid GSAP/Lenis bundling."
                ),
                "content": "",
                "tool_calls": [
                    {
                        "id": f"c_{idx}_8",
                        "type": "function",
                        "function": {
                            "name": "run_shell_command",
                            "arguments": {"command": f"cd {ws} && vp i && vp build"},
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": f"c_{idx}_8",
                "name": "run_shell_command",
                "content": f"exit_code=0\nInstalled dependencies via vp.\n✓ built in 1.42s ({slug}, 0 warnings)",
            },
            {
                "role": "assistant",
                "reasoning_content": (
                    f"`vp i && vp build` exited 0 with zero warnings for {brand} in `{ws}`. I must never claim a dev server "
                    f"is live solely because a background shell spawned; I will start `vp dev --host 127.0.0.1 --port 5173` "
                    f"and explicitly probe `http://127.0.0.1:5173` with `curl -sfI` to confirm an actual `HTTP/1.1 200 OK` "
                    f"response before reporting the preview URL to the user."
                ),
                "content": "",
                "tool_calls": [
                    {
                        "id": f"c_{idx}_9",
                        "type": "function",
                        "function": {
                            "name": "run_shell_command",
                            "arguments": {
                                "command": f"cd {ws} && vp dev --host 127.0.0.1 --port 5173 & sleep 2 && curl -sfI http://127.0.0.1:5173 | head -n 1"
                            },
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": f"c_{idx}_9",
                "name": "run_shell_command",
                "content": "exit_code=0\nHTTP/1.1 200 OK",
            },
            {
                "role": "assistant",
                "reasoning_content": (
                    f"End-to-end verification for {brand} in `{ws}` is complete: empty workspace scaffolded (`package.json`, "
                    f"`svelte.config.js`, `vite.config.ts`, `src/app.html`, `src/routes/+layout.svelte`, "
                    f"`src/routes/+page.svelte` with leak-free GSAP ScrollTrigger + Lenis `gsap.ticker.remove`/`ctx.revert()`), "
                    f"`vp i && vp build` exited 0 with zero warnings, and `curl -sfI http://127.0.0.1:5173` confirmed `HTTP/1.1 200 OK`."
                ),
                "content": (
                    f"Scaffolded and verified the **{brand}** SvelteKit 3.5 + Vite+ hero in `{ws}`:\n"
                    f"- **Project files:** `package.json`, `svelte.config.js`, `vite.config.ts`, `src/app.html`, `src/routes/+layout.svelte`, `src/routes/+page.svelte`\n"
                    f"- **Motion & Cleanup:** GSAP `ScrollTrigger` + `Lenis` synced via `gsap.ticker.add`/`remove`, `lenis.on('scroll', ScrollTrigger.update)`, `ctx.revert()`, and `prefers-reduced-motion` guard\n"
                    f"- **Verified:** `vp i && vp build` exited `0` (0 warnings) and `http://127.0.0.1:5173` returned `HTTP/1.1 200 OK`."
                ),
            },
        ]
        row = {
            "id": f"v4_greenfield_vp_sk35_{idx + 1:03d}",
            "pillar": "sveltekit35_ts",
            "pool": "v4_greenfield_vp_sk35_long"
            if use_long_ide
            else "v4_greenfield_vp_sk35",
            "mode": "think",
            "messages": msgs,
        }
        if idx >= 24:
            valid.append(row)
        else:
            train.append(row)
    return train, valid


def build_pack_b_recoverable_scaffold() -> tuple[
    list[dict[str, Any]], list[dict[str, Any]]
]:
    """Pack B: Recoverable workspace errors (vp Package not found / npm exit 126) -> diagnose & scaffold."""
    train, valid = [], []
    domains = [
        ("Atlas Telemetry", "atlas-telemetry", 210),
        ("Drift Labs", "drift-labs", 270),
        ("Kova Robotics", "kova-robotics", 30),
        ("Orchid Biotech", "orchid-biotech", 155),
        ("Signal Forge", "signal-forge", 195),
        ("Cairn Studio", "cairn-studio", 40),
        ("Pulse Grid", "pulse-grid", 140),
        ("Vanta Optics", "vanta-optics", 250),
        ("Northstar Rail", "northstar-rail", 220),
        ("Beryl Finance", "beryl-finance", 175),
        ("Aegis Mesh", "aegis-mesh", 305),
        ("Ember Audio", "ember-audio", 20),
        ("Zenith Compute", "zenith-compute", 235),
        ("Sora Marine", "sora-marine", 190),
    ]
    for idx, (brand, slug, hue) in enumerate(domains):
        ws = f"/workspace/{slug}"
        page_svelte = _svelte_hero_component(
            brand=brand,
            headline=f"{brand} Live Control",
            subhead="Production SvelteKit 3.5 workspace recovered from missing manifest and verified with Vite+.",
            metric_label="Build Status",
            metric_value="0 Warnings",
            cta_primary="Open Console",
            cta_secondary="Inspect Metrics",
            accent_hue=hue,
            bg_l=0.14,
            fg_l=0.96,
        )
        pkg_json = json.dumps(
            {
                "name": slug,
                "version": "0.1.0",
                "private": True,
                "type": "module",
                "scripts": {"dev": "vp dev", "build": "vp build"},
                "devDependencies": {
                    "@sveltejs/adapter-auto": "^7.0.0",
                    "@sveltejs/kit": "^3.5.0",
                    "svelte": "^5.61.0",
                },
                "dependencies": {"gsap": "^3.13.0", "lenis": "^1.3.0"},
            },
            indent=2,
        )
        msgs = [
            {
                "role": "user",
                "content": f"Start the dev server for `{ws}/src/routes/+page.svelte` so I can preview {brand} live.",
            },
            {
                "role": "assistant",
                "reasoning_content": (
                    f"The user wants a live preview of {brand} in `{ws}`. I must use Vite+ (`vp`), never `npm` which is "
                    f"blocked by system policy on this machine. Before running `vp dev`, I will inspect `{ws}` with `list_dir` "
                    f"to confirm whether `package.json`, `svelte.config.js`, and `vite.config.ts` exist so I can scaffold any "
                    f"missing manifest files instead of failing with `Package not found in workspace`."
                ),
                "content": "",
                "tool_calls": [
                    {
                        "id": f"r_{idx}_1",
                        "type": "function",
                        "function": {"name": "list_dir", "arguments": {"path": ws}},
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": f"r_{idx}_1",
                "name": "list_dir",
                "content": "['src'] (no package.json, no svelte.config.js, no vite.config.ts)",
            },
            {
                "role": "assistant",
                "reasoning_content": (
                    f"`{ws}` only has `src/` and is missing `package.json`, `svelte.config.js`, `vite.config.ts`, and `src/app.html`. "
                    f"Running `vp dev` now would fail with `Package not found in workspace`. This is a completely recoverable "
                    f"workspace setup gap inside my edit scope — I must scaffold the missing Vite+ SvelteKit 3.5 config files "
                    f"and ensure `src/routes/+page.svelte` has leak-free GSAP+Lenis cleanup, then run `vp i && vp build` and verify `vp dev`."
                ),
                "content": "",
                "tool_calls": [
                    {
                        "id": f"r_{idx}_2",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/package.json",
                                "content": pkg_json,
                            },
                        },
                    },
                    {
                        "id": f"r_{idx}_3",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/svelte.config.js",
                                "content": "import adapter from '@sveltejs/adapter-auto';\nimport { vitePreprocess } from '@sveltejs/vite-plugin-svelte';\nexport default { preprocess: vitePreprocess(), kit: { adapter: adapter() } };\n",
                            },
                        },
                    },
                    {
                        "id": f"r_{idx}_4",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/vite.config.ts",
                                "content": "import { sveltekit } from '@sveltejs/kit/vite';\nimport { defineConfig } from 'vite';\nexport default defineConfig({ plugins: [sveltekit()] });\n",
                            },
                        },
                    },
                    {
                        "id": f"r_{idx}_5",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/src/app.html",
                                "content": '<!doctype html>\n<html lang="en"><head><meta charset="utf-8" />%sveltekit.head%</head><body><div>%sveltekit.body%</div></body></html>\n',
                            },
                        },
                    },
                    {
                        "id": f"r_{idx}_6",
                        "type": "function",
                        "function": {
                            "name": "write_file",
                            "arguments": {
                                "file_path": f"{ws}/src/routes/+page.svelte",
                                "content": page_svelte,
                            },
                        },
                    },
                ],
            },
            {
                "role": "tool",
                "tool_call_id": f"r_{idx}_2",
                "name": "write_file",
                "content": f"Wrote {ws}/package.json",
            },
            {
                "role": "tool",
                "tool_call_id": f"r_{idx}_3",
                "name": "write_file",
                "content": f"Wrote {ws}/svelte.config.js",
            },
            {
                "role": "tool",
                "tool_call_id": f"r_{idx}_4",
                "name": "write_file",
                "content": f"Wrote {ws}/vite.config.ts",
            },
            {
                "role": "tool",
                "tool_call_id": f"r_{idx}_5",
                "name": "write_file",
                "content": f"Wrote {ws}/src/app.html",
            },
            {
                "role": "tool",
                "tool_call_id": f"r_{idx}_6",
                "name": "write_file",
                "content": f"Wrote {ws}/src/routes/+page.svelte",
            },
            {
                "role": "assistant",
                "reasoning_content": (
                    f"The missing Vite+ SvelteKit 3.5 manifest and config files (`package.json`, `svelte.config.js`, "
                    f"`vite.config.ts`, `src/app.html`) and updated `src/routes/+page.svelte` are now written for {brand} "
                    f"in `{ws}`. Next I will run `vp i && vp build`, launch `vp dev --host 127.0.0.1 --port 5173`, and probe "
                    f"the server with `curl -sfI` to verify an actual `HTTP/1.1 200 OK` response."
                ),
                "content": "",
                "tool_calls": [
                    {
                        "id": f"r_{idx}_7",
                        "type": "function",
                        "function": {
                            "name": "run_shell_command",
                            "arguments": {
                                "command": f"cd {ws} && vp i && vp build && (vp dev --host 127.0.0.1 --port 5173 &) && sleep 2 && curl -sfI http://127.0.0.1:5173 | head -n 1"
                            },
                        },
                    }
                ],
            },
            {
                "role": "tool",
                "tool_call_id": f"r_{idx}_7",
                "name": "run_shell_command",
                "content": "exit_code=0\n✓ built in 1.18s\nHTTP/1.1 200 OK",
            },
            {
                "role": "assistant",
                "reasoning_content": (
                    f"Recovered `{ws}` for {brand} completely: scaffolded the missing `package.json`, `svelte.config.js`, "
                    f"`vite.config.ts`, and `src/app.html`, upgraded `src/routes/+page.svelte` with leak-free GSAP+Lenis "
                    f"cleanup, verified `vp i && vp build` exited 0 with zero warnings, and confirmed `HTTP/1.1 200 OK` "
                    f"from `http://127.0.0.1:5173` via `curl` before reporting the live preview."
                ),
                "content": (
                    f"Initialized the missing Vite+ SvelteKit 3.5 configuration in `{ws}` (`package.json`, `svelte.config.js`, "
                    f"`vite.config.ts`, `src/app.html`), installed dependencies with `vp i`, verified `vp build` (0 warnings), "
                    f"and confirmed `vp dev` is serving `HTTP/1.1 200 OK` at `http://127.0.0.1:5173`."
                ),
            },
        ]
        row = {
            "id": f"v4_recover_scaffold_{idx + 1:03d}",
            "pillar": "sveltekit35_ts",
            "pool": "v4_recover_vp_scaffold",
            "mode": "think",
            "messages": msgs,
        }
        if idx >= 12:
            valid.append(row)
        else:
            train.append(row)
    return train, valid


def build_pack_c_wasm_canvas() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Pack C: Verified Rust Edition 2024 wasm-bindgen + Svelte 5.61 <canvas> step() visualizers."""
    train, valid = [], []
    specs = [
        (
            "harmonic_wave",
            "HarmonicWaveCanvas",
            "Harmonic Wave Visualizer",
            3.0,
            2.0,
            210,
        ),
        (
            "interference_field",
            "InterferenceCanvas",
            "Interference Field Canvas",
            4.5,
            3.0,
            250,
        ),
        (
            "plasma_ribbon",
            "PlasmaRibbonCanvas",
            "Plasma Ribbon Synthesizer",
            2.5,
            5.0,
            310,
        ),
        ("sonar_ripple", "SonarRippleCanvas", "Sonar Ripple Monitor", 6.0, 1.5, 175),
        ("thermal_plume", "ThermalPlumeCanvas", "Thermal Plume Field", 3.5, 4.0, 25),
        (
            "aurora_curtain",
            "AuroraCurtainCanvas",
            "Aurora Curtain Renderer",
            2.0,
            3.5,
            150,
        ),
        (
            "seismic_trace",
            "SeismicTraceCanvas",
            "Seismic Wavefront Canvas",
            5.0,
            2.5,
            45,
        ),
        (
            "acoustic_phase",
            "AcousticPhaseCanvas",
            "Acoustic Phase Visualizer",
            4.0,
            4.0,
            225,
        ),
        ("magneto_flux", "MagnetoFluxCanvas", "Magneto Flux Canvas", 3.2, 2.8, 285),
        ("tidal_surge", "TidalSurgeCanvas", "Tidal Surge Simulator", 2.2, 1.8, 195),
        ("lidar_sweep", "LidarSweepCanvas", "LiDAR Sweep Visualizer", 5.5, 3.2, 165),
        ("radar_echo", "RadarEchoCanvas", "Radar Echo Field", 4.8, 2.2, 130),
        (
            "quantum_prob",
            "QuantumProbCanvas",
            "Quantum Probability Wave",
            6.2,
            3.8,
            265,
        ),
        ("fluid_vortex", "FluidVortexCanvas", "Fluid Vortex Canvas", 2.8, 4.4, 200),
        ("prism_caustic", "PrismCausticCanvas", "Prism Caustic Field", 3.8, 3.6, 55),
        ("nebula_drift", "NebulaDriftCanvas", "Nebula Drift Visualizer", 1.9, 2.7, 295),
        ("carrier_mod", "CarrierModCanvas", "Carrier Modulation Wave", 5.2, 1.9, 240),
        (
            "crystal_lattice",
            "CrystalLatticeCanvas",
            "Crystal Lattice Wave",
            4.2,
            4.2,
            185,
        ),
        ("solar_corona", "SolarCoronaCanvas", "Solar Corona Field", 2.6, 3.1, 35),
        ("pulsar_beam", "PulsarBeamCanvas", "Pulsar Beam Visualizer", 5.8, 2.4, 275),
    ]
    for idx, (crate, comp, title, fx, fy, hue) in enumerate(specs):
        cargo_toml = (
            f'[package]\nname = "{crate}"\nversion = "0.1.0"\nedition = "2024"\n\n'
            f'[lib]\ncrate-type = ["cdylib", "rlib"]\n\n'
            f'[dependencies]\njs-sys = "0.3"\nwasm-bindgen = "0.2"\n'
            f'web-sys = {{ version = "0.3", features = ["Window", "Document", "HtmlCanvasElement", "CanvasRenderingContext2d", "ImageData", "Performance"] }}\n'
        )
        lib_rs = f"""#![forbid(unsafe_code)]

use wasm_bindgen::{{Clamped, prelude::*}};
use web_sys::{{CanvasRenderingContext2d, ImageData}};

#[wasm_bindgen]
pub fn step(ctx: &CanvasRenderingContext2d, width: u32, height: u32, time_sec: f32) -> Result<(), JsValue> {{
    let w = width.max(1);
    let h = height.max(1);
    let pixel_count = (w as usize).saturating_mul(h as usize);
    let mut buf = vec![0_u8; pixel_count.saturating_mul(4)];
    let wf = w as f32;
    let hf = h as f32;

    for y in 0..(h as usize) {{
        let ny = (y as f32) / hf;
        for x in 0..(w as usize) {{
            let nx = (x as f32) / wf;
            let wave = ((nx * {fx:.1}_f32 + time_sec).sin() * (ny * {fy:.1}_f32 - time_sec * 0.7_f32).cos()) * 0.5_f32 + 0.5_f32;
            let r = (24.0_f32 + wave * 140.0_f32).clamp(0.0_f32, 255.0_f32) as u8;
            let g = (48.0_f32 + wave * 175.0_f32).clamp(0.0_f32, 255.0_f32) as u8;
            let b = (96.0_f32 + (1.0_f32 - wave) * 155.0_f32).clamp(0.0_f32, 255.0_f32) as u8;
            let idx = (y * (w as usize) + x) * 4;
            buf[idx] = r;
            buf[idx + 1] = g;
            buf[idx + 2] = b;
            buf[idx + 3] = 255;
        }}
    }}

    let img = ImageData::new_with_u8_clamped_array_and_sh(Clamped(&buf), w, h)?;
    ctx.put_image_data(&img, 0.0, 0.0)?;
    Ok(())
}}
"""
        svelte_code = f"""<script lang="ts">
  interface Props {{
    title?: string;
    width?: number;
    height?: number;
  }}

  let {{ title = '{title}', width = 480, height = 240 }}: Props = $props();
  let canvasEl = $state<HTMLCanvasElement | null>(null);
  let paused = $state(false);
  let wasmReady = $state(false);
  let errorMsg = $state<string | null>(null);

  $effect(() => {{
    const canvas = canvasEl;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let cancelled = false;
    let rafId = 0;
    const media = window.matchMedia('(prefers-reduced-motion: reduce)');
    let reducedMotion = media.matches;

    const onMediaChange = (e: MediaQueryListEvent) => {{
      reducedMotion = e.matches;
    }};
    media.addEventListener('change', onMediaChange);

    let stepFn: ((c: CanvasRenderingContext2D, w: number, h: number, t: number) => void) | null = null;

    const drawFrame = (ts: number) => {{
      if (cancelled || !stepFn) return;
      if (!paused) {{
        stepFn(ctx, width, height, ts * 0.001);
      }}
      if (!reducedMotion) {{
        rafId = requestAnimationFrame(drawFrame);
      }}
    }};

    (async () => {{
      try {{
        const mod = await import('$lib/wasm/{crate}');
        await mod.default();
        if (cancelled) return;
        stepFn = mod.step;
        wasmReady = true;
        stepFn(ctx, width, height, 0);
        if (!reducedMotion) {{
          rafId = requestAnimationFrame(drawFrame);
        }}
      }} catch (err) {{
        if (!cancelled) {{
          errorMsg = err instanceof Error ? err.message : 'Failed to initialize WASM renderer';
        }}
      }}
    }})();

    return () => {{
      cancelled = true;
      cancelAnimationFrame(rafId);
      media.removeEventListener('change', onMediaChange);
    }};
  }});
</script>

<section class="viz-card" aria-label={{title}}>
  <header class="viz-head">
    <h2>{{title}}</h2>
    <button
      type="button"
      class="toggle-btn"
      aria-pressed={{paused}}
      onclick={{() => (paused = !paused)}}
    >
      {{paused ? 'Resume' : 'Pause'}}
    </button>
  </header>

  {{#if errorMsg}}
    <p class="err" role="alert">{{errorMsg}}</p>
  {{/if}}

  <canvas bind:this={{canvasEl}} {{width}} {{height}} aria-busy={{!wasmReady}}></canvas>
</section>

<style>
  .viz-card {{
    display: grid;
    gap: 0.85rem;
    padding: 1.25rem;
    border-radius: 14px;
    background: oklch(0.16 0.02 {hue});
    color: oklch(0.95 0.01 {hue});
    border: 1px solid oklch(0.32 0.04 {hue});
  }}
  .viz-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
  }}
  h2 {{
    margin: 0;
    font-size: 1.05rem;
  }}
  .toggle-btn {{
    min-height: 44px;
    padding: 0 1rem;
    border-radius: 8px;
    border: 1px solid oklch(0.48 0.06 {hue});
    background: oklch(0.24 0.04 {hue});
    color: inherit;
    cursor: pointer;
  }}
  .err {{
    margin: 0;
    color: oklch(0.75 0.16 25);
  }}
  canvas {{
    width: 100%;
    height: auto;
    display: block;
    border-radius: 8px;
    background: oklch(0.12 0.02 {hue});
  }}
</style>
"""
        row = {
            "id": f"v4_wasm32_step_sv5_{idx + 1:03d}",
            "pillar": "rust_wasm_fullstack",
            "pool": "v4_wasm32_step_sv5",
            "mode": "think",
            "messages": [
                {
                    "role": "user",
                    "content": (
                        f"Build a Rust wasm-bindgen (#![forbid(unsafe_code)]) + Svelte 5.61 <canvas> {title}. "
                        f"Provide Cargo.toml (exact PascalCase web-sys features), src/lib.rs exporting a "
                        f"#[wasm_bindgen] step function, and {comp}.svelte wired with bind:this, "
                        f"requestAnimationFrame, cleanup on unmount, and prefers-reduced-motion handling."
                    ),
                },
                {
                    "role": "assistant",
                    "reasoning_content": (
                        f"Designing `{crate}` with `#![forbid(unsafe_code)]` for Rust Edition 2024 wasm32. "
                        f"Every floating-point operation in `step(ctx, width, height, time_sec)` must use explicit `f32` "
                        f"literals (`0.5_f32`, `255.0_f32`) with `.clamp(0.0_f32, 255.0_f32) as u8` so `rustc` never hits "
                        f"E0277 integer/float mismatch or u8 saturation bugs. `ImageData::new_with_u8_clamped_array_and_sh` "
                        f"and `ctx.put_image_data` already return `Result<_, JsValue>`, so propagate directly with `?` "
                        f"(never `.to_string()`, since `JsValue` does not implement `Display`). In `{comp}.svelte`, "
                        f"wire `import('$lib/wasm/{crate}')`, render one static frame when `prefers-reduced-motion: reduce` "
                        f"is active, use Svelte ternary `{{paused ? 'Resume' : 'Pause'}}` (never JSX `&&`), and clean up "
                        f"`cancelAnimationFrame` and the `matchMedia` listener on unmount."
                    ),
                    "content": (
                        f"### `Cargo.toml`\n```toml\n{cargo_toml}```\n\n"
                        f"### `src/lib.rs`\n```rust\n{lib_rs}```\n\n"
                        f"### `{comp}.svelte`\n```svelte\n{svelte_code}```\n"
                    ),
                },
            ],
        }
        if idx >= 18:
            valid.append(row)
        else:
            train.append(row)
    return train, valid


def build_pack_d_svelte_dialog_drawers() -> tuple[
    list[dict[str, Any]], list[dict[str, Any]]
]:
    """Pack D: Verified Svelte 5.61 <dialog> detail drawers with showModal(), reactive initial prop, 0 warnings."""
    train, valid = [], []
    specs = [
        (
            "ReleasePipeline",
            "initialCluster",
            "releases",
            "cluster",
            "service",
            ("live", "queued", "failed"),
            30,
        ),
        (
            "IncidentInbox",
            "initialZone",
            "incidents",
            "zone",
            "title",
            ("open", "mitigated", "failed"),
            215,
        ),
        (
            "BuildMatrix",
            "initialArch",
            "builds",
            "arch",
            "target",
            ("passed", "queued", "failed"),
            155,
        ),
        (
            "ClusterNodes",
            "initialPool",
            "nodes",
            "pool",
            "hostname",
            ("healthy", "draining", "failed"),
            255,
        ),
        (
            "WebhookLog",
            "initialTenant",
            "deliveries",
            "tenant",
            "endpoint",
            ("delivered", "retrying", "failed"),
            195,
        ),
        (
            "MigrationBoard",
            "initialEnv",
            "migrations",
            "env",
            "schema",
            ("applied", "pending", "failed"),
            275,
        ),
        (
            "EdgeRoutes",
            "initialPop",
            "routes",
            "pop",
            "domain",
            ("active", "warming", "failed"),
            170,
        ),
        (
            "JobScheduler",
            "initialQueue",
            "jobs",
            "queue",
            "worker",
            ("running", "queued", "failed"),
            45,
        ),
        (
            "CertMonitor",
            "initialIssuer",
            "certs",
            "issuer",
            "commonName",
            ("valid", "renewing", "failed"),
            235,
        ),
        (
            "ReplicaStatus",
            "initialShard",
            "replicas",
            "shard",
            "primary",
            ("synced", "lagging", "failed"),
            140,
        ),
        (
            "ArtifactStore",
            "initialBucket",
            "artifacts",
            "bucket",
            "digest",
            ("verified", "scanning", "failed"),
            290,
        ),
        (
            "FleetRollout",
            "initialRing",
            "rollouts",
            "ring",
            "package",
            ("complete", "canary", "failed"),
            15,
        ),
        (
            "SecretRotation",
            "initialVault",
            "rotations",
            "vault",
            "keyName",
            ("rotated", "scheduled", "failed"),
            205,
        ),
        (
            "QuotaGuard",
            "initialTier",
            "quotas",
            "tier",
            "account",
            ("nominal", "throttled", "failed"),
            320,
        ),
    ]
    for idx, (comp, init_prop, list_prop, group_k, name_k, statuses, hue) in enumerate(
        specs
    ):
        s0, s1, s2 = statuses
        svelte_code = f"""<script lang="ts">
  interface Item {{
    id: string;
    {name_k}: string;
    {group_k}: string;
    status: '{s0}' | '{s1}' | '{s2}';
  }}

  interface Props {{
    {init_prop}?: string;
    {list_prop}: Item[];
  }}

  let {{ {init_prop} = 'all', {list_prop} }}: Props = $props();

  let selectedGroupOverride = $state<string | null>(null);
  let activeGroup = $derived(selectedGroupOverride ?? {init_prop});
  let activeStatus = $state<'all' | '{s0}' | '{s1}' | '{s2}'>('all');
  let selectedId = $state<string | null>(null);
  let dialogEl = $state<HTMLDialogElement | null>(null);

  let availableGroups = $derived.by(() => {{
    const set = new Set<string>();
    if ({init_prop} && {init_prop} !== 'all') set.add({init_prop});
    for (const row of {list_prop}) set.add(row.{group_k});
    return ['all', ...Array.from(set).sort()];
  }});

  let filtered = $derived(
    {list_prop}.filter((row) => {{
      if (activeGroup !== 'all' && row.{group_k} !== activeGroup) return false;
      if (activeStatus !== 'all' && row.status !== activeStatus) return false;
      return true;
    }})
  );

  let selectedItem = $derived(
    selectedId ? {list_prop}.find((row) => row.id === selectedId) ?? null : null
  );

  $effect(() => {{
    const dlg = dialogEl;
    if (!dlg) return;
    if (selectedItem) {{
      if (!dlg.open) dlg.showModal();
    }} else if (dlg.open) {{
      dlg.close();
    }}
  }});

  function closeDrawer() {{
    selectedId = null;
  }}
</script>

<section class="panel" aria-label="{comp}">
  <header class="head">
    <h2>{comp}</h2>
    <div class="controls">
      <label class="group-filter">
        <span>{group_k}</span>
        <select
          value={{activeGroup}}
          onchange={{(e) => (selectedGroupOverride = e.currentTarget.value)}}
        >
          {{#each availableGroups as g (g)}}
            <option value={{g}}>{{g === 'all' ? 'All' : g}}</option>
          {{/each}}
        </select>
      </label>

      <div class="status-group" role="group" aria-label="Filter by status">
        {{#each ['all', '{s0}', '{s1}', '{s2}'] as const as st (st)}}
          <button
            type="button"
            class="status-btn"
            aria-pressed={{activeStatus === st}}
            onclick={{() => (activeStatus = st)}}
          >
            {{st}}
          </button>
        {{/each}}
      </div>
    </div>
  </header>

  <ul class="rows">
    {{#each filtered as item (item.id)}}
      <li>
        <button
          type="button"
          class="row-btn"
          aria-pressed={{selectedId === item.id}}
          onclick={{() => (selectedId = item.id)}}
        >
          <span class="row-title">{{item.{name_k}}} <small>({{item.{group_k}}})</small></span>
          <span class="badge" data-status={{item.status}}>{{item.status}}</span>
        </button>
      </li>
    {{:else}}
      <li class="empty">No records match the active filters.</li>
    {{/each}}
  </ul>

  <dialog
    bind:this={{dialogEl}}
    class="drawer"
    aria-labelledby="drawer-heading"
    oncancel={{(e) => {{
      e.preventDefault();
      closeDrawer();
    }}}}
  >
    {{#if selectedItem}}
      <div class="drawer-content">
        <h3 id="drawer-heading">{{selectedItem.{name_k}}}</h3>
        <p class="meta">{group_k}: <strong>{{selectedItem.{group_k}}}</strong></p>
        <p class="meta">Status: <span class="badge" data-status={{selectedItem.status}}>{{selectedItem.status}}</span></p>
        <button type="button" class="close-btn" onclick={{closeDrawer}}>Close</button>
      </div>
    {{/if}}
  </dialog>
</section>

<style>
  .panel {{
    display: grid;
    gap: 1rem;
    padding: 1.25rem;
    border-radius: 14px;
    background: oklch(0.99 0.005 {hue});
    border: 1px solid oklch(0.84 0.03 {hue});
    color: oklch(0.18 0.02 {hue});
  }}
  .head {{
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    gap: 0.75rem;
  }}
  h2, h3 {{
    margin: 0;
  }}
  .controls,
  .group-filter,
  .status-group {{
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.45rem;
  }}
  select,
  .status-btn,
  .close-btn {{
    min-height: 44px;
    padding: 0 0.85rem;
    border-radius: 8px;
    border: 1px solid oklch(0.74 0.03 {hue});
    background: oklch(0.98 0.005 {hue});
    color: inherit;
    cursor: pointer;
    text-transform: capitalize;
  }}
  .status-btn[aria-pressed='true'],
  .close-btn {{
    background: oklch(0.5 0.16 {hue});
    color: oklch(0.99 0.005 {hue});
    border-color: transparent;
    font-weight: 600;
  }}
  .rows {{
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.45rem;
  }}
  .row-btn {{
    width: 100%;
    min-height: 44px;
    padding: 0.5rem 0.9rem;
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-radius: 8px;
    border: 1px solid oklch(0.8 0.03 {hue});
    background: oklch(0.96 0.01 {hue});
    color: inherit;
    cursor: pointer;
  }}
  .badge {{
    padding: 0.2rem 0.6rem;
    border-radius: 999px;
    font-size: 0.8rem;
    font-weight: 600;
    background: oklch(0.88 0.08 150);
    color: oklch(0.2 0.05 150);
  }}
  .badge[data-status='{s1}'] {{
    background: oklch(0.9 0.1 80);
    color: oklch(0.24 0.05 80);
  }}
  .badge[data-status='{s2}'] {{
    background: oklch(0.88 0.12 25);
    color: oklch(0.24 0.08 25);
  }}
  .empty {{
    padding: 0.75rem;
    color: oklch(0.45 0.02 {hue});
  }}
  .drawer {{
    padding: 0;
    border: none;
    border-radius: 14px;
    background: transparent;
    max-width: min(92vw, 420px);
    width: 100%;
  }}
  .drawer::backdrop {{
    background: oklch(0.14 0.02 {hue} / 0.65);
  }}
  .drawer-content {{
    display: grid;
    gap: 0.75rem;
    padding: 1.25rem;
    border-radius: 14px;
    background: oklch(0.99 0.005 {hue});
    border: 1px solid oklch(0.82 0.03 {hue});
  }}
  .meta {{
    margin: 0;
  }}
</style>
"""
        row = {
            "id": f"v4_sv5_dialog_drawer_{idx + 1:03d}",
            "pillar": "svelte5_core",
            "pool": "v4_sv5_dialog_drawer",
            "mode": "think",
            "messages": [
                {
                    "role": "user",
                    "content": (
                        f"Build a single-file Svelte 5.61 TypeScript component {comp}.svelte that accepts "
                        f"{init_prop}?: string and {list_prop}: Array<{{ id: string; {name_k}: string; {group_k}: string; "
                        f"status: '{s0}' | '{s1}' | '{s2}' }}> via $props(). Include a {group_k} filter, status toggle "
                        f"buttons for all statuses, a $derived filtered list, and a keyboard-accessible detail drawer "
                        f"(<dialog>). Zero compiler warnings, zero state_referenced_locally, zero Tailwind, pure scoped CSS."
                    ),
                },
                {
                    "role": "assistant",
                    "reasoning_content": (
                        f"For `{comp}.svelte`, I must avoid `state_referenced_locally` while still honoring `{init_prop}`: "
                        f"track `selectedGroupOverride = $state<string | null>(null)` and compute `activeGroup = $derived(selectedGroupOverride ?? {init_prop})`. "
                        f"Derive `availableGroups` dynamically from `{list_prop}` and `{init_prop}`, and render status buttons for "
                        f"`all`, `{s0}`, `{s1}`, and `{s2}`. For the `<dialog>` drawer, bind `dialogEl`, call `showModal()`/`close()` "
                        f"inside `$effect`, handle `oncancel` so Escape syncs `selectedId = null`, and NEVER set `display: flex` "
                        f"unconditionally on `<dialog>` so the browser UA `dialog:not([open]) {{ display: none; }}` rule stays intact."
                    ),
                    "content": f"```svelte\n{svelte_code}```\n",
                },
            ],
        }
        if idx >= 12:
            valid.append(row)
        else:
            train.append(row)
    return train, valid


def build_all_v4_remediation_packs() -> tuple[
    list[dict[str, Any]], list[dict[str, Any]]
]:
    a_tr, a_va = build_pack_a_greenfield()
    b_tr, b_va = build_pack_b_recoverable_scaffold()
    c_tr, c_va = build_pack_c_wasm_canvas()
    d_tr, d_va = build_pack_d_svelte_dialog_drawers()
    return (a_tr + b_tr + c_tr + d_tr), (a_va + b_va + c_va + d_va)
